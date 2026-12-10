import json

import httpx
import pytest

from api.client import JournalApiClient
from api.exceptions import AttachmentSecurityError, AuthenticationError
from api.homework_adapter import (
    TopAcademyAdapter,
    TopAcademyConnectorError,
    _normalise_item,
    _validate_download_url,
    fetch_assignments,
)


def test_normalise_top_academy_homework_item_preserves_source_id_and_attachment():
    item = {
        "id": 725,
        "name_spec": "Алгебра",
        "theme": "Упражнение 18",
        "comment": "Решить пункты 1–3. Ссылка https://example.invalid/private-token",
        "completion_time": "2026-12-02",
        "overdue_time": None,
        "filename": "task.pdf",
        "file_path": "https://example.invalid/task.pdf",
    }

    result = _normalise_item(item)

    assert result is not None
    assert result.subject == "Алгебра"
    assert result.title == "Упражнение 18"
    assert "Решить пункты 1–3" in result.instructions
    assert result.attachments[0].filename == "task.pdf"
    assert "example.invalid" not in result.instructions
    assert "private-token" not in result.instructions
    assert result.due_date == "2026-12-02"
    assert result.source_id == "top-academy:725"


def test_attachment_url_rejects_untrusted_host():
    with pytest.raises(AttachmentSecurityError):
        _validate_download_url(
            "https://evil.example/file.pdf",
            {"journal.top-academy.ru", "msapi.top-academy.ru"},
        )


@pytest.mark.asyncio
async def test_fetch_assignments_uses_bearer_token_and_deduplicates():
    pages_requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer valid-tok"
        if request.url.path.endswith("/homework/operations/list"):
            page = request.url.params.get("page", "1")
            pages_requested.append(page)
            if page == "1":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "id": 1,
                            "name_spec": "История",
                            "theme": "§ 4",
                            "comment": "Прочитать параграф",
                            "completion_time": "2026-12-01",
                        },
                        {
                            "id": 1,
                            "name_spec": "История",
                            "theme": "§ 4 повтор",
                            "comment": "Дубликат",
                        },
                    ],
                )
            return httpx.Response(200, json=[])
        return httpx.Response(404)

    async with JournalApiClient(
        token="valid-tok", transport=httpx.MockTransport(handler)
    ) as client:
        result = await fetch_assignments(client)

    assert len(result) == 1
    assert result[0].source_id == "top-academy:1"
    assert result[0].subject == "История"
    assert pages_requested == ["1", "2"]


def test_normalise_item_extracts_submitted_and_graded_statuses():
    from api.homework_adapter import _normalise_item

    submitted = _normalise_item(
        {
            "id": 10,
            "name_spec": "Python",
            "theme": "Лабораторная",
            "homework_stud": {"id": 500, "file_path": "https://fs.top-academy.ru/a.zip", "mark": None},
        }
    )
    assert submitted is not None
    assert submitted.status == "Сдано"
    assert submitted.has_existing_submission is True

    graded = _normalise_item(
        {
            "id": 11,
            "name_spec": "SQL",
            "theme": "Индексы",
            "homework_stud": {"id": 501, "mark": 12, "auto_mark": False},
            "homework_comment": {"text_comment": "Отличная работа!"},
        }
    )
    assert graded is not None
    assert graded.status == "Проверено"
    assert graded.grade == "12"
    assert graded.teacher_comment == "Отличная работа!"
    assert graded.has_existing_submission is True


@pytest.mark.asyncio
async def test_fetch_assignments_requires_token():
    async with JournalApiClient(token=None) as client:
        with pytest.raises(AuthenticationError):
            await fetch_assignments(client)


@pytest.mark.asyncio
async def test_upload_file_posts_multipart_and_verifies_without_delete(tmp_path):
    upload_file = tmp_path / "solution.py"
    upload_file.write_text("print('hello')\n", encoding="utf-8")

    created = False
    deleted_called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal created, deleted_called
        assert request.headers["Authorization"] == "Bearer tok"
        if request.url.path.endswith("/homework/operations/delete"):
            deleted_called = True
            return httpx.Response(204)
        if request.url.path.endswith("/homework/operations/create"):
            created = True
            assert "multipart/form-data" in request.headers["Content-Type"]
            return httpx.Response(200, json={"id": 999})
        if request.url.path.endswith("/homework/operations/list"):
            page = request.url.params.get("page", "1")
            if page != "1":
                return httpx.Response(200, json=[])
            submission = {"id": 999, "mark": None} if created else None
            return httpx.Response(
                200,
                json=[{"id": 42, "name_spec": "Python", "homework_stud": submission}],
            )
        return httpx.Response(404)

    async with JournalApiClient(token="tok", transport=httpx.MockTransport(handler)) as client:
        adapter = TopAcademyAdapter(client=client)
        result = await adapter.upload_file("top-academy:42", upload_file, comment="Готово")

    assert result["verified"] is True
    assert result["submission_type"] == "file"
    assert deleted_called is False


@pytest.mark.asyncio
async def test_upload_file_refuses_existing_submission_without_mark_one(tmp_path):
    upload_file = tmp_path / "solution.py"
    upload_file.write_text("print('hello')\n", encoding="utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/homework/operations/list"):
            return httpx.Response(
                200,
                json=[{"id": 42, "homework_stud": {"id": 55, "mark": 5}}],
            )
        return httpx.Response(500)

    async with JournalApiClient(token="tok", transport=httpx.MockTransport(handler)) as client:
        adapter = TopAcademyAdapter(client=client)
        with pytest.raises(TopAcademyConnectorError, match="mark=5"):
            await adapter.upload_file("top-academy:42", upload_file)


@pytest.mark.asyncio
async def test_submit_comment_replaces_mark_one_with_explicit_approval():
    state = {"deleted": False, "created": False}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/homework/operations/delete"):
            body = json.loads(request.content.decode())
            assert body == {"id": "55"}
            state["deleted"] = True
            return httpx.Response(200, json={"ok": True})
        if request.url.path.endswith("/homework/operations/create"):
            state["created"] = True
            return httpx.Response(200, json={"id": 888})
        if request.url.path.endswith("/homework/operations/list"):
            if request.url.params.get("page") != "1":
                return httpx.Response(200, json=[])
            if state["created"]:
                stud = {"id": 888, "mark": None}
            elif state["deleted"]:
                stud = None
            else:
                stud = {"id": 55, "mark": 1}
            return httpx.Response(200, json=[{"id": 42, "homework_stud": stud}])
        return httpx.Response(404)

    async with JournalApiClient(token="tok", transport=httpx.MockTransport(handler)) as client:
        adapter = TopAcademyAdapter(client=client)
        result = await adapter.submit_comment(
            "top-academy:42",
            "Исправленный ответ",
            replace_mark_one=True,
        )

    assert result["verified"] is True
    assert result["replaced_submission_id"] == "55"

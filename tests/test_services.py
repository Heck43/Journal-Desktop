import json
import logging

import httpx
import pytest
from pydantic import ValidationError

from api.client import JournalApiClient
from api.exceptions import AuthenticationError, JournalApiError, ValidationResponseError
from api.schemas import ScheduleLesson, UserInfo, VisitRecord
from services import (
    AuthService,
    DataSource,
    HomeworkService,
    ProgressService,
    ScheduleService,
)


def test_strict_schemas_validate_and_ignore_extra_fields():
    user = UserInfo.model_validate(
        {"full_name": "Иван Иванов", "group_name": "P-21", "unknown_field": 123}
    )
    assert user.full_name == "Иван Иванов"
    assert user.group_name == "P-21"
    assert not hasattr(user, "unknown_field")

    lesson = ScheduleLesson.model_validate(
        {
            "lesson": 1,
            "started_at": "09:00",
            "finished_at": "10:30",
            "subject_name": "Python",
            "extra_key": "ignored",
        }
    )
    assert lesson.subject_name == "Python"
    assert lesson.lesson == 1

    visit = VisitRecord.model_validate(
        {
            "date_visit": "2026-12-06",
            "spec_name": "Python",
            "status_was": 1,
            "class_work_mark": 5,
            "extra": True,
        }
    )
    assert visit.spec_name == "Python"
    assert visit.class_work_mark == 5

    visit_nullable = VisitRecord.model_validate(
        {"date_visit": "2026-12-06", "spec_name": "Python", "status_was": None}
    )
    assert visit_nullable.status_was is None


@pytest.mark.parametrize(
    ("model_cls", "bad_payload"),
    [
        (UserInfo, {}),
        (UserInfo, {"full_name": ""}),
        (ScheduleLesson, {"subject_name": "Python"}),
        (ScheduleLesson, {"lesson": 0, "started_at": "09:00", "finished_at": "10:30", "subject_name": "Python"}),
        (VisitRecord, {"date_visit": "2026-12-06"}),
        (VisitRecord, {"date_visit": "", "spec_name": "Python", "status_was": 1}),
    ],
)
def test_strict_schemas_reject_invalid_payloads(model_cls, bad_payload):
    with pytest.raises(ValidationError):
        model_cls.model_validate(bad_payload)


@pytest.mark.asyncio
async def test_auth_service_login_keeps_token_in_ram_and_does_not_log_secrets(caplog):
    caplog.set_level(logging.DEBUG)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/auth/login"):
            body = json.loads(request.content.decode())
            assert body == {
                "username": "student1",
                "password": "super-secret-password",
                "application_key": "app-key-123",
            }
            return httpx.Response(
                200,
                json={"access_token": "ram-only-token-xyz", "token_type": "bearer"},
            )
        if request.url.path.endswith("/settings/user-info"):
            assert request.headers["Authorization"] == "Bearer ram-only-token-xyz"
            return httpx.Response(200, json={"full_name": "Мария Петрова"})
        return httpx.Response(404)

    async with JournalApiClient(transport=httpx.MockTransport(handler)) as client:
        auth_service = AuthService(client)
        assert not auth_service.is_authenticated

        auth = await auth_service.login(
            "student1",
            "super-secret-password",
            application_key="app-key-123",
        )
        assert auth.access_token == "ram-only-token-xyz"
        assert auth_service.access_token == "ram-only-token-xyz"
        assert auth_service.is_authenticated

        profile = await auth_service.get_user_info()
        assert profile.full_name == "Мария Петрова"

        auth_service.logout()
        assert auth_service.access_token is None
        assert not auth_service.is_authenticated
        assert client.token is None

    combined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "super-secret-password" not in combined_logs
    assert "ram-only-token-xyz" not in combined_logs


@pytest.mark.asyncio
async def test_auth_service_401_triggers_reauth_once_and_retries():
    reauth_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/settings/user-info"):
            if request.headers.get("Authorization") == "Bearer expired-tok":
                return httpx.Response(401, json={"error": "expired"})
            if request.headers.get("Authorization") == "Bearer fresh-tok":
                return httpx.Response(200, json={"full_name": "Алексей Смирнов"})
        return httpx.Response(404)

    async def on_reauth() -> str:
        nonlocal reauth_calls
        reauth_calls += 1
        return "fresh-tok"

    async with JournalApiClient(
        token="expired-tok",
        transport=httpx.MockTransport(handler),
    ) as client:
        auth_service = AuthService(client, on_reauth=on_reauth)
        user = await auth_service.get_user_info()
        assert user.full_name == "Алексей Смирнов"
        assert reauth_calls == 1
        assert auth_service.access_token == "fresh-tok"


@pytest.mark.asyncio
async def test_auth_service_401_without_reauth_or_empty_token_raises():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "unauthorized"})

    async with JournalApiClient(
        token="expired-tok",
        transport=httpx.MockTransport(handler),
    ) as client:
        no_cb = AuthService(client)
        with pytest.raises(AuthenticationError):
            await no_cb.get_user_info()

        async def empty_reauth() -> None:
            return None

        with_empty_cb = AuthService(client, on_reauth=empty_reauth)
        with pytest.raises(AuthenticationError):
            await with_empty_cb.get_user_info()


@pytest.mark.asyncio
async def test_schedule_service_online_and_cache_fallback():
    should_fail = False

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["date_filter"] == "2026-12-06"
        if should_fail:
            return httpx.Response(503, json={"error": "unavailable"})
        return httpx.Response(
            200,
            json=[
                {
                    "lesson": 1,
                    "started_at": "09:00",
                    "finished_at": "10:30",
                    "subject_name": "Алгоритмы",
                    "teacher_name": "Иванов И.И.",
                }
            ],
        )

    async with JournalApiClient(token="tok", transport=httpx.MockTransport(handler)) as client:
        service = ScheduleService(client)
        online_res = await service.get_schedule("2026-12-06")
        assert online_res.source is DataSource.ONLINE
        assert len(online_res.lessons) == 1
        assert online_res.lessons[0].subject_name == "Алгоритмы"

        should_fail = True
        cached_res = await service.get_schedule("2026-12-06")
        assert cached_res.source is DataSource.CACHE
        assert cached_res.fetched_at == online_res.fetched_at
        assert cached_res.lessons == online_res.lessons

        with pytest.raises(JournalApiError):
            await service.get_schedule("2026-12-06", allow_cache_fallback=False)


@pytest.mark.asyncio
async def test_schedule_service_rejects_invalid_payload():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{"subject_name": "Только название"}])

    async with JournalApiClient(token="tok", transport=httpx.MockTransport(handler)) as client:
        service = ScheduleService(client)
        with pytest.raises(ValidationResponseError):
            await service.get_schedule("2026-12-06")


@pytest.mark.asyncio
async def test_progress_service_fetches_and_validates_visits():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/progress/operations/student-visits"):
            return httpx.Response(
                200,
                json=[
                    {
                        "date_visit": "2026-12-05",
                        "spec_name": "Базы данных",
                        "status_was": 1,
                        "home_work_mark": 5,
                    }
                ],
            )
        return httpx.Response(404)

    async with JournalApiClient(token="tok", transport=httpx.MockTransport(handler)) as client:
        service = ProgressService(client)
        visits = await service.get_visits()
        assert len(visits) == 1
        assert visits[0].spec_name == "Базы данных"
        assert visits[0].home_work_mark == 5


@pytest.mark.asyncio
async def test_progress_service_rejects_invalid_payload():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"not": "a list"})

    async with JournalApiClient(token="tok", transport=httpx.MockTransport(handler)) as client:
        service = ProgressService(client)
        with pytest.raises(ValidationResponseError):
            await service.get_visits()


@pytest.mark.asyncio
async def test_homework_service_fetch_and_submit_comment():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/homework/operations/list"):
            page = request.url.params.get("page")
            if page == "1":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "id": 42,
                            "name_spec": "Python",
                            "theme": "Классы",
                            "comment": "Решить задачи 1-3",
                        }
                    ],
                )
            return httpx.Response(200, json=[])
        if request.url.path.endswith("/homework/operations/create"):
            return httpx.Response(200, json={"id": 9001})
        return httpx.Response(404)

    async with JournalApiClient(token="tok", transport=httpx.MockTransport(handler)) as client:
        service = HomeworkService(client)
        assignments = await service.fetch_assignments()
        assert len(assignments) == 1
        assert assignments[0].source_id == "top-academy:42"
        assert assignments[0].title == "Классы"

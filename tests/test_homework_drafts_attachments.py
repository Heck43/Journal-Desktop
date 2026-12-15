"""Tests for homework draft auto-save (SQLite) and lazy attachment preview (file_ingest)."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import httpx
import pytest
from PySide6.QtWidgets import QApplication, QFrame

from api.client import JournalApiClient
from api.schemas import DiaryAssignment, DiaryAttachment
from services.homework_service import HomeworkService
from storage.cache import LocalCacheStore
from storage.vault import EncryptedCredentialsVault
from ui.controller import AppController
from ui.homework_view import HomeworkEntry, HomeworkSubmitDialog, HomeworkView
from ui.main_window import MainWindow


def _qapp() -> QApplication:
    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)
    return app


def test_homework_view_drafts_preserve_per_assignment_and_clear() -> None:
    _qapp()
    view = HomeworkView()
    emitted: list[tuple[str, str, str]] = []
    view.draft_changed.connect(lambda aid, text, fp: emitted.append((aid, text, fp)))

    entries = [
        HomeworkEntry("hw-1", "Python", "Первое ДЗ", "2026-12-14", "Активно", "Условие 1"),
        HomeworkEntry("hw-2", "SQL", "Второе ДЗ", "2026-12-16", "Активно", "Условие 2"),
    ]
    view.set_entries(entries, source="online")

    view._schedule_draft_emit("hw-1", "Мой черновик по Python", "")
    view._emit_pending_draft()

    assert ("hw-1", "Мой черновик по Python", "") in emitted
    assert view._drafts["hw-1"] == ("Мой черновик по Python", "")

    dlg = HomeworkSubmitDialog(entries[0], *view._drafts["hw-1"], view)
    assert dlg._comment_edit.toPlainText() == "Мой черновик по Python"
    dlg.close()

    view.clear_draft("hw-1")
    assert "hw-1" not in view._drafts
    view.close()


def test_controller_persists_and_restores_homework_drafts_in_sqlite(tmp_path: Path) -> None:
    _qapp()
    db_path = tmp_path / "journal.db"
    cache = LocalCacheStore(db_path)
    cache.put(
        "homework",
        "list",
        [
            DiaryAssignment(
                subject="Python",
                title="Черновик тест",
                instructions="Проверь сохранение",
                source_id="hw-draft-1",
                attachments=[
                    DiaryAttachment(
                        filename="guide.txt",
                        source_key="att-1",
                        download_url="https://journal.top-academy.ru/files/guide.txt",
                    )
                ],
            ).model_dump(mode="json", exclude={"attachments": {"__all__": {"raw_bytes"}}})
        ],
    )

    win1 = MainWindow()
    ctrl1 = AppController(
        win1,
        vault=EncryptedCredentialsVault(tmp_path / "vault.enc"),
        cache=cache,
    )
    hw_view1 = win1.homework_view()
    hw_view1._schedule_draft_emit("hw-draft-1", "Сохранённый ответ до перезапуска", "")
    hw_view1._emit_pending_draft()
    win1.close()
    del ctrl1

    # Reopen with fresh cache & controller -> draft should be restored automatically
    win2 = MainWindow()
    ctrl2 = AppController(
        win2,
        vault=EncryptedCredentialsVault(tmp_path / "vault.enc"),
        cache=LocalCacheStore(db_path),
    )
    try:
        hw_view2 = win2.homework_view()
        assert hw_view2._drafts.get("hw-draft-1") == ("Сохранённый ответ до перезапуска", "")
        assert hw_view2.entries()[0].attachment_name == "guide.txt"
        assert hw_view2.entries()[0].attachment_url == ""
        assert not ctrl2.is_demo_mode
    finally:
        win2.close()

    from ui.controller import _assignment_to_entry

    live_entry = _assignment_to_entry(
        DiaryAssignment(
            subject="Python",
            title="Live",
            instructions="",
            source_id="hw-live",
            attachments=[
                DiaryAttachment(
                    filename="guide.txt",
                    source_key="att-1",
                    download_url="https://journal.top-academy.ru/files/guide.txt",
                )
            ],
        )
    )
    assert live_entry.attachment_url == "https://journal.top-academy.ru/files/guide.txt"


@pytest.mark.asyncio
async def test_homework_service_inspect_attachment_extracts_text() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/files/task.py"):
            return httpx.Response(
                200,
                content=b"def solve():\n    return 42\n",
                headers={"content-type": "text/x-python"},
            )
        return httpx.Response(404)

    client = JournalApiClient(transport=httpx.MockTransport(handler))
    client.set_token("tok-att-test")
    try:
        svc = HomeworkService(client)
        analysis = await svc.inspect_attachment(
            "task.py",
            "https://journal.top-academy.ru/files/task.py",
        )
        assert analysis.extraction_status == "extracted"
        assert analysis.extracted_text is not None
        assert "return 42" in analysis.extracted_text

        missing = await svc.inspect_attachment("empty.pdf", "")
        assert missing.extraction_status == "error"
    finally:
        await client.aclose()


def test_homework_view_attachment_preview_signal_and_dialog() -> None:
    _qapp()
    entry = HomeworkEntry(
        "hw-att",
        "Python",
        "С вложением",
        "2026-12-20",
        "Активно",
        "Изучи файл",
        attachment_name="spec.txt",
        attachment_url="https://journal.top-academy.ru/files/spec.txt",
    )
    dlg = HomeworkSubmitDialog(entry)
    requests: list[tuple[str, str, str]] = []
    opened: list[tuple[str, str, str]] = []
    dlg.attachment_preview_requested.connect(
        lambda aid, name, url: requests.append((aid, name, url))
    )
    dlg.attachment_open_requested.connect(
        lambda aid, name, url: opened.append((aid, name, url))
    )

    dlg._preview_btn.click()
    assert requests == [("hw-att", "spec.txt", "https://journal.top-academy.ru/files/spec.txt")]

    dlg._open_btn.click()
    assert opened == [("hw-att", "spec.txt", "https://journal.top-academy.ru/files/spec.txt")]
    dlg.close()


@pytest.mark.asyncio
async def test_homework_service_download_attachment_to_disk_sniffs_extension(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/files/download"):
            return httpx.Response(200, content=b"%PDF-1.7\n%mock-pdf-body")
        return httpx.Response(404)

    client = JournalApiClient(transport=httpx.MockTransport(handler))
    client.set_token("tok-dl-test")
    try:
        svc = HomeworkService(client)
        saved = await svc.download_attachment_to_disk(
            "../../homework_file",
            "https://journal.top-academy.ru/files/download",
            tmp_path / "attachments",
        )
        assert saved.exists()
        assert saved.parent == tmp_path / "attachments"
        assert saved.name == "homework_file.pdf"
        assert saved.read_bytes().startswith(b"%PDF-1.7")
    finally:
        await client.aclose()


def test_homework_view_long_subject_and_attachment_do_not_overflow_width() -> None:
    app = _qapp()
    view = HomeworkView()
    view.resize(820, 620)
    view.show()

    long_subject = "Иностранный язык в профессиональной деятельности РПО (очень длинное название)"
    long_attachment = "AJEtvKJ_MTPM08I5ZtqLyTFa9JVh454_very_long_token_filename_without_spaces.pdf"
    view.set_entries(
        [
            HomeworkEntry(
                "hw-long",
                long_subject,
                "Очень длинный заголовок домашнего задания для проверки переноса",
                "2026-12-20",
                "Активно",
                "Условие",
                attachment_name=long_attachment,
                attachment_url="https://journal.top-academy.ru/files/long.pdf",
            )
        ],
        source="online",
    )
    app.processEvents()

    cards = view.findChildren(QFrame, "hwCard")
    assert len(cards) == 1
    assert cards[0].width() <= 280
    assert cards[0].width() == view._grid_geometry()[1]
    view.close()


def test_normalise_item_replaces_literal_null_theme() -> None:
    from api.homework_adapter import _normalise_item

    item = _normalise_item({"id": 101, "name_spec": "Английский", "theme": "null"})
    assert item is not None
    assert item.title == "Домашнее задание"


def test_homework_view_displays_subject_and_fuzzy_searches_middle_words() -> None:
    _qapp()
    view = HomeworkView()
    view.set_entries(
        [
            HomeworkEntry("1", "Основы философии", "Эссе", "2026-12-20", "Активно", "Текст"),
            HomeworkEntry("2", "Базы данных SQL", "Запросы", "2026-12-21", "Сдано", "Текст"),
        ],
        source="online",
    )

    view._search_input.setText("философии")
    assert view.visible_count() == 1
    assert view.filtered_entries()[0].assignment_id == "1"

    # Typo-tolerant match ("филосовия" -> "Основы философии")
    view._search_input.setText("филосовия")
    assert view.visible_count() == 1
    assert view.filtered_entries()[0].assignment_id == "1"
    view.close()

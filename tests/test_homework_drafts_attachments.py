"""Tests for homework draft auto-save (SQLite) and lazy attachment preview (file_ingest)."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import httpx
import pytest
from PySide6.QtWidgets import QApplication

from api.client import JournalApiClient
from api.schemas import DiaryAssignment, DiaryAttachment
from services.homework_service import HomeworkService
from storage.cache import LocalCacheStore
from storage.vault import EncryptedCredentialsVault
from ui.controller import AppController
from ui.homework_view import HomeworkEntry, HomeworkView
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

    # Edit draft on hw-1 and switch to hw-2 (should flush hw-1 draft immediately)
    view._comment_edit.setPlainText("Мой черновик по Python")
    view._list.setCurrentRow(1)

    assert ("hw-1", "Мой черновик по Python", "") in emitted
    assert view._comment_edit.toPlainText() == ""

    # Edit draft on hw-2 and switch back to hw-1 -> hw-1 draft restored
    view._comment_edit.setPlainText("SELECT * FROM users;")
    view._list.setCurrentRow(0)

    assert view._comment_edit.toPlainText() == "Мой черновик по Python"
    assert not view._draft_status_label.isHidden()

    # Clear draft on hw-1
    view.clear_draft("hw-1")
    assert view._comment_edit.toPlainText() == ""
    assert view._draft_status_label.isHidden()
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
    hw_view1._comment_edit.setPlainText("Сохранённый ответ до перезапуска")
    hw_view1._flush_draft()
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
        assert hw_view2._comment_edit.toPlainText() == "Сохранённый ответ до перезапуска"
        assert not hw_view2._preview_attachment_btn.isHidden()
        assert hw_view2.selected_entry() is not None
        # download_url is intentionally excluded from serialized SQLite cache for security
        assert hw_view2.selected_entry().attachment_name == "guide.txt"
        assert hw_view2.selected_entry().attachment_url == ""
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
    view = HomeworkView()
    requests: list[tuple[str, str, str]] = []
    view.attachment_preview_requested.connect(
        lambda aid, name, url: requests.append((aid, name, url))
    )

    view.set_entries(
        [
            HomeworkEntry(
                "hw-att",
                "Python",
                "С вложением",
                "2026-12-20",
                "Активно",
                "Изучи файл",
                attachment_name="spec.txt",
                attachment_url="https://journal.top-academy.ru/files/spec.txt",
            )
        ],
        source="online",
    )
    assert not view._preview_attachment_btn.isHidden()
    view._preview_attachment_btn.click()
    assert requests == [("hw-att", "spec.txt", "https://journal.top-academy.ru/files/spec.txt")]

    dlg = view.show_attachment_preview("spec.txt", "Содержимое файла")
    assert dlg.windowTitle() == "Вложение: spec.txt"
    dlg.close()

    opened: list[tuple[str, str, str]] = []
    view.attachment_open_requested.connect(
        lambda aid, name, url: opened.append((aid, name, url))
    )
    view._open_attachment_btn.click()
    assert opened == [("hw-att", "spec.txt", "https://journal.top-academy.ru/files/spec.txt")]
    view.close()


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

    assert view._attachment_bar.isVisible()
    assert view._submit_btn.isVisible()
    assert view._open_attachment_btn.geometry().right() <= view.width()
    assert view._submit_btn.geometry().right() <= view.width()
    view.close()


def test_normalise_item_replaces_literal_null_theme() -> None:
    from api.homework_adapter import _normalise_item

    item = _normalise_item({"id": 101, "name_spec": "Английский", "theme": "null"})
    assert item is not None
    assert item.title == "Домашнее задание"


def test_homework_composer_shown_only_for_active_assignments() -> None:
    _qapp()
    view = HomeworkView()
    view.show()
    view.set_entries(
        [
            HomeworkEntry("a", "Python", "Активное", "2026-12-20", "Активно", "Текст"),
            HomeworkEntry("s", "Python", "Сданное", "2026-12-20", "Сдано", "Текст"),
            HomeworkEntry(
                "c", "Python", "Проверенное", "2026-12-20", "Проверено", "Текст", grade="12"
            ),
        ],
        source="online",
    )
    composer = view._composer_panel

    view._list.setCurrentRow(0)
    assert composer.isVisible()
    assert view._submit_btn.isVisible()

    view._list.setCurrentRow(1)
    assert not composer.isVisible()
    assert not view._submit_btn.isVisible()

    view._list.setCurrentRow(2)
    assert not composer.isVisible()
    assert view._feedback_card.isVisible()

    view._list.setCurrentRow(0)
    assert composer.isVisible()
    view.close()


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

    first_item = view._list.item(0)
    assert first_item is not None
    assert first_item.text().startswith("●  Эссе\nОсновы философии")

    # Middle substring match
    view._search_input.setText("философии")
    assert view.visible_count() == 1
    assert view.selected_entry() is not None
    assert view.selected_entry().assignment_id == "1"

    # Typo-tolerant match ("филосовия" -> "Основы философии")
    view._search_input.setText("филосовия")
    assert view.visible_count() == 1
    assert view.selected_entry() is not None
    assert view.selected_entry().assignment_id == "1"
    view.close()

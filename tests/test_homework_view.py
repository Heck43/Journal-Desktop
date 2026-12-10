"""Headless PySide6 tests for HomeworkView."""

from __future__ import annotations

import os
from collections.abc import Generator

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from ui.homework_view import HomeworkEntry, HomeworkView
from ui.theme import apply_theme


@pytest.fixture(scope="session")
def qapp() -> Generator[QApplication, None, None]:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    assert isinstance(app, QApplication)
    apply_theme(app)
    yield app


def _sample_entries() -> list[HomeworkEntry]:
    return [
        HomeworkEntry(
            assignment_id="hw-1",
            subject="Python",
            title="Асинхронный парсер",
            deadline="2026-12-15",
            status="Активные",
            description="Реализовать асинхронный сборщик данных на asyncio.",
            attachment_name="spec_hw1.pdf",
            has_existing_submission=False,
        ),
        HomeworkEntry(
            assignment_id="hw-2",
            subject="Базы данных",
            title="Индексы в SQLite",
            deadline="2026-12-12",
            status="Сдано",
            description="Добавить составные индексы и сравнить EXPLAIN QUERY PLAN.",
            attachment_name="",
            has_existing_submission=True,
        ),
        HomeworkEntry(
            assignment_id="hw-3",
            subject="Алгоритмы",
            title="Поиск кратчайшего пути",
            deadline="2026-12-10",
            status="Проверено",
            description="Реализовать алгоритм Дейкстры для взвешенного графа.",
            attachment_name="graph.txt",
            has_existing_submission=True,
            grade="12",
            teacher_comment="Отличная реализация.",
        ),
    ]


def test_homework_view_states_and_source_badge(qapp: QApplication) -> None:
    view = HomeworkView()
    assert view.state() == "empty"
    assert view.source_status() is None

    view.set_loading()
    assert view.state() == "loading"
    assert not view._refresh_btn.isEnabled()

    refreshes: list[bool] = []
    view.refresh_requested.connect(lambda: refreshes.append(True))
    view.set_error("Таймаут сервера", source="offline", updated_at="09:40")
    assert view.state() == "error"
    assert view.source_status() == "offline"
    assert view._source_badge.text() == "Оффлайн"
    assert view._updated_label.text() == "Обновлено: 09:40"
    assert view._error_label.text() == "Таймаут сервера"
    view._retry_btn.click()
    assert refreshes == [True]

    view.set_entries(_sample_entries(), source="cache", updated_at="10:15")
    assert view.state() == "data"
    assert view.source_status() == "cache"
    assert view._source_badge.text() == "Кэш"
    assert view._updated_label.text() == "Обновлено: 10:15"
    assert view.row_count() == 3

    view.set_entries([], source="online")
    assert view.state() == "empty"
    assert view.source_status() == "online"
    assert view._source_badge.text() == "Онлайн"
    assert view.row_count() == 0
    view.close()


def test_homework_master_detail_and_filtering(qapp: QApplication) -> None:
    view = HomeworkView()
    view.set_entries(_sample_entries(), source="online")

    # First row is selected automatically.
    assert view.selected_entry() is not None
    assert view.selected_entry().assignment_id == "hw-1"
    assert view._detail_title.text() == "Асинхронный парсер"
    assert view._detail_subject.text() == "Python"
    assert view._detail_attachment.text() == "spec_hw1.pdf"

    # Select third row and verify detail pane updates.
    view.list_widget().setCurrentRow(2)
    assert view.selected_entry().assignment_id == "hw-3"
    assert view._detail_title.text() == "Поиск кратчайшего пути"
    assert view._detail_grade.text() == "12"
    assert view._detail_teacher_comment.text() == "Отличная реализация."

    # Status filter: Сдано.
    view._status_filter.setCurrentText("Сдано")
    assert view.row_count() == 1
    assert view.selected_entry().assignment_id == "hw-2"

    # Status filter: Проверено.
    view._status_filter.setCurrentText("Проверено")
    assert view.row_count() == 1
    assert view.selected_entry().assignment_id == "hw-3"

    # Status filter: Активные.
    view._status_filter.setCurrentText("Активные")
    assert view.row_count() == 1
    assert view.selected_entry().assignment_id == "hw-1"

    # Search filter across all statuses.
    view._status_filter.setCurrentText("Все")
    view._search_input.setText("sqlite")
    assert view.row_count() == 1
    assert view.selected_entry().assignment_id == "hw-2"

    # No matching items clears details.
    view._search_input.setText("несуществующий предмет")
    assert view.row_count() == 0
    assert view.selected_entry() is None
    assert not view._submit_btn.isEnabled()
    view.close()


def test_homework_uniqueness_check(qapp: QApplication) -> None:
    view = HomeworkView()
    view.set_entries(
        _sample_entries(),
        source="online",
        peer_texts=["Реализовать асинхронный сборщик данных на asyncio и aiohttp."],
    )
    view.list_widget().setCurrentRow(0)

    view._comment_edit.setPlainText("")
    view._check_uniqueness_btn.click()
    assert "Введите текст" in view._uniqueness_label.text()

    view._comment_edit.setPlainText("Реализовать асинхронный сборщик данных на asyncio и aiohttp.")
    view._check_uniqueness_btn.click()
    assert "совпадение 100%" in view._uniqueness_label.text()

    view._comment_edit.setPlainText("Совершенно уникальный собственный код без совпадений")
    view._check_uniqueness_btn.click()
    assert "Уникальность: 100%" in view._uniqueness_label.text()
    view.close()


def test_homework_submit_and_overwrite_confirmation(
    qapp: QApplication,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    view = HomeworkView()
    view.set_entries(_sample_entries(), source="online")

    emitted: list[tuple[str, str, str, bool]] = []
    view.submit_requested.connect(
        lambda aid, comment, path, overwrite: emitted.append((aid, comment, path, overwrite))
    )

    # hw-1 has no existing submission: emits immediately with allow_overwrite=False.
    view.list_widget().setCurrentRow(0)
    view._comment_edit.setPlainText("Готовое решение")
    view.set_selected_file("C:/tmp/solution.zip")
    view._submit_btn.click()
    assert emitted == [("hw-1", "Готовое решение", "C:/tmp/solution.zip", False)]

    # hw-2 has existing submission: declining QMessageBox prevents emit.
    view.list_widget().setCurrentRow(1)
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.No,
    )
    view._submit_btn.click()
    assert len(emitted) == 1

    # Accepting QMessageBox emits with allow_overwrite=True.
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )
    view._submit_btn.click()
    assert emitted[-1] == ("hw-2", "Готовое решение", "C:/tmp/solution.zip", True)
    view.close()

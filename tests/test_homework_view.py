"""Headless PySide6 tests for HomeworkView card grid, HomeworkSubmitDialog, and LoginDialog."""

from __future__ import annotations

import os
from collections.abc import Generator

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QMessageBox,
    QPushButton,
)

from ui.homework_view import HomeworkEntry, HomeworkSubmitDialog, HomeworkView
from ui.login_dialog import LoginDialog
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
            deadline="2099-12-15",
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
    assert len(view.findChildren(QFrame, "hwCard")) == 3

    view.set_entries([], source="online")
    assert view.state() == "empty"
    assert view.source_status() == "online"
    assert view._source_badge.text() == "Онлайн"
    assert view.row_count() == 0
    view.close()


def test_homework_card_grid_and_filtering(qapp: QApplication) -> None:
    view = HomeworkView()
    view.set_entries(_sample_entries(), source="online")
    assert len(view.findChildren(QFrame, "hwCard")) == 3

    pills = {
        pill.text().rsplit(" ", 1)[0].strip(): pill
        for pill in view.findChildren(QPushButton, "filterPill")
    }
    assert set(pills) == {"Все", "Активные", "Сдано", "Проверено"}

    pills["Сдано"].click()
    assert view.row_count() == 1
    assert [e.assignment_id for e in view.filtered_entries()] == ["hw-2"]

    pills["Проверено"].click()
    assert view.row_count() == 1
    assert [e.assignment_id for e in view.filtered_entries()] == ["hw-3"]

    pills["Активные"].click()
    assert view.row_count() == 1
    assert [e.assignment_id for e in view.filtered_entries()] == ["hw-1"]

    pills["Все"].click()
    view._search_input.setText("sqlite")
    assert view.row_count() == 1
    assert [e.assignment_id for e in view.filtered_entries()] == ["hw-2"]

    view._search_input.setText("несуществующий предмет")
    assert view.row_count() == 0
    assert view._stack.currentWidget() is view._empty_page
    view.close()


def test_homework_modal_submit_and_overwrite_confirmation(
    qapp: QApplication,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entries = _sample_entries()

    # hw-1: no existing submission
    dlg1 = HomeworkSubmitDialog(entries[0])
    emitted: list[tuple[str, str, str, bool]] = []
    dlg1.submit_requested.connect(
        lambda aid, comment, path, overwrite: emitted.append((aid, comment, path, overwrite))
    )
    assert not dlg1._submit_btn.isEnabled()

    dlg1._set_file_path("C:/tmp/solution.zip")
    assert dlg1._submit_btn.isEnabled()
    dlg1._set_file_path("")
    assert not dlg1._submit_btn.isEnabled()

    dlg1._comment_edit.setPlainText("Готовое решение")
    dlg1._set_file_path("C:/tmp/solution.zip")
    dlg1._submit_btn.click()
    assert emitted == [("hw-1", "Готовое решение", "C:/tmp/solution.zip", False)]
    dlg1.close()

    # hw-2: existing submission -> declining QMessageBox prevents emit
    dlg2 = HomeworkSubmitDialog(entries[1])
    dlg2.submit_requested.connect(
        lambda aid, comment, path, overwrite: emitted.append((aid, comment, path, overwrite))
    )
    dlg2._comment_edit.setPlainText("Готовое решение")
    dlg2._set_file_path("C:/tmp/solution.zip")
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.No,
    )
    dlg2._submit_btn.click()
    assert len(emitted) == 1

    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes,
    )
    dlg2._submit_btn.click()
    assert emitted[-1] == ("hw-2", "Готовое решение", "C:/tmp/solution.zip", True)
    dlg2.close()


def test_homework_modal_feedback_and_submission_card(qapp: QApplication) -> None:
    entry = HomeworkEntry(
        assignment_id="hw-s",
        subject="SQL",
        title="Сдано",
        deadline="2026-12-01",
        status="Проверено",
        description="Условие.",
        grade="5",
        teacher_comment="Отлично!",
        submitted_answer="Мой ответ",
        submitted_filename="work.docx",
    )
    dlg = HomeworkSubmitDialog(entry)
    fb_card = dlg.findChild(QFrame, "hwFeedbackCard")
    assert fb_card is not None
    assert "work.docx" in fb_card.findChildren(type(dlg._file_label))[0].text()
    assert "Мой ответ" in fb_card.findChildren(type(dlg._file_label))[0].text()
    assert "Отлично!" in fb_card.findChildren(type(dlg._file_label))[0].text()
    dlg.close()


def test_homework_subject_filter_and_pill_counts(qapp: QApplication) -> None:
    view = HomeworkView()
    view.set_entries(_sample_entries(), source="online")

    completer = view._search_input.completer()
    assert completer is not None
    assert completer.filterMode() == Qt.MatchFlag.MatchContains
    assert completer.model().stringList() == ["Все предметы", "Python", "Алгоритмы", "Базы данных"]

    completer.setCompletionPrefix("баз")
    assert completer.completionCount() == 1
    assert completer.currentCompletion() == "Базы данных"

    view._search_input.setText("Python")
    assert [e.assignment_id for e in view.filtered_entries()] == ["hw-1"]
    pills = {
        pill.text().rsplit(" ", 1)[0].strip(): pill
        for pill in view.findChildren(QPushButton, "filterPill")
    }
    assert "(3)" in pills["Все"].text()
    assert "(1)" in pills["Активные"].text()

    view._search_input.clear()
    assert view.row_count() == 3
    view.close()


def test_login_dialog_error_display_and_mode_switch(qapp: QApplication) -> None:
    dialog = LoginDialog()
    dialog.show()

    assert dialog.isModal()
    assert dialog.findChild(QFrame, "loginCard") is not None
    assert dialog.mode() == "unlock"
    assert dialog._username_group.isHidden()
    assert dialog._username_input.isHidden()
    assert dialog._error_label.isHidden()
    assert dialog._submit_btn.text() == "Разблокировать"

    dialog.show_error("Неверный мастер-пароль")
    assert dialog._error_label.isVisible()
    assert dialog._error_label.text() == "Неверный мастер-пароль"

    dialog.set_error("Ошибка расшифровки")
    assert dialog._error_label.isVisible()
    assert dialog._error_label.text() == "Ошибка расшифровки"

    dialog._mode_toggle_btn.click()
    assert dialog.mode() == "login"
    assert dialog._error_label.isHidden()
    assert dialog._error_label.text() == ""
    assert dialog._username_group.isVisible()
    assert dialog._username_input.isVisible()
    assert dialog._submit_btn.text() == "Войти"

    dialog.set_error("Неверный логин или пароль")
    assert dialog._error_label.isVisible()
    dialog._mode_toggle_btn.click()
    assert dialog.mode() == "unlock"
    assert dialog._error_label.isHidden()
    assert dialog._error_label.text() == ""
    assert dialog._username_group.isHidden()
    assert dialog._username_input.isHidden()

    dialog.set_error("Временная ошибка")
    assert dialog._error_label.isVisible()
    dialog.set_error("")
    assert dialog._error_label.isHidden()
    dialog.close()


def test_login_dialog_validation_loading_and_signals(qapp: QApplication) -> None:
    dialog = LoginDialog(mode="unlock")
    dialog.show()

    unlocks: list[str] = []
    logins: list[tuple[str, str]] = []
    demos: list[bool] = []
    dialog.unlock_requested.connect(unlocks.append)
    dialog.login_requested.connect(lambda u, p: logins.append((u, p)))
    dialog.demo_requested.connect(lambda: demos.append(True))

    dialog._submit_btn.click()
    assert unlocks == []
    assert dialog._error_label.isVisible()
    assert "мастер-пароль" in dialog._error_label.text().lower()

    dialog._password_input.setText("secret-pass")
    dialog._submit_btn.click()
    assert dialog._error_label.isHidden()
    assert unlocks == ["secret-pass"]

    dialog.set_mode("login")
    dialog._username_input.setText("   ")
    dialog._password_input.setText("portal-pass")
    dialog._submit_btn.click()
    assert logins == []
    assert dialog._error_label.isVisible()
    assert "логин и пароль" in dialog._error_label.text().lower()

    dialog._username_input.setText("student@example.com")
    dialog._password_input.setText("")
    dialog._submit_btn.click()
    assert logins == []
    assert dialog._error_label.isVisible()

    dialog._username_input.setText("  student@example.com  ")
    dialog._password_input.setText(" portal-pass ")
    dialog._submit_btn.click()
    assert dialog._error_label.isHidden()
    assert logins == [("student@example.com", " portal-pass ")]

    dialog.set_error("Какая-то ошибка")
    dialog._demo_btn.click()
    assert dialog._error_label.isHidden()
    assert demos == [True]

    dialog.set_loading(True, "Подключение...")
    assert dialog._progress_bar.isVisible()
    assert dialog._status_label.isVisible()
    assert dialog._status_label.text() == "Подключение..."
    assert not dialog._submit_btn.isEnabled()
    assert not dialog._username_input.isEnabled()
    assert not dialog._password_input.isEnabled()
    dialog._on_submit()
    dialog._on_demo_clicked()
    assert len(logins) == 1
    assert len(demos) == 1

    dialog.set_loading(False)
    assert dialog._progress_bar.isHidden()
    assert dialog._status_label.isHidden()
    assert dialog._submit_btn.isEnabled()
    dialog.close()

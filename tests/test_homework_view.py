"""Headless PySide6 tests for HomeworkView and LoginDialog."""

from __future__ import annotations

import os
from collections.abc import Generator

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QLabel,
    QListWidget,
    QMessageBox,
    QProgressBar,
    QPushButton,
)

from ui.homework_view import HomeworkEntry, HomeworkView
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
    view._comment_edit.setPlainText("Готовое решение")
    view.set_selected_file("C:/tmp/solution.zip")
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


def test_homework_filter_pills_exclusivity_sync_and_list_filtering(qapp: QApplication) -> None:
    view = HomeworkView()
    view.set_entries(_sample_entries(), source="online")

    pills = {pill.text(): pill for pill in view.findChildren(QPushButton, "filterPill")}
    assert set(pills) == {"Все", "Активные", "Сдано", "Проверено"}

    hw_list = view.findChild(QListWidget, "hwList")
    assert hw_list is view.list_widget()

    expected = [
        ("Все", ["hw-1", "hw-2", "hw-3"]),
        ("Активные", ["hw-1"]),
        ("Сдано", ["hw-2"]),
        ("Проверено", ["hw-3"]),
        ("Все", ["hw-1", "hw-2", "hw-3"]),
    ]

    for target_label, expected_ids in expected:
        pills[target_label].click()
        assert view._status_filter.currentText() == target_label
        for label, pill in pills.items():
            assert pill.property("active") == ("true" if label == target_label else "false")
        assert hw_list.count() == len(expected_ids)
        assert [entry.assignment_id for entry in view._filtered_entries] == expected_ids

    # Programmatic combo updates also keep pill active properties synchronized.
    view._status_filter.setCurrentText("Сдано")
    assert pills["Сдано"].property("active") == "true"
    assert all(pill.property("active") == "false" for label, pill in pills.items() if label != "Сдано")
    assert hw_list.count() == 1
    assert view.selected_entry() is not None
    assert view.selected_entry().assignment_id == "hw-2"
    view.close()


def test_homework_inspector_status_badge_and_feedback_card_visibility(qapp: QApplication) -> None:
    entries = [
        HomeworkEntry(
            assignment_id="hw-none",
            subject="Python",
            title="Без отзыва",
            deadline="2026-12-15",
            status="Активные",
            description="Описание активного задания.",
            grade="   ",
            teacher_comment="",
        ),
        HomeworkEntry(
            assignment_id="hw-grade-only",
            subject="SQL",
            title="Только оценка",
            deadline="2026-12-14",
            status="На проверке",
            description="Описание сданного задания.",
            grade="11",
            teacher_comment="   ",
        ),
        HomeworkEntry(
            assignment_id="hw-comment-only",
            subject="C++",
            title="Только комментарий",
            deadline="2026-12-13",
            status="Сдано",
            description="Описание с комментарием.",
            grade="",
            teacher_comment="Добавьте обработку граничных случаев.",
        ),
        HomeworkEntry(
            assignment_id="hw-both",
            subject="Алгоритмы",
            title="Оценка и комментарий",
            deadline="2026-12-12",
            status="Проверено",
            description="Описание проверенного задания.",
            grade="12",
            teacher_comment="Отличная реализация.",
        ),
    ]

    view = HomeworkView()
    view.show()
    view.set_entries(entries, source="online")

    status_badge = view.findChild(QLabel, "hwStatusBadge")
    inspector_card = view.findChild(QFrame, "hwInspectorCard")
    feedback_card = view.findChild(QFrame, "hwFeedbackCard")
    assert status_badge is not None
    assert inspector_card is not None
    assert feedback_card is not None
    assert inspector_card.isVisible()

    # Neither grade nor comment -> feedback card hidden; status bucket "active".
    view.list_widget().setCurrentRow(0)
    assert status_badge.isVisible()
    assert status_badge.text() == "Активные"
    assert status_badge.property("hwStatus") == "active"
    assert view._description_view.toPlainText() == "Описание активного задания."
    assert feedback_card.isHidden()

    # Grade only -> feedback card and grade visible, teacher comment hidden; status bucket "submitted".
    view.list_widget().setCurrentRow(1)
    assert status_badge.text() == "На проверке"
    assert status_badge.property("hwStatus") == "submitted"
    assert feedback_card.isVisible()
    assert view._detail_grade.isVisible()
    assert view._detail_grade.text() == "11"
    assert view._detail_teacher_comment.isHidden()

    # Comment only -> feedback card and teacher comment visible, grade hidden; status bucket "submitted".
    view.list_widget().setCurrentRow(2)
    assert status_badge.text() == "Сдано"
    assert status_badge.property("hwStatus") == "submitted"
    assert feedback_card.isVisible()
    assert view._detail_grade.isHidden()
    assert view._detail_teacher_comment.isVisible()
    assert view._detail_teacher_comment.text() == "Добавьте обработку граничных случаев."

    # Both grade and comment -> all feedback elements visible; status bucket "checked".
    view.list_widget().setCurrentRow(3)
    assert status_badge.text() == "Проверено"
    assert status_badge.property("hwStatus") == "checked"
    assert feedback_card.isVisible()
    assert view._detail_grade.isVisible()
    assert view._detail_teacher_comment.isVisible()

    # Clearing selection hides status badge and feedback card.
    view._search_input.setText("нет совпадений")
    assert status_badge.isHidden()
    assert feedback_card.isHidden()
    view.close()


def test_homework_composer_uniqueness_bar_updates_and_resets_on_switch(qapp: QApplication) -> None:
    view = HomeworkView()
    view.show()
    view.set_entries(
        _sample_entries(),
        source="online",
        peer_texts=["Реализовать асинхронный сборщик данных на asyncio и aiohttp."],
    )

    composer_panel = view.findChild(QFrame, "composerPanel")
    uniqueness_bar = view.findChild(QProgressBar, "uniquenessBar")
    assert composer_panel is not None
    assert uniqueness_bar is not None
    assert uniqueness_bar.minimum() == 0
    assert uniqueness_bar.maximum() == 100
    assert uniqueness_bar.isHidden()
    assert uniqueness_bar.value() == 0

    # Empty comment keeps bar hidden.
    view._comment_edit.setPlainText("   ")
    view._check_uniqueness_btn.click()
    assert uniqueness_bar.isHidden()
    assert view._uniqueness_label.isVisible()

    # Exact peer match -> 0% uniqueness.
    view._comment_edit.setPlainText("Реализовать асинхронный сборщик данных на asyncio и aiohttp.")
    view._check_uniqueness_btn.click()
    assert uniqueness_bar.isVisible()
    assert uniqueness_bar.value() == 0

    # Partial overlap -> strictly between 0 and 100.
    view._comment_edit.setPlainText(
        "Реализовать асинхронный сборщик данных с совершенно другим модулем хранения."
    )
    view._check_uniqueness_btn.click()
    assert uniqueness_bar.isVisible()
    assert 0 < uniqueness_bar.value() < 100

    # Unique answer with zero token overlap -> 100% uniqueness.
    view._comment_edit.setPlainText("Алгоритм Дейкстры вычисляет кратчайшие пути графа.")
    view._check_uniqueness_btn.click()
    assert uniqueness_bar.isVisible()
    assert uniqueness_bar.value() == 100

    # Switching assignment resets the bar and hides both indicators.
    view.list_widget().setCurrentRow(1)
    assert uniqueness_bar.isHidden()
    assert uniqueness_bar.value() == 0
    assert view._uniqueness_label.isHidden()
    assert view._uniqueness_label.text() == ""

    # No peer texts -> local check reports 100% (composer is only shown for active tasks).
    view.list_widget().setCurrentRow(0)
    view.set_peer_texts([])
    view._comment_edit.setPlainText("Любой непустой текст решения.")
    view._check_uniqueness_btn.click()
    assert uniqueness_bar.isVisible()
    assert uniqueness_bar.value() == 100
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

    # Switching unlock -> login clears error and shows username field.
    dialog._mode_toggle_btn.click()
    assert dialog.mode() == "login"
    assert dialog._error_label.isHidden()
    assert dialog._error_label.text() == ""
    assert dialog._username_group.isVisible()
    assert dialog._username_input.isVisible()
    assert dialog._submit_btn.text() == "Войти"

    # Switching login -> unlock clears error and hides username field.
    dialog.set_error("Неверный логин или пароль")
    assert dialog._error_label.isVisible()
    dialog._mode_toggle_btn.click()
    assert dialog.mode() == "unlock"
    assert dialog._error_label.isHidden()
    assert dialog._error_label.text() == ""
    assert dialog._username_group.isHidden()
    assert dialog._username_input.isHidden()

    # Empty message to set_error hides the error label.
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

    # Empty master password fails validation without emitting.
    dialog._submit_btn.click()
    assert unlocks == []
    assert dialog._error_label.isVisible()
    assert "мастер-пароль" in dialog._error_label.text().lower()

    # Valid master password clears error and emits unlock_requested.
    dialog._password_input.setText("secret-pass")
    dialog._submit_btn.click()
    assert dialog._error_label.isHidden()
    assert unlocks == ["secret-pass"]

    # Login mode validation: missing username or password blocks submit.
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

    # Valid login trims username and keeps password intact.
    dialog._username_input.setText("  student@example.com  ")
    dialog._password_input.setText(" portal-pass ")
    dialog._submit_btn.click()
    assert dialog._error_label.isHidden()
    assert logins == [("student@example.com", " portal-pass ")]

    # Demo mode clears error and emits demo_requested.
    dialog.set_error("Какая-то ошибка")
    dialog._demo_btn.click()
    assert dialog._error_label.isHidden()
    assert demos == [True]

    # Loading state disables controls and guards against duplicate submissions.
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

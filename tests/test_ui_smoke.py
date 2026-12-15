"""Headless PySide6 smoke tests for UI shell, states, and AsyncWorker."""

from __future__ import annotations

import os
from collections.abc import Generator

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEventLoop, Qt, QThreadPool, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QPushButton

from ui.dashboard_view import DashboardView
from ui.login_dialog import LoginDialog
from ui.main_window import CommandPaletteDialog, MainWindow
from ui.schedule_view import ScheduleEntry, ScheduleView
from ui.theme import DEFAULT_THEME, JOURNAL_LIGHT_THEME, apply_theme, build_stylesheet
from ui.workers import AsyncWorker


@pytest.fixture(scope="session")
def qapp() -> Generator[QApplication, None, None]:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    assert isinstance(app, QApplication)
    apply_theme(app)
    yield app


def _run_worker_and_wait(worker: AsyncWorker, timeout_ms: int = 3000) -> None:
    loop = QEventLoop()
    timed_out = False

    def on_timeout() -> None:
        nonlocal timed_out
        timed_out = True
        loop.quit()

    worker.signals.finished.connect(loop.quit)
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(on_timeout)
    timer.start(timeout_ms)
    QThreadPool.globalInstance().start(worker)
    loop.exec()
    timer.stop()
    assert not timed_out, "AsyncWorker timed out before emitting finished"


def test_main_window_navigation_and_theme(qapp: QApplication) -> None:
    window = MainWindow()
    assert window.current_section_index() == 0
    assert isinstance(window.dashboard_view(), DashboardView)
    assert isinstance(window.schedule_view(), ScheduleView)

    window.select_section(1)
    assert window.current_section_index() == 1

    window.select_section(2)
    assert window.current_section_index() == 2

    window.select_section(3)
    assert window.current_section_index() == 3

    dlg = window.create_login_dialog("unlock")
    assert isinstance(dlg, LoginDialog)
    assert dlg.mode() == "unlock"
    dlg.close()
    window.close()


def test_login_dialog_modes_validation_and_loading(qapp: QApplication) -> None:
    dlg = LoginDialog(mode="unlock")
    unlocked: list[str] = []
    logged_in: list[tuple[str, str]] = []
    dlg.unlock_requested.connect(unlocked.append)
    dlg.login_requested.connect(lambda u, p: logged_in.append((u, p)))

    dlg._on_submit()
    assert unlocked == []
    assert dlg._error_label.isHidden() is False

    dlg._password_input.setText("secret-master")
    dlg._on_submit()
    assert unlocked == ["secret-master"]
    assert dlg._error_label.isHidden() is True

    dlg.set_mode("login")
    assert dlg.mode() == "login"
    dlg._password_input.clear()
    dlg._on_submit()
    assert logged_in == []
    assert dlg._error_label.isHidden() is False

    dlg._username_input.setText("student1")
    dlg._password_input.setText("pass123")
    dlg._on_submit()
    assert logged_in == [("student1", "pass123")]

    dlg.set_loading(True, "Авторизация...")
    assert not dlg._submit_btn.isEnabled()
    assert not dlg._password_input.isEnabled()
    assert dlg._status_label.text() == "Авторизация..."

    dlg.set_loading(False)
    assert dlg._submit_btn.isEnabled()
    assert dlg._password_input.isEnabled()
    dlg.close()


def test_schedule_view_states_and_source_indicator(qapp: QApplication) -> None:
    view = ScheduleView()
    assert view.state() == "empty"
    assert view.source_status() is None

    view.set_loading()
    assert view.state() == "loading"
    assert not view._refresh_btn.isEnabled()

    retries: list[bool] = []
    view.refresh_requested.connect(lambda: retries.append(True))
    view.set_error("Сервер недоступен")
    assert view.state() == "error"
    assert view._error_label.text() == "Сервер недоступен"
    view._retry_btn.click()
    assert retries == [True]

    entries = [
        ScheduleEntry(
            time="09:00 - 10:30",
            subject="Python",
            teacher="Иванов И.И.",
            room="304",
            topic="Асинхронность",
        ),
        ScheduleEntry(
            time="10:45 - 12:15",
            subject="Базы данных",
            teacher="Петров П.П.",
            room="201",
            topic="SQLite",
        ),
    ]
    view.set_schedule(entries, source="online", updated_at="10:00")
    assert view.state() == "data"
    assert view.source_status() == "online"
    assert view.row_count() == 2
    assert view.entries()[0].subject == "Python"
    assert view.entries()[1].room == "201"
    assert view._source_badge.text() == "Онлайн"

    view.set_schedule(entries[:1], source="cache")
    assert view.state() == "data"
    assert view.source_status() == "cache"
    assert view._source_badge.text() == "Кэш"
    assert view.row_count() == 1

    view.set_schedule([], source="online")
    assert view.state() == "empty"
    assert view.source_status() == "online"
    assert view.row_count() == 0
    view.close()


def test_async_worker_success_and_error(qapp: QApplication) -> None:
    async def ok_task(x: int, y: int) -> int:
        return x + y

    events: list[str] = []
    results: list[object] = []
    errors: list[str] = []

    worker_ok = AsyncWorker(ok_task, 2, 3)
    worker_ok.signals.started.connect(lambda: events.append("started"))
    worker_ok.signals.result.connect(results.append)
    worker_ok.signals.error.connect(errors.append)
    worker_ok.signals.finished.connect(lambda: events.append("finished"))

    _run_worker_and_wait(worker_ok)
    assert events == ["started", "finished"]
    assert results == [5]
    assert errors == []

    async def failing_task() -> None:
        raise RuntimeError("network timeout")

    err_events: list[str] = []
    err_results: list[object] = []
    err_messages: list[str] = []

    worker_err = AsyncWorker(failing_task)
    worker_err.signals.started.connect(lambda: err_events.append("started"))
    worker_err.signals.result.connect(err_results.append)
    worker_err.signals.error.connect(err_messages.append)
    worker_err.signals.finished.connect(lambda: err_events.append("finished"))

    _run_worker_and_wait(worker_err)
    assert err_events == ["started", "finished"]
    assert err_results == []
    assert err_messages == ["network timeout"]


def test_async_worker_reuses_persistent_event_loop(qapp: QApplication) -> None:
    import asyncio

    async def get_loop_id() -> int:
        return id(asyncio.get_running_loop())

    ids: list[int] = []
    for _ in range(2):
        worker = AsyncWorker(get_loop_id)
        worker.signals.result.connect(lambda val: ids.append(int(val)))
        _run_worker_and_wait(worker)

    assert len(ids) == 2
    assert ids[0] == ids[1]


def test_linear_dark_theme_tokens_and_stylesheet(qapp: QApplication) -> None:
    assert DEFAULT_THEME is JOURNAL_LIGHT_THEME
    assert JOURNAL_LIGHT_THEME.window_bg == "#91BCB4"
    assert JOURNAL_LIGHT_THEME.accent == "#00838F"

    qss = build_stylesheet(JOURNAL_LIGHT_THEME)
    required_fragments = (
        "#91BCB4",
        "#00838F",
        "#navRail",
        "#topBar",
        "#cmdPalette",
        "#dashCard",
        "#hwCard",
        "#hwModal",
        "#calendarWeekday",
        "#weekToolbar",
        "#timelineSurface",
        "#daySummaryPanel",
        "#subjectMasteryPanel",
        "QScrollBar:vertical",
        "QScrollBar::handle:vertical",
        "QScrollBar:horizontal",
        "QScrollBar::handle:horizontal",
    )
    for fragment in required_fragments:
        assert fragment in qss, f"Missing expected QSS token/selector: {fragment}"

    assert qapp.styleSheet() == qss


def test_main_window_rail_top_bar_avatar_and_refresh(qapp: QApplication) -> None:
    window = MainWindow()

    nav_items = window.findChildren(QPushButton, "navItem")
    # 4 sections + rail auth button
    section_items = [btn for btn in nav_items if btn.property("active") in ("true", "false")]
    assert len(section_items) == 4

    breadcrumb = window.findChild(QLabel, "breadcrumbLabel")
    avatar = window.findChild(QLabel, "avatarBadge")
    assert breadcrumb is not None
    assert avatar is not None

    assert [btn.property("active") for btn in section_items] == ["true", "false", "false", "false"]
    assert breadcrumb.text() == "Journal  /  Главная"

    section_items[1].click()
    assert window.current_section_index() == 1
    assert [btn.property("active") for btn in section_items] == ["false", "true", "false", "false"]
    assert breadcrumb.text() == "Journal  /  Расписание"

    section_items[2].click()
    assert window.current_section_index() == 2
    assert [btn.property("active") for btn in section_items] == ["false", "false", "true", "false"]
    assert breadcrumb.text() == "Journal  /  Оценки"

    section_items[3].click()
    assert window.current_section_index() == 3
    assert [btn.property("active") for btn in section_items] == ["false", "false", "false", "true"]
    assert breadcrumb.text() == "Journal  /  Домашние задания"

    window.select_section(-1)
    window.select_section(99)
    assert window.current_section_index() == 3

    assert avatar.text() == "?"
    window.set_profile_status("Не авторизован", "Войдите")
    assert avatar.text() == "?"
    window.set_profile_status("   ")
    assert avatar.text() == "?"
    window.set_profile_status("Иван Петров", "Группа П-11")
    assert avatar.text() == "ИП"
    assert not window._profile_subtitle.isHidden()
    assert window._profile_subtitle.text() == "Группа П-11"
    window.set_profile_status("Анна-Мария", "")
    assert avatar.text() == "АМ"
    assert window._profile_subtitle.isHidden()
    window.set_profile_status("student", "Онлайн")
    assert avatar.text() == "ST"

    refreshes: list[str] = []
    window.schedule_view().refresh_requested.connect(lambda: refreshes.append("schedule"))
    window.progress_view().refresh_requested.connect(lambda: refreshes.append("progress"))
    window.homework_view().refresh_requested.connect(lambda: refreshes.append("homework"))

    for idx, expected in enumerate(("schedule", "progress", "homework"), start=1):
        window.select_section(idx)
        window._refresh_btn.click()
        assert refreshes == [expected]
        refreshes.clear()

    window.close()


def test_command_palette_filtering_navigation_execution_and_empty_noop(qapp: QApplication) -> None:
    window = MainWindow()
    login_triggers: list[bool] = []
    window.login_requested.connect(lambda: login_triggers.append(True))

    actions = [
        ("Перейти: Расписание", "Alt+1", lambda: window.select_section(0)),
        ("Перейти: Оценки", "Alt+2", lambda: window.select_section(1)),
        ("Перейти: Домашние задания", "Alt+3", lambda: window.select_section(2)),
        ("Войти / Разблокировать аккаунт", "", window.login_requested.emit),
    ]

    dlg = CommandPaletteDialog(actions, window)
    assert dlg._list.count() == 4
    assert dlg._list.currentRow() == 0

    QTest.keyClick(dlg._search, Qt.Key.Key_Down)
    assert dlg._list.currentRow() == 1
    QTest.keyClick(dlg._search, Qt.Key.Key_Up)
    assert dlg._list.currentRow() == 0
    QTest.keyClick(dlg._search, Qt.Key.Key_Up)
    assert dlg._list.currentRow() == 3
    QTest.keyClick(dlg._search, Qt.Key.Key_Down)
    assert dlg._list.currentRow() == 0

    dlg._search.setText("alt+2")
    assert dlg._list.count() == 1
    assert "Оценки" in dlg._list.item(0).text()

    dlg._search.setText("домашние")
    assert dlg._list.count() == 1
    assert dlg._list.currentRow() == 0
    QTest.keyClick(dlg._search, Qt.Key.Key_Return)
    assert dlg.result() == QDialog.DialogCode.Accepted
    assert window.current_section_index() == 2
    dlg.close()

    dlg_login = CommandPaletteDialog(actions, window)
    dlg_login._search.setText("войти")
    assert dlg_login._list.count() == 1
    QTest.keyClick(dlg_login._search, Qt.Key.Key_Enter)
    assert dlg_login.result() == QDialog.DialogCode.Accepted
    assert login_triggers == [True]
    dlg_login.close()

    dlg_empty = CommandPaletteDialog(actions, window)
    dlg_empty._search.setText("нет_такой_команды")
    assert dlg_empty._list.count() == 0
    QTest.keyClick(dlg_empty._search, Qt.Key.Key_Down)
    QTest.keyClick(dlg_empty._search, Qt.Key.Key_Up)
    QTest.keyClick(dlg_empty._search, Qt.Key.Key_Return)
    assert dlg_empty.result() != QDialog.DialogCode.Accepted
    assert window.current_section_index() == 2
    assert login_triggers == [True]

    QTest.keyClick(dlg_empty._search, Qt.Key.Key_Escape)
    assert dlg_empty.result() == QDialog.DialogCode.Rejected
    dlg_empty.close()
    window.close()


def test_f5_shortcut_refreshes_only_active_view(qapp: QApplication) -> None:
    window = MainWindow()
    window.show()
    qapp.processEvents()

    refreshes: list[str] = []
    window.schedule_view().refresh_requested.connect(lambda: refreshes.append("schedule"))
    window.progress_view().refresh_requested.connect(lambda: refreshes.append("progress"))
    window.homework_view().refresh_requested.connect(lambda: refreshes.append("homework"))

    for idx, expected in enumerate(("schedule", "progress", "homework"), start=1):
        window.select_section(idx)
        QTest.keyClick(window, Qt.Key.Key_F5)
        qapp.processEvents()
        assert refreshes == [expected]
        refreshes.clear()

    window.close()


def test_antislop_ui_polish_and_affordances(qapp: QApplication) -> None:
    from ui.homework_view import HomeworkEntry, HomeworkSubmitDialog
    from ui.progress_view import ProgressEntry

    window = MainWindow()
    # Collapsed account button uses a real icon, not a fallback glyph, and redundant refresh buttons are hidden.
    assert not window._rail_auth_btn.icon().isNull()
    assert window._rail_auth_btn.text() == ""
    assert window.dashboard_view()._refresh_btn.isHidden()
    assert window.schedule_view()._refresh_btn.isHidden()
    assert window.progress_view()._refresh_btn.isHidden()
    assert window.homework_view()._refresh_btn.isHidden()

    # Schedule navigation arrows have iconNavBtn styling so glyphs are never clipped.
    sched = window.schedule_view()
    assert sched._prev_day_btn.objectName() == "iconNavBtn"
    assert sched._next_day_btn.objectName() == "iconNavBtn"
    assert sched._period_prev_btn.objectName() == "iconNavBtn"
    assert sched._period_next_btn.objectName() == "iconNavBtn"

    # Progress subject rows reserve enough vertical space to prevent clipping.
    prog = window.progress_view()
    prog.set_entries([ProgressEntry(date="2026-12-07", subject="Системное программирование", grade="5", attendance="Присутствовал")])
    item = prog.subject_list().item(0)
    widget = prog.subject_list().itemWidget(item)
    assert item is not None and widget is not None
    assert item.sizeHint().height() >= widget.sizeHint().height()

    # Homework modal uses "Закрыть" instead of "Отклонить".
    dlg = HomeworkSubmitDialog(
        HomeworkEntry(
            assignment_id="1",
            subject="Системное программирование",
            title="Синхронизация",
            deadline="2026-12-20",
            status="Проверено",
            description="Описание",
        ),
        parent=window,
    )
    assert dlg._cancel_btn.text() == "Закрыть"
    dlg.close()
    window.close()

"""Headless PySide6 smoke tests for UI shell, states, and AsyncWorker."""

from __future__ import annotations

import os
from collections.abc import Generator

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEventLoop, QThreadPool, QTimer
from PySide6.QtWidgets import QApplication

from ui.login_dialog import LoginDialog
from ui.main_window import MainWindow
from ui.schedule_view import ScheduleEntry, ScheduleView
from ui.theme import apply_theme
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
    assert isinstance(window.schedule_view(), ScheduleView)

    window.select_section(1)
    assert window.current_section_index() == 1

    window.select_section(2)
    assert window.current_section_index() == 2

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

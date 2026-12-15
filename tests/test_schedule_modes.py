"""Tests for schedule month/week/day modes, period loading, and demo mode integration."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import httpx
import pytest
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from api.client import JournalApiClient
from services.schedule_service import ScheduleService
from storage.cache import LocalCacheStore
from storage.vault import EncryptedCredentialsVault
from ui.controller import AppController
from ui.main_window import MainWindow
from ui.schedule_view import ScheduleEntry, ScheduleView


def _qapp() -> QApplication:
    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)
    return app


def _entry(subject: str = "Python", room: str = "304") -> ScheduleEntry:
    return ScheduleEntry(time="09:00 - 10:30", subject=subject, room=room)


def test_schedule_view_month_grid_highlights_lesson_days_and_opens_day() -> None:
    _qapp()
    view = ScheduleView()
    view.set_date("2026-12-10")
    modes: list[str] = []
    dates: list[str] = []
    view.mode_changed.connect(modes.append)
    view.date_changed.connect(dates.append)

    view.set_view_mode("month")
    assert modes == ["month"]
    assert view.view_mode() == "month"
    assert view._period_label.text() == "ДЕКАБРЬ 2026"
    assert len(view.visible_dates()) == 31

    # Without data for the whole month the view stays on the loading page.
    assert view._content_stack.currentWidget() is view._loading_page

    entries = {d: [] for d in view.visible_dates()}
    entries["2026-12-01"] = [_entry(), _entry("SQL")]
    entries["2026-12-08"] = [_entry()]
    view.set_period(entries, source="online", updated_at="10:00")
    assert view._content_stack.currentWidget() is view._period_page

    cells = [
        c
        for c in view._period_host.findChildren(QPushButton, "calendarDay")
        if c.property("otherMonth") == "false"
    ]
    assert len(cells) == 31
    with_lessons = [c for c in cells if c.property("lessons") == "true"]
    assert len(with_lessons) == 2
    assert any("2 пары" in c.text() for c in with_lessons)
    assert sum(1 for c in cells if c.property("active") == "true") == 1

    target = next(c for c in cells if c.text().startswith("8 "))
    target.click()
    assert view.view_mode() == "day"
    assert view.selected_date() == "2026-12-08"
    assert dates[-1] == "2026-12-08"
    assert modes == ["month"]  # opening a day does not re-emit mode_changed
    view.close()


def test_schedule_view_week_mode_columns_and_period_navigation() -> None:
    _qapp()
    view = ScheduleView()
    view.set_date("2026-12-10")
    view.set_view_mode("week")
    assert view.visible_dates()[0] == "2026-12-07"
    assert view.visible_dates()[-1] == "2026-12-13"

    entries = {d: [] for d in view.visible_dates()}
    entries["2026-12-07"] = [_entry("Базы данных", "215")]
    view.set_period(entries)

    cards = view._period_host.findChildren(QLabel, "weekLessonCard")
    assert len(cards) == 1
    assert "Базы данных" in cards[0].text()
    assert "Ауд. 215" in cards[0].text()
    assert len(view._period_host.findChildren(QPushButton, "weekDayBtn")) == 7

    # Moving to the next week needs fresh data -> loading page until set_period is called.
    view._period_next_btn.click()
    assert view.selected_date() == "2026-12-17"
    assert view._content_stack.currentWidget() is view._loading_page

    view.set_view_mode("month")
    view._period_next_btn.click()
    assert view.selected_date() == "2027-01-17"
    assert view._period_label.text() == "ЯНВАРЬ 2027"
    view.close()


@pytest.mark.asyncio
async def test_schedule_service_get_range_uses_cache_for_past_days_and_reports_failures(
    tmp_path: Path,
) -> None:
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        day = request.url.params["date_filter"]
        requested.append(day)
        if day == "2999-01-02":
            return httpx.Response(503, json={"message": "down"})
        return httpx.Response(
            200,
            json=[
                {
                    "date": day,
                    "lesson": 1,
                    "started_at": "09:00",
                    "finished_at": "10:30",
                    "subject_name": "Python",
                }
            ],
        )

    cache = LocalCacheStore(tmp_path / "journal.db")
    client = JournalApiClient(transport=httpx.MockTransport(handler))
    client.set_token("tok-range")
    try:
        service = ScheduleService(client, cache=cache)
        await service.get_schedule("2020-01-06")
        requested.clear()

        fresh_service = ScheduleService(client, cache=cache)
        result = await fresh_service.get_range(["2020-01-06", "2999-01-01", "2999-01-02"])
    finally:
        await client.aclose()

    assert "2020-01-06" not in requested  # past day came from SQLite, no network call
    assert sorted(requested) == ["2999-01-01", "2999-01-02"]
    assert sorted(result.days) == ["2020-01-06", "2999-01-01"]
    assert result.failed == ["2999-01-02"]
    assert result.stale is True


def test_controller_demo_mode_fills_month_and_week_views(tmp_path: Path) -> None:
    _qapp()
    window = MainWindow()
    controller = AppController(
        window,
        vault=EncryptedCredentialsVault(tmp_path / "vault.enc"),
        cache=LocalCacheStore(tmp_path / "journal.db"),
    )
    view = window.schedule_view()
    view.set_date(QDate(2026, 12, 10).toString("yyyy-MM-dd"))
    controller.enable_demo_mode()

    view.set_view_mode("month")
    assert view._content_stack.currentWidget() is view._period_page
    cells = view._period_host.findChildren(QPushButton, "calendarDay")
    weekday_cells = [c for c in cells if c.property("lessons") == "true"]
    assert len(weekday_cells) == 23  # Dec 2026 has 23 weekdays

    view.set_view_mode("week")
    assert len(view._period_host.findChildren(QLabel, "weekLessonCard")) == 5 * 3
    window.close()


def test_schedule_view_merges_periods_so_switching_week_and_month_never_reloads() -> None:
    _qapp()
    view = ScheduleView()
    view.set_date("2026-12-10")
    view.set_view_mode("month")

    month_entries = {d: [_entry()] for d in view.visible_dates()}
    view.set_period(month_entries, source="online", updated_at="10:00")
    assert view.has_period(view.visible_dates())
    assert view._content_stack.currentWidget() is view._period_page

    # Switch to week and call set_period with only 7 days -> must NOT wipe the month cache
    view.set_view_mode("week")
    week_entries = {d: [_entry("SQL")] for d in view.visible_dates()}
    view.set_period(week_entries, source="cache")
    assert view._content_stack.currentWidget() is view._period_page

    # Switch back to month -> still covered, stays on period_page (no loading screen!)
    view.set_view_mode("month")
    assert view.has_period(view.visible_dates())
    assert view._content_stack.currentWidget() is view._period_page
    view.close()


def test_controller_keeps_online_badge_when_revisiting_fresh_day(tmp_path: Path) -> None:
    _qapp()
    window = MainWindow()
    cache = LocalCacheStore(tmp_path / "journal.db")
    target_date = window.schedule_view().selected_date()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/schedule/operations/get-by-date"):
            return httpx.Response(
                200,
                json=[
                    {
                        "date": target_date,
                        "lesson": 1,
                        "started_at": "09:00",
                        "finished_at": "10:30",
                        "subject_name": "Python",
                    }
                ],
            )
        return httpx.Response(200, json=[])

    client = JournalApiClient(transport=httpx.MockTransport(handler))
    client.set_token("tok-online")
    controller = AppController(
        window,
        vault=EncryptedCredentialsVault(tmp_path / "vault.enc"),
        cache=cache,
        client=client,
    )
    controller._mark_fresh([target_date])
    cache.put(
        "schedule",
        target_date,
        [
            {
                "date": target_date,
                "lesson": 1,
                "started_at": "09:00",
                "finished_at": "10:30",
                "subject_name": "Python",
            }
        ],
    )

    controller.refresh_schedule(target_date)
    assert window.schedule_view().source_status() == "online"
    window.close()

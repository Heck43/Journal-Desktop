"""Offscreen PySide6 tests for ProgressView and ScheduleView date navigation."""

from __future__ import annotations

import os
from collections.abc import Generator

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication

from ui.progress_view import ProgressEntry, ProgressView
from ui.schedule_view import ScheduleView
from ui.theme import apply_theme


@pytest.fixture(scope="session")
def qapp() -> Generator[QApplication, None, None]:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    assert isinstance(app, QApplication)
    apply_theme(app)
    yield app


def _sample_entries() -> list[ProgressEntry]:
    return [
        ProgressEntry(
            date="2026-09-01",
            subject="Python",
            teacher="Иванов И.И.",
            attendance="Присутствовал",
            grade="5",
            comment="Отличная работа",
        ),
        ProgressEntry(
            date="2026-09-02",
            subject="Базы данных",
            teacher="Петров П.П.",
            attendance="Опоздал",
            grade="4",
            comment="Практика",
        ),
        ProgressEntry(
            date="2026-09-03",
            subject="Python",
            teacher="Иванов И.И.",
            attendance="Пропуск",
            grade="",
            comment="Болел",
        ),
        ProgressEntry(
            date="2026-09-04",
            subject="Алгоритмы",
            teacher="Сидоров С.С.",
            attendance="Присутствовал",
            grade="—",
            comment="",
        ),
    ]


def test_progress_view_states_and_source_badge(qapp: QApplication) -> None:
    view = ProgressView()
    assert view.state() == "empty"
    assert view.source_status() is None
    assert view._summary_bar.objectName() == "summaryBar"

    view.set_loading()
    assert view.state() == "loading"
    assert not view._refresh_btn.isEnabled()

    retries: list[bool] = []
    view.refresh_requested.connect(lambda: retries.append(True))
    view.set_error("Ошибка сети", source="offline", updated_at="09:15")
    assert view.state() == "error"
    assert view.source_status() == "offline"
    assert view._source_badge.text() == "Оффлайн"
    assert view._updated_label.text() == "Обновлено: 09:15"
    assert view._error_label.text() == "Ошибка сети"
    view._retry_btn.click()
    assert retries == [True]

    view.set_empty(source="cache")
    assert view.state() == "empty"
    assert view.source_status() == "cache"
    assert view._source_badge.text() == "Кэш"
    assert view.table().rowCount() == 0
    view.close()


def test_progress_view_summary_stats_and_table(qapp: QApplication) -> None:
    view = ProgressView()
    entries = _sample_entries()
    view.set_entries(entries, source="online", updated_at="12:30")

    assert view.state() == "data"
    assert view.source_status() == "online"
    assert view._source_badge.text() == "Онлайн"
    assert view._updated_label.text() == "Обновлено: 12:30"
    assert view.table().rowCount() == 4
    assert view.table().item(0, 1).text() == "Python"
    assert view.table().item(1, 4).text() == "4"

    # Grades: 5 and 4 -> avg 4.50; attendance: 3 attended out of 4 -> 75%; total: 4
    assert view._avg_grade_label.text() == "4.50"
    assert view._attendance_label.text() == "75%"
    assert view._attendance_bar.value() == 75
    assert view._total_lessons_label.text() == "4"

    view.set_entries([], source="online")
    assert view.state() == "empty"
    assert view._avg_grade_label.text() == "—"
    assert view._attendance_label.text() == "—"
    assert view._attendance_bar.value() == 0
    assert view._total_lessons_label.text() == "0"
    view.close()


def test_progress_view_live_search_and_filter(qapp: QApplication) -> None:
    view = ProgressView()
    view.set_entries(_sample_entries(), source="online")

    view._search_input.setText("python")
    assert view.table().rowCount() == 2

    view._filter_combo.setCurrentText("С оценкой")
    assert view.table().rowCount() == 1
    assert view.table().item(0, 4).text() == "5"

    view._search_input.clear()
    assert view.table().rowCount() == 2

    view._filter_combo.setCurrentText("Пропуски")
    assert view.table().rowCount() == 1
    assert view.table().item(0, 0).text() == "2026-09-03"
    assert view.table().item(0, 3).text() == "Пропуск"

    view._filter_combo.setCurrentText("Все")
    assert view.table().rowCount() == 4
    view.close()


def test_schedule_view_date_navigation(qapp: QApplication) -> None:
    view = ScheduleView()
    assert view._date_edit.displayFormat() == "yyyy-MM-dd"

    emitted: list[str] = []
    view.date_changed.connect(emitted.append)

    view.set_date("2026-09-15")
    assert view.selected_date() == "2026-09-15"
    assert emitted[-1] == "2026-09-15"

    view._prev_day_btn.click()
    assert view.selected_date() == "2026-09-14"
    assert emitted[-1] == "2026-09-14"

    view._next_day_btn.click()
    view._next_day_btn.click()
    assert view.selected_date() == "2026-09-16"
    assert emitted[-1] == "2026-09-16"

    view._today_btn.click()
    assert view.selected_date() == QDate.currentDate().toString("yyyy-MM-dd")

    with pytest.raises(ValueError):
        view.set_date("15-09-2026")
    view.close()

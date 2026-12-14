"""Offscreen PySide6 tests for ProgressView and ScheduleView date navigation."""

from __future__ import annotations

import os
from collections.abc import Generator

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QProgressBar, QPushButton

from ui.progress_view import ProgressEntry, ProgressView
from ui.schedule_view import ScheduleEntry, ScheduleView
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
    view.set_entries(_sample_entries(), source="online", updated_at="12:30")

    assert view.state() == "data"
    assert view._source_badge.text() == "Онлайн"
    assert view._updated_label.text() == "Обновлено: 12:30"
    assert view.selected_subject() is None
    assert view.table().rowCount() == 4
    # Newest first, dates formatted for humans.
    assert view.table().item(0, 0).text() == "04.09.2026"
    assert view.table().item(0, 1).text() == "Алгоритмы"
    assert view.table().item(2, 2).text() == "4"

    # Grades 5 and 4 -> 4.50; 1 absence out of 4 marked lessons -> 75%.
    assert view._avg_grade_label.text() == "4.50"
    assert view._attendance_label.text() == "75%"
    assert view._attendance_bar.value() == 75
    assert view._attendance_hint.text() == "был на 3 из 4 пар"
    assert view._absences_label.text() == "1"

    view.set_entries([], source="online")
    assert view.state() == "empty"
    assert view._avg_grade_label.text() == "—"
    assert view._attendance_label.text() == "—"
    assert view._attendance_bar.value() == 0
    assert view._absences_label.text() == "0"
    assert view.subject_list().count() == 0
    view.close()


def test_progress_view_subject_selection_scopes_journal_and_metrics(qapp: QApplication) -> None:
    view = ProgressView()
    view.set_entries(_sample_entries(), source="online")

    # "All subjects" row + 3 subjects in alphabetical order.
    assert view._visible_subjects == [None, "Python", "Алгоритмы", "Базы данных"]

    view.select_subject("Python")
    assert view._journal_title.text() == "Python"
    assert view._journal_teacher.text() == "Преподаватель: Иванов И.И."
    assert view.table().isColumnHidden(1)
    assert view.table().rowCount() == 2
    assert view._avg_grade_label.text() == "5.00"
    assert view._attendance_label.text() == "50%"

    # Subject selection survives a data refresh.
    view.set_entries(_sample_entries(), source="cache")
    assert view.selected_subject() == "Python"

    view.select_subject(None)
    assert not view.table().isColumnHidden(1)
    assert view.table().rowCount() == 4
    view.close()


def test_progress_view_subject_search_and_mode_pills(qapp: QApplication) -> None:
    view = ProgressView()
    view.set_entries(_sample_entries(), source="online")

    view._search_input.setText("pyth")
    assert view._visible_subjects == ["Python"]
    assert view.selected_subject() == "Python"

    pills = {p.text().rsplit(" ", 1)[0].strip(): p for p in view.findChildren(QPushButton, "filterPill")}
    assert pills["Все"].text().endswith("2")
    assert pills["С оценкой"].text().endswith("1")
    assert pills["Пропуски"].text().endswith("1")

    pills["С оценкой"].click()
    assert view.table().rowCount() == 1
    assert view.table().item(0, 2).text() == "5"

    pills["Пропуски"].click()
    assert view.table().rowCount() == 1
    assert view.table().item(0, 3).text() == "Пропуск"

    view._search_input.clear()
    assert view._visible_subjects[0] is None
    assert view.selected_subject() == "Python"
    pills["Все"].click()
    assert view.table().rowCount() == 2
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


def test_schedule_view_week_toolbar_strip_and_week_crossing(qapp: QApplication) -> None:
    view = ScheduleView()
    toolbar = view.findChild(QFrame, "weekToolbar")
    assert toolbar is not None

    week_buttons = toolbar.findChildren(QPushButton, "weekDayBtn")
    assert len(week_buttons) == 7

    emitted: list[str] = []
    view.date_changed.connect(emitted.append)

    today = QDate.currentDate()
    today_idx = today.dayOfWeek() - 1
    assert [b.property("today") for b in week_buttons] == [
        "true" if i == today_idx else "false" for i in range(7)
    ]
    assert [b.property("active") for b in week_buttons] == [
        "true" if i == today_idx else "false" for i in range(7)
    ]

    other_idx = (today_idx + 1) % 7
    expected_other_iso = week_buttons[other_idx].toolTip()
    week_buttons[other_idx].click()
    assert emitted[-1] == expected_other_iso
    assert view.selected_date() == expected_other_iso
    assert [b.property("active") for b in week_buttons] == [
        "true" if i == other_idx else "false" for i in range(7)
    ]
    assert [b.property("today") for b in week_buttons] == [
        "true" if i == today_idx else "false" for i in range(7)
    ]

    # Jump to a fixed past week (Mon 2025-01-06 .. Sun 2025-01-12) so today is outside it.
    view.set_date("2025-01-06")
    assert [b.property("today") for b in week_buttons] == ["false"] * 7
    assert [b.text() for b in week_buttons] == [
        "Пн 06",
        "Вт 07",
        "Ср 08",
        "Чт 09",
        "Пт 10",
        "Сб 11",
        "Вс 12",
    ]
    assert [b.toolTip() for b in week_buttons] == [
        f"2025-01-{day:02d}" for day in range(6, 13)
    ]
    assert [b.property("active") for b in week_buttons] == [
        "true",
        "false",
        "false",
        "false",
        "false",
        "false",
        "false",
    ]

    week_buttons[6].click()
    assert emitted[-1] == "2025-01-12"
    assert [b.property("active") for b in week_buttons] == [
        "false",
        "false",
        "false",
        "false",
        "false",
        "false",
        "true",
    ]

    # Crossing forward from Sunday into next Monday updates all 7 buttons.
    view._next_day_btn.click()
    assert view.selected_date() == "2025-01-13"
    assert emitted[-1] == "2025-01-13"
    assert [b.toolTip() for b in week_buttons] == [
        f"2025-01-{day:02d}" for day in range(13, 20)
    ]
    assert week_buttons[0].text() == "Пн 13"
    assert week_buttons[0].property("active") == "true"
    assert sum(1 for b in week_buttons if b.property("active") == "true") == 1

    # Crossing backward from Monday into previous Sunday restores the prior week.
    view._prev_day_btn.click()
    assert view.selected_date() == "2025-01-12"
    assert [b.toolTip() for b in week_buttons] == [
        f"2025-01-{day:02d}" for day in range(6, 13)
    ]
    assert week_buttons[6].property("active") == "true"
    view.close()


def test_schedule_view_two_column_timeline_and_day_summary(qapp: QApplication) -> None:
    view = ScheduleView()
    view.set_date("2025-01-06")

    timeline = view.findChild(QFrame, "timelineSurface")
    summary_panel = view.findChild(QFrame, "daySummaryPanel")
    assert timeline is not None
    assert summary_panel is not None

    entries = [
        ScheduleEntry(
            time="09:00 - 10:20",
            subject="Python",
            teacher="Иванов И.И.",
            room="304",
            topic="Асинхронность",
        ),
        ScheduleEntry(
            time="10:30 - 11:50",
            subject="Базы данных",
            teacher="Петров П.П.",
            room=" 304 ",
            topic="",
        ),
        ScheduleEntry(
            time="12:10 - 13:30",
            subject="Алгоритмы",
            teacher="",
            room="205",
            topic="Графы",
        ),
        ScheduleEntry(
            time="13:50 - 15:10",
            subject="Практикум",
            teacher="",
            room="",
            topic="",
        ),
    ]
    view.set_schedule(entries, source="online", updated_at="08:55")

    assert view.state() == "data"
    assert view._timeline_layout.count() == 4
    rows = [view._timeline_layout.itemAt(i).widget() for i in range(4)]

    # Row 1: topic + room present
    assert rows[0].property("last") == "false"
    assert rows[0].findChild(QLabel, "pairIndex").text() == "01"
    assert rows[0].findChild(QLabel, "lessonTime").text() == "09:00 - 10:20"
    assert rows[0].findChild(QLabel, "lessonSubject").text() == "Python"
    assert rows[0].findChild(QLabel, "lessonMeta").text() == "Асинхронность"
    assert rows[0].findChild(QLabel, "pillBadge").text() == "Ауд. 304"

    # Row 2: no topic, room present
    assert rows[1].findChild(QLabel, "pairIndex").text() == "02"
    assert rows[1].findChild(QLabel, "lessonMeta") is None
    assert rows[1].findChild(QLabel, "pillBadge") is not None

    # Row 3: topic + second room present
    assert rows[2].findChild(QLabel, "pairIndex").text() == "03"
    assert rows[2].findChild(QLabel, "lessonMeta").text() == "Графы"
    assert rows[2].findChild(QLabel, "pillBadge").text() == "Ауд. 205"

    # Row 4: last row, no topic, no room
    assert rows[3].property("last") == "true"
    assert rows[3].findChild(QLabel, "pairIndex").text() == "04"
    assert rows[3].findChild(QLabel, "lessonMeta") is None
    assert rows[3].findChild(QLabel, "pillBadge") is None

    # Day summary panel metrics: count, span ("Окно"), unique rooms ("Аудитории")
    assert summary_panel.findChild(QLabel, "sectionTitle").text() == "Пн, 06.01.2025"
    assert summary_panel.findChild(QLabel, "statValue").text() == "4"
    assert summary_panel.findChild(QLabel, "lessonTime").text() == "09:00 – 15:10"
    assert summary_panel.findChild(QLabel, "mutedText").text() == "304, 205"

    # Edge cases: single time token and no rooms
    view.set_schedule([ScheduleEntry(time="09:00", subject="Консультация")], source="cache")
    assert summary_panel.findChild(QLabel, "statValue").text() == "1"
    assert summary_panel.findChild(QLabel, "lessonTime").text() == "09:00"
    assert summary_panel.findChild(QLabel, "mutedText").text() == "—"

    # Edge case: unparseable time
    view.set_schedule([ScheduleEntry(time="По графику", subject="Практика")], source="cache")
    assert summary_panel.findChild(QLabel, "lessonTime").text() == "—"

    # Empty state clears timeline and resets summary
    view.set_empty()
    assert view._timeline_layout.count() == 0
    assert summary_panel.findChild(QLabel, "statValue").text() == "0"
    assert summary_panel.findChild(QLabel, "lessonTime").text() == "—"
    assert summary_panel.findChild(QLabel, "mutedText").text() == "—"
    view.close()


def test_progress_view_subject_rows_show_all_subjects_and_scale(qapp: QApplication) -> None:
    view = ProgressView()
    entries = [
        ProgressEntry(date="2026-09-01", subject="Python", grade="5"),
        ProgressEntry(date="2026-09-02", subject="Python", grade="4"),
        ProgressEntry(date="2026-09-03", subject="Python", grade="5"),
        ProgressEntry(date="2026-09-04", subject="Алгоритмы", grade="5, 3"),
        ProgressEntry(date="2026-09-05", subject="Базы данных", grade="4,5"),
        ProgressEntry(date="2026-09-06", subject="Физкультура", attendance="Пропуск"),
    ] + [ProgressEntry(date="2026-09-07", subject=f"Предмет {i}", grade="4") for i in range(6)]
    view.set_entries(entries, source="online")

    # Every subject is listed (no top-6 cap), including ones without grades.
    assert view.subject_list().count() == 1 + 10
    rows = [view.subject_list().itemWidget(view.subject_list().item(i)) for i in range(4)]
    assert [r.findChild(QLabel, "masterySubject").text() for r in rows] == [
        "Все предметы",
        "Python",
        "Алгоритмы",
        "Базы данных",
    ]
    assert [r.findChild(QLabel, "masteryValue").text() for r in rows[1:]] == ["4.7", "4.0", "4.5"]
    bars = [r.findChild(QProgressBar, "masteryBar") for r in rows]
    assert all(bar.maximum() == 50 for bar in bars)

    physed_row = view._visible_subjects.index("Физкультура")
    physed = view.subject_list().itemWidget(view.subject_list().item(physed_row))
    assert physed.findChild(QLabel, "masteryValue").text() == "—"
    assert physed.findChild(QLabel, "mutedText").text() == "0 оценок · 1 пропуск"

    view.set_entries(
        [
            ProgressEntry(date="2026-09-12", subject="Python", grade="10"),
            ProgressEntry(date="2026-09-13", subject="Python", grade="12"),
        ],
        source="online",
    )
    python_row = view.subject_list().itemWidget(view.subject_list().item(1))
    assert python_row.findChild(QLabel, "masteryValue").text() == "11.0"
    assert python_row.findChild(QProgressBar, "masteryBar").maximum() == 120
    assert view._avg_grade_hint.text() == "2 оценки, шкала 12"
    view.close()

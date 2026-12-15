"""Schedule timeline view with week strip, daily summary, and explicit state panels."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QDateEdit,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.motion import StackFadeTransition, install_smooth_scroll
from ui.theme import apply_pointing_cursors

ViewState = Literal["loading", "empty", "error", "data"]
SourceStatus = Literal["online", "cache", "offline"]

_SOURCE_LABELS: dict[SourceStatus, str] = {
    "online": "Онлайн",
    "cache": "Кэш",
    "offline": "Оффлайн",
}
_WEEKDAYS = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")
_MONTHS = (
    "Январь",
    "Февраль",
    "Март",
    "Апрель",
    "Май",
    "Июнь",
    "Июль",
    "Август",
    "Сентябрь",
    "Октябрь",
    "Ноябрь",
    "Декабрь",
)
ScheduleMode = Literal["month", "week", "day"]
_MODES: tuple[tuple[ScheduleMode, str], ...] = (
    ("month", "Месяц"),
    ("week", "Неделя"),
    ("day", "День"),
)
_ISO = "yyyy-MM-dd"
_TIME_RE = re.compile(r"\b\d{1,2}:\d{2}\b")


@dataclass(frozen=True, slots=True)
class ScheduleEntry:
    """Single lesson row rendered by ScheduleView."""

    time: str
    subject: str
    teacher: str = ""
    room: str = ""
    topic: str = ""


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


def _format_time_span(entries: Sequence[ScheduleEntry]) -> str:
    times: list[str] = []
    for entry in entries:
        times.extend(_TIME_RE.findall(entry.time))
    if len(times) >= 2:
        return f"{times[0]} – {times[-1]}"
    if len(times) == 1:
        return times[0]
    return "-"


def _lesson_count_label(count: int) -> str:
    if count % 10 == 1 and count % 100 != 11:
        return f"{count} пара"
    if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        return f"{count} пары"
    return f"{count} пар"


class ScheduleView(QWidget):
    """Linear-inspired lesson timeline with month/week/day modes and state panels."""

    refresh_requested = Signal()
    date_changed = Signal(str)
    mode_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state: ViewState = "empty"
        self._source_status: SourceStatus | None = None
        self._entries: list[ScheduleEntry] = []
        self._week_dates: list[QDate] = []
        self._mode: ScheduleMode = "day"
        self._period_entries: dict[str, list[ScheduleEntry]] = {}

        self._source_badge = QLabel()
        self._source_badge.setObjectName("sourceBadge")
        self._source_badge.hide()

        self._updated_label = QLabel()
        self._updated_label.setObjectName("headerMetaText")
        self._updated_label.hide()

        self._prev_day_btn = QPushButton("‹")
        self._prev_day_btn.setObjectName("iconNavBtn")
        self._prev_day_btn.setAccessibleName("Предыдущий день")
        self._prev_day_btn.setToolTip("Предыдущий день")
        self._prev_day_btn.setFixedSize(32, 32)
        self._prev_day_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._prev_day_btn.clicked.connect(lambda: self._shift_days(-1))

        self._week_buttons: list[QPushButton] = []
        for idx in range(7):
            btn = QPushButton()
            btn.setObjectName("weekDayBtn")
            btn.setProperty("active", "false")
            btn.setProperty("today", "false")
            btn.clicked.connect(lambda _checked=False, i=idx: self._select_week_day(i))
            self._week_buttons.append(btn)

        self._next_day_btn = QPushButton("›")
        self._next_day_btn.setObjectName("iconNavBtn")
        self._next_day_btn.setAccessibleName("Следующий день")
        self._next_day_btn.setToolTip("Следующий день")
        self._next_day_btn.setFixedSize(32, 32)
        self._next_day_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._next_day_btn.clicked.connect(lambda: self._shift_days(1))

        self._today_btn = QPushButton("Сегодня")
        self._today_btn.clicked.connect(lambda: self._date_edit.setDate(QDate.currentDate()))

        self._date_edit = QDateEdit(QDate.currentDate())
        self._date_edit.setDisplayFormat("yyyy-MM-dd")
        self._date_edit.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self._date_edit.setCalendarPopup(False)
        self._date_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._date_edit.setFixedWidth(112)
        self._date_edit.dateChanged.connect(self._on_date_changed)

        self._refresh_btn = QPushButton("Обновить")
        self._refresh_btn.clicked.connect(self.refresh_requested.emit)

        self._mode_buttons: dict[str, QPushButton] = {}
        for key, label in _MODES:
            mode_btn = QPushButton(label)
            mode_btn.setObjectName("scheduleModeBtn")
            mode_btn.setProperty("active", "true" if key == self._mode else "false")
            mode_btn.clicked.connect(lambda _checked=False, k=key: self.set_view_mode(k))
            self._mode_buttons[key] = mode_btn

        controls_row = QHBoxLayout()
        controls_row.setContentsMargins(0, 0, 0, 0)
        controls_row.setSpacing(8)
        for mode_btn in self._mode_buttons.values():
            controls_row.addWidget(mode_btn)
        controls_row.addSpacing(6)
        controls_row.addWidget(self._source_badge)
        controls_row.addWidget(self._updated_label)
        controls_row.addStretch(1)
        controls_row.addWidget(self._today_btn)
        controls_row.addWidget(self._date_edit)
        controls_row.addWidget(self._refresh_btn)

        self._period_prev_btn = QPushButton("‹")
        self._period_prev_btn.setObjectName("iconNavBtn")
        self._period_prev_btn.setAccessibleName("Предыдущий период")
        self._period_prev_btn.setFixedSize(32, 32)
        self._period_prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._period_prev_btn.clicked.connect(lambda: self._shift_period(-1))
        self._period_next_btn = QPushButton("›")
        self._period_next_btn.setObjectName("iconNavBtn")
        self._period_next_btn.setAccessibleName("Следующий период")
        self._period_next_btn.setFixedSize(32, 32)
        self._period_next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._period_next_btn.clicked.connect(lambda: self._shift_period(1))
        self._period_label = QLabel()
        self._period_label.setObjectName("periodLabel")
        self._period_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._period_label.setMinimumWidth(240)

        self._period_bar = QWidget()
        period_layout = QHBoxLayout(self._period_bar)
        period_layout.setContentsMargins(0, 0, 0, 0)
        period_layout.setSpacing(8)
        period_layout.addStretch(1)
        period_layout.addWidget(self._period_prev_btn)
        period_layout.addWidget(self._period_label)
        period_layout.addWidget(self._period_next_btn)
        period_layout.addStretch(1)
        self._period_bar.hide()

        self._week_toolbar = QFrame()
        self._week_toolbar.setObjectName("weekToolbar")
        toolbar_layout = QHBoxLayout(self._week_toolbar)
        toolbar_layout.setContentsMargins(8, 6, 8, 6)
        toolbar_layout.setSpacing(6)
        toolbar_layout.addWidget(self._prev_day_btn)
        for btn in self._week_buttons:
            toolbar_layout.addWidget(btn, 1)
        toolbar_layout.addWidget(self._next_day_btn)

        self._content_stack = QStackedWidget()
        self._stack = self._content_stack
        self._stack_transition = StackFadeTransition(self._content_stack, duration_ms=140)

        self._loading_label = QLabel("Загрузка расписания...")
        self._loading_label.setObjectName("mutedText")
        self._loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._loading_bar = QProgressBar()
        self._loading_bar.setRange(0, 0)
        self._loading_bar.setFixedWidth(220)
        self._loading_bar.setTextVisible(False)
        self._loading_page = self._wrap_loading_panel(self._loading_label, self._loading_bar)

        self._empty_label = QLabel("На выбранный день занятий нет.")
        self._empty_label.setObjectName("mutedText")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setWordWrap(True)
        self._empty_page = self._wrap_state_panel(self._empty_label)

        self._error_label = QLabel()
        self._error_label.setObjectName("errorLabel")
        self._error_label.setWordWrap(True)
        self._retry_btn = QPushButton("Повторить")
        self._retry_btn.clicked.connect(self.refresh_requested.emit)
        self._error_page = self._build_error_panel()

        self._timeline_surface = QFrame()
        self._timeline_surface.setObjectName("timelineSurface")
        self._timeline_layout = QVBoxLayout(self._timeline_surface)
        self._timeline_layout.setContentsMargins(0, 0, 0, 0)
        self._timeline_layout.setSpacing(0)

        scroll_host = QWidget()
        scroll_host_layout = QVBoxLayout(scroll_host)
        scroll_host_layout.setContentsMargins(0, 0, 4, 0)
        scroll_host_layout.setSpacing(0)
        scroll_host_layout.addWidget(self._timeline_surface)
        scroll_host_layout.addStretch(1)

        self._scroll_area = QScrollArea()
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_area.setWidget(scroll_host)
        install_smooth_scroll(self._scroll_area)

        self._summary_date_value = QLabel()
        self._summary_date_value.setObjectName("sectionTitle")
        self._summary_count_value = QLabel("0")
        self._summary_count_value.setObjectName("statValue")
        self._summary_span_value = QLabel("-")
        self._summary_span_value.setObjectName("lessonTime")
        self._summary_rooms_value = QLabel("-")
        self._summary_rooms_value.setObjectName("mutedText")
        self._summary_rooms_value.setWordWrap(True)

        self._day_summary_panel = self._build_day_summary_panel()

        self._data_page = QWidget()
        data_layout = QHBoxLayout(self._data_page)
        data_layout.setContentsMargins(0, 0, 0, 0)
        data_layout.setSpacing(14)
        data_layout.addWidget(self._scroll_area, 1)
        data_layout.addWidget(self._day_summary_panel)

        self._period_host = QWidget()
        self._period_layout = QVBoxLayout(self._period_host)
        self._period_layout.setContentsMargins(0, 0, 4, 0)
        self._period_layout.setSpacing(0)
        self._period_page = QScrollArea()
        self._period_page.setWidgetResizable(True)
        self._period_page.setFrameShape(QFrame.Shape.NoFrame)
        self._period_page.setWidget(self._period_host)
        install_smooth_scroll(self._period_page)

        self._content_stack.addWidget(self._loading_page)
        self._content_stack.addWidget(self._empty_page)
        self._content_stack.addWidget(self._error_page)
        self._content_stack.addWidget(self._data_page)
        self._content_stack.addWidget(self._period_page)

        page_title = QLabel("РАСПИСАНИЕ")
        page_title.setObjectName("pageTitle")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)
        layout.addWidget(page_title)
        layout.addLayout(controls_row)
        layout.addWidget(self._week_toolbar)
        layout.addWidget(self._period_bar)
        layout.addWidget(self._content_stack, 1)

        self._sync_week_strip(self._date_edit.date())
        self.set_empty()
        apply_pointing_cursors(self)

    def selected_date(self) -> str:
        return self._date_edit.date().toString("yyyy-MM-dd")

    def set_date(self, iso_date: str) -> None:
        parsed = QDate.fromString(iso_date, "yyyy-MM-dd")
        if not parsed.isValid():
            raise ValueError(f"Invalid ISO date: {iso_date!r}")
        self._date_edit.setDate(parsed)

    def _shift_days(self, delta: int) -> None:
        self._date_edit.setDate(self._date_edit.date().addDays(delta))

    def _select_week_day(self, index: int) -> None:
        if 0 <= index < len(self._week_dates):
            self._date_edit.setDate(self._week_dates[index])

    def _on_date_changed(self, value: QDate) -> None:
        self._sync_week_strip(value)
        self._update_day_summary(self._entries)
        self._update_period_label()
        if self._mode != "day":
            self._render_period()
        self.date_changed.emit(value.toString("yyyy-MM-dd"))

    def view_mode(self) -> ScheduleMode:
        return self._mode

    def visible_dates(self) -> list[str]:
        """ISO dates covered by the current mode (whole month, Mon-Sun week, or one day)."""
        current = self._date_edit.date()
        if self._mode == "month":
            first = QDate(current.year(), current.month(), 1)
            return [first.addDays(i).toString(_ISO) for i in range(first.daysInMonth())]
        if self._mode == "week":
            monday = current.addDays(-(current.dayOfWeek() - 1))
            return [monday.addDays(i).toString(_ISO) for i in range(7)]
        return [current.toString(_ISO)]

    def set_view_mode(self, mode: str, *, emit: bool = True) -> None:
        if mode not in {key for key, _ in _MODES}:
            raise ValueError(f"Unknown schedule mode: {mode!r}")
        changed = mode != self._mode
        self._mode = mode  # type: ignore[assignment]
        for key, btn in self._mode_buttons.items():
            btn.setProperty("active", "true" if key == mode else "false")
            _repolish(btn)
        is_day = mode == "day"
        self._week_toolbar.setVisible(is_day)
        self._period_bar.setVisible(not is_day)
        self._update_period_label()
        if is_day:
            self._show_day_state()
        else:
            self._render_period()
        if emit and changed:
            self.mode_changed.emit(mode)

    def has_period(self, dates: Sequence[str]) -> bool:
        """Return True when every date in dates is already cached in _period_entries."""
        return all(d in self._period_entries for d in dates)

    def set_period(
        self,
        entries_by_date: dict[str, Sequence[ScheduleEntry]],
        *,
        source: SourceStatus = "online",
        updated_at: str | None = None,
    ) -> None:
        """Merge lessons for the visible month/week into _period_entries."""
        for key, value in entries_by_date.items():
            self._period_entries[key] = list(value)
        self._refresh_btn.setEnabled(True)
        self.set_source_status(source, updated_at)
        if self._mode != "day":
            self._render_period()

    def _show_day_state(self) -> None:
        pages = {
            "loading": self._loading_page,
            "empty": self._empty_page,
            "error": self._error_page,
            "data": self._data_page,
        }
        self._stack_transition.transition_to_widget(pages[self._state])

    def _shift_period(self, delta: int) -> None:
        current = self._date_edit.date()
        if self._mode == "month":
            self._date_edit.setDate(current.addMonths(delta))
        else:
            self._date_edit.setDate(current.addDays(7 * delta))

    def _update_period_label(self) -> None:
        current = self._date_edit.date()
        if self._mode == "month":
            self._period_label.setText(f"{_MONTHS[current.month() - 1].upper()} {current.year()}")
        elif self._mode == "week":
            monday = current.addDays(-(current.dayOfWeek() - 1))
            sunday = monday.addDays(6)
            self._period_label.setText(
                f"{monday.toString('dd.MM')} – {sunday.toString('dd.MM.yyyy')}"
            )

    def _open_day(self, iso_date: str) -> None:
        self.set_view_mode("day", emit=False)
        target = QDate.fromString(iso_date, _ISO)
        if target == self._date_edit.date():
            self.date_changed.emit(iso_date)
        else:
            self._date_edit.setDate(target)

    def _render_period(self) -> None:
        if self._mode == "day":
            return
        dates = self.visible_dates()
        if not all(d in self._period_entries for d in dates):
            self._content_stack.setCurrentWidget(self._loading_page)
            return
        while self._period_layout.count() > 0:
            item = self._period_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        built = self._build_month(dates) if self._mode == "month" else self._build_week(dates)
        self._period_layout.addWidget(built)
        self._stack_transition.transition_to_widget(self._period_page)

    def _build_month(self, dates: list[str]) -> QWidget:
        host = QFrame()
        host.setObjectName("scheduleContainer")
        grid = QGridLayout(host)
        grid.setContentsMargins(14, 14, 14, 14)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        for col, name in enumerate(_WEEKDAYS):
            header = QLabel(name.lower())
            header.setObjectName("calendarWeekday")
            header.setAlignment(Qt.AlignmentFlag.AlignCenter)
            grid.addWidget(header, 0, col)

        first = QDate.fromString(dates[0], _ISO)
        leading_empty = first.dayOfWeek() - 1
        for col in range(leading_empty):
            pad = QPushButton("")
            pad.setObjectName("calendarDay")
            pad.setProperty("otherMonth", "true")
            pad.setEnabled(False)
            grid.addWidget(pad, 1, col)

        selected = self._date_edit.date()
        today = QDate.currentDate()
        last_row = 1
        last_col = 0
        for offset, iso_date in enumerate(dates):
            day = first.addDays(offset)
            position = leading_empty + offset
            row, col = 1 + position // 7, position % 7
            last_row = row
            last_col = col
            entries = self._period_entries.get(iso_date, [])
            text = f"{day.day()}"
            if entries:
                text += f"  {_lesson_count_label(len(entries))}"
            btn = QPushButton(text)
            btn.setObjectName("calendarDay")
            btn.setProperty("lessons", "true" if entries else "false")
            btn.setProperty("otherMonth", "false")
            btn.setProperty("active", "true" if day == selected else "false")
            btn.setProperty("today", "true" if day == today else "false")
            btn.setToolTip(
                "\n".join(f"{e.time}  {e.subject}" for e in entries) or "Занятий нет"
            )
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, d=iso_date: self._open_day(d))
            grid.addWidget(btn, row, col)

        for col in range(last_col + 1, 7):
            pad = QPushButton("")
            pad.setObjectName("calendarDay")
            pad.setProperty("otherMonth", "true")
            pad.setEnabled(False)
            grid.addWidget(pad, last_row, col)

        for col in range(7):
            grid.setColumnStretch(col, 1)
        grid.setRowStretch(last_row + 1, 1)
        return host

    def _build_week(self, dates: list[str]) -> QWidget:
        host = QWidget()
        row = QHBoxLayout(host)
        row.setContentsMargins(0, 4, 0, 4)
        row.setSpacing(8)
        selected = self._date_edit.date()
        today = QDate.currentDate()
        for idx, iso_date in enumerate(dates):
            day = QDate.fromString(iso_date, _ISO)
            column = QFrame()
            column.setObjectName("weekColumn")
            col_layout = QVBoxLayout(column)
            col_layout.setContentsMargins(8, 8, 8, 8)
            col_layout.setSpacing(6)

            title = QPushButton(f"{_WEEKDAYS[idx]} {day.day():02d}")
            title.setObjectName("weekDayBtn")
            title.setProperty("active", "true" if day == selected else "false")
            title.setProperty("today", "true" if day == today else "false")
            title.setCursor(Qt.CursorShape.PointingHandCursor)
            title.clicked.connect(lambda _checked=False, d=iso_date: self._open_day(d))
            col_layout.addWidget(title)

            entries = self._period_entries.get(iso_date, [])
            if not entries:
                empty = QLabel("-")
                empty.setObjectName("mutedText")
                empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
                col_layout.addWidget(empty)
            for entry in entries:
                text = f"{entry.time}\n{entry.subject}"
                if entry.room.strip():
                    text += f"\nАуд. {entry.room.strip()}"
                card = QLabel(text)
                card.setObjectName("weekLessonCard")
                card.setWordWrap(True)
                col_layout.addWidget(card)
            col_layout.addStretch(1)
            row.addWidget(column, 1)
        return host

    def _sync_week_strip(self, selected: QDate) -> None:
        monday = selected.addDays(-(selected.dayOfWeek() - 1))
        today = QDate.currentDate()
        self._week_dates = [monday.addDays(offset) for offset in range(7)]

        for idx, day in enumerate(self._week_dates):
            btn = self._week_buttons[idx]
            btn.setText(f"{_WEEKDAYS[idx]} {day.day():02d}")
            btn.setToolTip(day.toString("yyyy-MM-dd"))
            btn.setProperty("active", "true" if day == selected else "false")
            btn.setProperty("today", "true" if day == today else "false")
            _repolish(btn)

    def state(self) -> ViewState:
        return self._state

    def source_status(self) -> SourceStatus | None:
        return self._source_status

    def entries(self) -> list[ScheduleEntry]:
        return list(self._entries)

    def row_count(self) -> int:
        return len(self._entries)

    def set_loading(self, message: str = "Загрузка расписания...") -> None:
        self._state = "loading"
        self._loading_label.setText(message)
        self._refresh_btn.setEnabled(False)
        self._content_stack.setCurrentWidget(self._loading_page)

    def set_empty(
        self,
        message: str = "На выбранный день занятий нет.",
        *,
        source: SourceStatus | None = None,
        updated_at: str | None = None,
    ) -> None:
        self._state = "empty"
        self._entries = []
        self._clear_timeline()
        self._update_day_summary([])
        self._empty_label.setText(message)
        self._refresh_btn.setEnabled(True)
        self.set_source_status(source, updated_at)
        if self._mode == "day":
            self._stack_transition.transition_to_widget(self._empty_page)

    def set_error(
        self,
        message: str,
        *,
        source: SourceStatus | None = "offline",
        updated_at: str | None = None,
    ) -> None:
        self._state = "error"
        self._error_label.setText(message)
        self._refresh_btn.setEnabled(True)
        self.set_source_status(source, updated_at)
        self._content_stack.setCurrentWidget(self._error_page)

    def set_schedule(
        self,
        entries: Sequence[ScheduleEntry],
        *,
        source: SourceStatus = "online",
        updated_at: str | None = None,
    ) -> None:
        self._refresh_btn.setEnabled(True)
        self.set_source_status(source, updated_at)

        if not entries:
            self.set_empty(source=source, updated_at=updated_at)
            return

        self._state = "data"
        self._entries = list(entries)
        self._clear_timeline()

        last_idx = len(self._entries)
        for idx, entry in enumerate(self._entries, start=1):
            row = self._build_lesson_row(idx, entry, is_last=(idx == last_idx))
            self._timeline_layout.addWidget(row)

        self._update_day_summary(self._entries)
        if self._mode == "day":
            self._stack_transition.transition_to_widget(self._data_page)

    def set_source_status(
        self,
        source: SourceStatus | None,
        updated_at: str | None = None,
    ) -> None:
        self._source_status = source
        if source is None:
            self._source_badge.hide()
            self._updated_label.hide()
            return

        badge_state = "demo" if updated_at == "[DEMO]" else source
        self._source_badge.setText(_SOURCE_LABELS[source])
        self._source_badge.setProperty("sourceState", badge_state)
        _repolish(self._source_badge)
        self._source_badge.show()

        if updated_at:
            self._updated_label.setText(f"Обновлено: {updated_at}")
            self._updated_label.show()
        else:
            self._updated_label.hide()

    def _clear_timeline(self) -> None:
        while self._timeline_layout.count() > 0:
            item = self._timeline_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _update_day_summary(self, entries: Sequence[ScheduleEntry]) -> None:
        current = self._date_edit.date()
        weekday = _WEEKDAYS[current.dayOfWeek() - 1]
        self._summary_date_value.setText(f"{weekday}, {current.toString('dd.MM.yyyy')}")
        self._summary_count_value.setText(str(len(entries)))
        self._summary_span_value.setText(_format_time_span(entries))

        rooms: list[str] = []
        seen: set[str] = set()
        for entry in entries:
            room = entry.room.strip()
            if room and room not in seen:
                seen.add(room)
                rooms.append(room)
        self._summary_rooms_value.setText(", ".join(rooms) if rooms else "-")

    def _build_lesson_row(self, index: int, entry: ScheduleEntry, *, is_last: bool) -> QFrame:
        row = QFrame()
        row.setObjectName("lessonRow")
        row.setProperty("last", "true" if is_last else "false")

        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(14, 12, 14, 12)
        row_layout.setSpacing(14)

        pair_label = QLabel(f"{index:02d}")
        pair_label.setObjectName("pairIndex")
        pair_label.setFixedWidth(34)
        pair_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        time_label = QLabel(entry.time)
        time_label.setObjectName("lessonTime")
        time_label.setFixedWidth(104)
        time_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 0, 0, 0)
        info_col.setSpacing(3)

        subject_label = QLabel(entry.subject)
        subject_label.setObjectName("lessonSubject")
        subject_label.setWordWrap(True)
        info_col.addWidget(subject_label)

        if entry.topic:
            topic_label = QLabel(entry.topic)
            topic_label.setObjectName("lessonMeta")
            topic_label.setWordWrap(True)
            info_col.addWidget(topic_label)

        if entry.teacher:
            teacher_label = QLabel(entry.teacher)
            teacher_label.setObjectName("mutedText")
            info_col.addWidget(teacher_label)

        row_layout.addWidget(pair_label, 0, Qt.AlignmentFlag.AlignTop)
        row_layout.addWidget(time_label, 0, Qt.AlignmentFlag.AlignTop)
        row_layout.addLayout(info_col, 1)

        room = entry.room.strip()
        if room:
            room_badge = QLabel(f"Ауд. {room}")
            room_badge.setObjectName("pillBadge")
            room_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            row_layout.addWidget(room_badge, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        return row

    def _build_day_summary_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("daySummaryPanel")
        panel.setFixedWidth(220)

        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        layout.addWidget(self._summary_date_value)

        count_caption = QLabel("Пар на день")
        count_caption.setObjectName("statLabel")
        layout.addWidget(count_caption)
        layout.addWidget(self._summary_count_value)

        span_caption = QLabel("Время занятий")
        span_caption.setObjectName("statLabel")
        layout.addWidget(span_caption)
        layout.addWidget(self._summary_span_value)

        rooms_caption = QLabel("Аудитории")
        rooms_caption.setObjectName("statLabel")
        layout.addWidget(rooms_caption)
        layout.addWidget(self._summary_rooms_value)

        layout.addStretch(1)
        return panel

    def _wrap_loading_panel(self, label: QLabel, bar: QProgressBar) -> QFrame:
        panel = QFrame()
        panel.setObjectName("statePanel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(24, 24, 24, 24)
        panel_layout.setSpacing(12)
        panel_layout.addStretch(1)
        panel_layout.addWidget(label, 0, Qt.AlignmentFlag.AlignCenter)
        panel_layout.addWidget(bar, 0, Qt.AlignmentFlag.AlignCenter)
        panel_layout.addStretch(1)
        return panel

    def _wrap_state_panel(self, widget: QWidget) -> QFrame:
        panel = QFrame()
        panel.setObjectName("statePanel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(24, 24, 24, 24)
        panel_layout.addStretch(1)
        panel_layout.addWidget(widget)
        panel_layout.addStretch(1)
        return panel

    def _build_error_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("statePanel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(24, 24, 24, 24)
        panel_layout.setSpacing(12)
        panel_layout.addStretch(1)
        panel_layout.addWidget(self._error_label)
        panel_layout.addWidget(self._retry_btn, 0, Qt.AlignmentFlag.AlignCenter)
        panel_layout.addStretch(1)
        return panel

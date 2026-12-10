"""Schedule timeline view with explicit loading, empty, error, and data states."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QDateEdit,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

ViewState = Literal["loading", "empty", "error", "data"]
SourceStatus = Literal["online", "cache", "offline"]

_SOURCE_LABELS: dict[SourceStatus, str] = {
    "online": "Онлайн",
    "cache": "Кэш",
    "offline": "Оффлайн",
}


@dataclass(frozen=True, slots=True)
class ScheduleEntry:
    """Single lesson row rendered by ScheduleView."""

    time: str
    subject: str
    teacher: str = ""
    room: str = ""
    topic: str = ""


class ScheduleView(QWidget):
    """Utilitarian lesson timeline with date navigation and explicit state panels."""

    refresh_requested = Signal()
    date_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state: ViewState = "empty"
        self._source_status: SourceStatus | None = None
        self._entries: list[ScheduleEntry] = []

        self._title_label = QLabel("Расписание")
        self._title_label.setObjectName("pageTitle")

        self._source_badge = QLabel()
        self._source_badge.setObjectName("sourceBadge")
        self._source_badge.hide()

        self._updated_label = QLabel()
        self._updated_label.setObjectName("mutedText")
        self._updated_label.hide()

        self._prev_day_btn = QPushButton("‹")
        self._prev_day_btn.setToolTip("Предыдущий день")
        self._prev_day_btn.setFixedWidth(34)
        self._prev_day_btn.clicked.connect(lambda: self._shift_days(-1))

        self._date_edit = QDateEdit(QDate.currentDate())
        self._date_edit.setDisplayFormat("yyyy-MM-dd")
        self._date_edit.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self._date_edit.setCalendarPopup(False)
        self._date_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._date_edit.setFixedWidth(120)
        self._date_edit.dateChanged.connect(self._on_date_changed)

        self._today_btn = QPushButton("Сегодня")
        self._today_btn.clicked.connect(lambda: self._date_edit.setDate(QDate.currentDate()))

        self._next_day_btn = QPushButton("›")
        self._next_day_btn.setToolTip("Следующий день")
        self._next_day_btn.setFixedWidth(34)
        self._next_day_btn.clicked.connect(lambda: self._shift_days(1))

        self._refresh_btn = QPushButton("Обновить")
        self._refresh_btn.clicked.connect(self.refresh_requested.emit)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(10)
        header.addWidget(self._title_label)
        header.addWidget(self._source_badge)
        header.addWidget(self._updated_label)
        header.addStretch(1)
        header.addWidget(self._prev_day_btn)
        header.addWidget(self._date_edit)
        header.addWidget(self._today_btn)
        header.addWidget(self._next_day_btn)
        header.addWidget(self._refresh_btn)

        self._stack = QStackedWidget()

        self._loading_label = QLabel("Загрузка расписания...")
        self._loading_label.setObjectName("mutedText")
        self._loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._loading_bar = QProgressBar()
        self._loading_bar.setRange(0, 0)
        self._loading_bar.setFixedWidth(240)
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

        self._timeline_container = QWidget()
        self._timeline_layout = QVBoxLayout(self._timeline_container)
        self._timeline_layout.setContentsMargins(0, 4, 4, 4)
        self._timeline_layout.setSpacing(10)
        self._timeline_layout.addStretch(1)

        self._scroll_area = QScrollArea()
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_area.setWidget(self._timeline_container)

        self._stack.addWidget(self._loading_page)
        self._stack.addWidget(self._empty_page)
        self._stack.addWidget(self._error_page)
        self._stack.addWidget(self._scroll_area)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        layout.addLayout(header)
        layout.addWidget(self._stack, 1)

        self.set_empty()

    def selected_date(self) -> str:
        return self._date_edit.date().toString("yyyy-MM-dd")

    def set_date(self, iso_date: str) -> None:
        parsed = QDate.fromString(iso_date, "yyyy-MM-dd")
        if not parsed.isValid():
            raise ValueError(f"Invalid ISO date: {iso_date!r}")
        self._date_edit.setDate(parsed)

    def _shift_days(self, delta: int) -> None:
        self._date_edit.setDate(self._date_edit.date().addDays(delta))

    def _on_date_changed(self, value: QDate) -> None:
        self.date_changed.emit(value.toString("yyyy-MM-dd"))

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
        self._stack.setCurrentWidget(self._loading_page)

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
        self._empty_label.setText(message)
        self._refresh_btn.setEnabled(True)
        self.set_source_status(source, updated_at)
        self._stack.setCurrentWidget(self._empty_page)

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
        self._stack.setCurrentWidget(self._error_page)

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

        for idx, entry in enumerate(entries, start=1):
            card = self._build_lesson_card(idx, entry)
            self._timeline_layout.insertWidget(self._timeline_layout.count() - 1, card)

        self._stack.setCurrentWidget(self._scroll_area)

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
        self._source_badge.style().unpolish(self._source_badge)
        self._source_badge.style().polish(self._source_badge)
        self._source_badge.show()

        if updated_at:
            self._updated_label.setText(f"Обновлено: {updated_at}")
            self._updated_label.show()
        else:
            self._updated_label.hide()

    def _clear_timeline(self) -> None:
        while self._timeline_layout.count() > 1:
            item = self._timeline_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _build_lesson_card(self, index: int, entry: ScheduleEntry) -> QFrame:
        card = QFrame()
        card.setObjectName("lessonRow")

        row_layout = QHBoxLayout(card)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(16)

        time_col = QVBoxLayout()
        time_col.setSpacing(2)
        time_label = QLabel(entry.time)
        time_label.setObjectName("lessonTime")
        time_label.setFixedWidth(120)
        pair_label = QLabel(f"{index} пара")
        pair_label.setObjectName("mutedText")
        time_col.addWidget(time_label)
        time_col.addWidget(pair_label)
        time_col.addStretch(1)

        info_col = QVBoxLayout()
        info_col.setSpacing(4)
        subject_label = QLabel(entry.subject)
        subject_label.setObjectName("sectionTitle")
        subject_label.setWordWrap(True)
        info_col.addWidget(subject_label)
        if entry.topic:
            topic_label = QLabel(entry.topic)
            topic_label.setObjectName("mutedText")
            topic_label.setWordWrap(True)
            info_col.addWidget(topic_label)

        meta_col = QVBoxLayout()
        meta_col.setSpacing(6)
        meta_col.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if entry.room:
            room_badge = QLabel(f"Ауд. {entry.room}")
            room_badge.setObjectName("pillBadge")
            room_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            meta_col.addWidget(room_badge, 0, Qt.AlignmentFlag.AlignRight)
        if entry.teacher:
            teacher_label = QLabel(entry.teacher)
            teacher_label.setObjectName("mutedText")
            teacher_label.setAlignment(Qt.AlignmentFlag.AlignRight)
            meta_col.addWidget(teacher_label)

        row_layout.addLayout(time_col)
        row_layout.addLayout(info_col, 1)
        row_layout.addLayout(meta_col)
        return card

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

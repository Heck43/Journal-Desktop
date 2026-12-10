"""Progress and attendance view with metric strip, subject mastery bars, and activity log."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontDatabase, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

ViewState = Literal["loading", "empty", "error", "data"]
SourceStatus = Literal["online", "cache", "offline"]

_COLUMNS = ("Дата", "Предмет", "Преподаватель", "Посещаемость", "Оценка", "Комментарий")
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
_EMPTY_MARKERS = {"", "-", "—"}
_ABSENCE_MARKERS = ("пропуск", "отсутств", "не был", "absent")
_ABSENCE_EXACT = {"н", "0", "нет"}
_MAX_MASTERY_SUBJECTS = 6

_SOURCE_LABELS: dict[SourceStatus, str] = {
    "online": "Онлайн",
    "cache": "Кэш",
    "offline": "Оффлайн",
}


@dataclass(frozen=True, slots=True)
class ProgressEntry:
    """Single attendance and grade row rendered by ProgressView."""

    date: str
    subject: str
    teacher: str = ""
    attendance: str = ""
    grade: str = ""
    comment: str = ""


def _parse_grades(grade_text: str) -> list[float]:
    values: list[float] = []
    for token in _NUMBER_RE.findall(grade_text.replace(",", ".")):
        val = float(token)
        if math.isfinite(val):
            values.append(val)
    return values


def _is_absent(attendance_text: str) -> bool:
    normalized = attendance_text.strip().lower()
    if normalized in _ABSENCE_EXACT:
        return True
    return any(marker in normalized for marker in _ABSENCE_MARKERS)


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


class _ElidedLabel(QLabel):
    """Single-line label that elides overflow text on the right without clipping mid-glyph."""

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        elided = self.fontMetrics().elidedText(
            self.text(), Qt.TextElideMode.ElideRight, self.width()
        )
        painter.drawText(self.rect(), int(self.alignment()), elided)


class ProgressView(QWidget):
    """Attendance and grades screen with metric strip, subject mastery bars, and live log."""

    refresh_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state: ViewState = "empty"
        self._source_status: SourceStatus | None = None
        self._entries: list[ProgressEntry] = []
        self._mono_font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)

        self._summary_bar = QFrame()
        self._summary_bar.setObjectName("summaryBar")

        self._avg_grade_label = QLabel("—")
        self._avg_grade_label.setObjectName("statValue")
        self._avg_grade_value = self._avg_grade_label

        self._attendance_label = QLabel("—")
        self._attendance_label.setObjectName("statValue")
        self._attendance_value = self._attendance_label

        self._attendance_bar = QProgressBar()
        self._attendance_bar.setRange(0, 100)
        self._attendance_bar.setValue(0)
        self._attendance_bar.setFixedHeight(4)
        self._attendance_bar.setTextVisible(False)

        self._total_lessons_label = QLabel("0")
        self._total_lessons_label.setObjectName("statValue")
        self._lessons_value = self._total_lessons_label

        self._absences_label = QLabel("Пропусков: 0")
        self._absences_label.setObjectName("mutedText")

        summary_layout = QHBoxLayout(self._summary_bar)
        summary_layout.setContentsMargins(0, 0, 0, 0)
        summary_layout.setSpacing(10)
        summary_layout.addWidget(self._build_metric_tile("Средний балл", self._avg_grade_label), 1)
        summary_layout.addWidget(
            self._build_metric_tile(
                "Посещаемость", self._attendance_label, self._attendance_bar
            ),
            1,
        )
        summary_layout.addWidget(
            self._build_metric_tile(
                "Занятий / Пропуски", self._total_lessons_label, self._absences_label
            ),
            1,
        )

        self._mastery_panel = QFrame()
        self._mastery_panel.setObjectName("subjectMasteryPanel")
        mastery_outer = QVBoxLayout(self._mastery_panel)
        mastery_outer.setContentsMargins(14, 12, 14, 12)
        mastery_outer.setSpacing(8)
        mastery_title = QLabel("Успеваемость по предметам")
        mastery_title.setObjectName("statLabel")
        mastery_outer.addWidget(mastery_title)
        self._mastery_rows_layout = QVBoxLayout()
        self._mastery_rows_layout.setContentsMargins(0, 0, 0, 0)
        self._mastery_rows_layout.setSpacing(6)
        mastery_outer.addLayout(self._mastery_rows_layout)
        self._mastery_panel.hide()

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Поиск по предмету...")
        self._search_input.setClearButtonEnabled(True)
        self._search_input.textChanged.connect(self._apply_filters)

        self._filter_combo = QComboBox()
        self._filter_combo.addItems(["Все", "С оценкой", "Пропуски"])
        self._filter_combo.setMinimumWidth(136)
        self._filter_combo.currentIndexChanged.connect(self._apply_filters)

        self._source_badge = QLabel()
        self._source_badge.setObjectName("sourceBadge")
        self._source_badge.hide()

        self._updated_label = QLabel()
        self._updated_label.setObjectName("mutedText")
        self._updated_label.hide()

        self._refresh_btn = QPushButton("Обновить")
        self._refresh_btn.clicked.connect(self.refresh_requested.emit)

        controls_row = QHBoxLayout()
        controls_row.setContentsMargins(0, 0, 0, 0)
        controls_row.setSpacing(8)
        controls_row.addWidget(self._search_input, 1)
        controls_row.addWidget(self._filter_combo)
        controls_row.addWidget(self._source_badge)
        controls_row.addWidget(self._updated_label)
        controls_row.addWidget(self._refresh_btn)

        self._stack = QStackedWidget()

        self._loading_label = QLabel("Загрузка успеваемости...")
        self._loading_label.setObjectName("mutedText")
        self._loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._loading_bar = QProgressBar()
        self._loading_bar.setRange(0, 0)
        self._loading_bar.setFixedWidth(220)
        self._loading_bar.setTextVisible(False)
        self._loading_page = self._wrap_loading_panel(self._loading_label, self._loading_bar)

        self._empty_label = QLabel("Нет записей об оценках и посещаемости.")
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

        self._table = QTableWidget(0, len(_COLUMNS))
        self._table.setFrameShape(QFrame.Shape.NoFrame)
        self._table.setHorizontalHeaderLabels(list(_COLUMNS))
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(40)
        self._table.setShowGrid(False)
        self._table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setWordWrap(True)
        header_view = self._table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self._table.setColumnWidth(0, 108)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self._table.setColumnWidth(4, 84)
        header_view.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)

        self._stack.addWidget(self._loading_page)
        self._stack.addWidget(self._empty_page)
        self._stack.addWidget(self._error_page)
        self._stack.addWidget(self._table)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(self._summary_bar)
        layout.addWidget(self._mastery_panel)
        layout.addLayout(controls_row)
        layout.addWidget(self._stack, 1)

        self.set_empty()

    @staticmethod
    def _build_metric_tile(
        caption: str,
        value_label: QLabel,
        extra: QWidget | None = None,
    ) -> QFrame:
        tile = QFrame()
        tile.setObjectName("metricTile")
        layout = QVBoxLayout(tile)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(4)
        caption_label = QLabel(caption)
        caption_label.setObjectName("statLabel")
        layout.addWidget(caption_label)
        layout.addWidget(value_label)
        if extra is not None:
            layout.addWidget(extra)
        return tile

    def state(self) -> ViewState:
        return self._state

    def source_status(self) -> SourceStatus | None:
        return self._source_status

    def entries(self) -> list[ProgressEntry]:
        return list(self._entries)

    def visible_row_count(self) -> int:
        return self._table.rowCount()

    def table(self) -> QTableWidget:
        return self._table

    def set_loading(self, message: str = "Загрузка успеваемости...") -> None:
        self._state = "loading"
        self._loading_label.setText(message)
        self._refresh_btn.setEnabled(False)
        self._stack.setCurrentWidget(self._loading_page)

    def set_empty(
        self,
        message: str = "Нет записей об оценках и посещаемости.",
        *,
        source: SourceStatus | None = None,
        updated_at: str | None = None,
    ) -> None:
        self._state = "empty"
        self._entries = []
        self._table.setRowCount(0)
        self._update_summary([])
        self._update_subject_mastery([])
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
        self._entries = []
        self._table.setRowCount(0)
        self._update_summary([])
        self._update_subject_mastery([])
        self._error_label.setText(message)
        self._refresh_btn.setEnabled(True)
        self.set_source_status(source, updated_at)
        self._stack.setCurrentWidget(self._error_page)

    def set_entries(
        self,
        entries: Sequence[ProgressEntry],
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
        self._update_summary(self._entries)
        self._update_subject_mastery(self._entries)
        self._apply_filters()
        self._stack.setCurrentWidget(self._table)

    set_progress = set_entries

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

    def _update_summary(self, entries: Sequence[ProgressEntry]) -> None:
        total = len(entries)
        grades: list[float] = []
        attended = 0
        absences = 0
        for entry in entries:
            grades.extend(_parse_grades(entry.grade))
            if _is_absent(entry.attendance):
                absences += 1
            elif entry.attendance.strip():
                attended += 1

        self._avg_grade_label.setText(f"{sum(grades) / len(grades):.2f}" if grades else "—")
        if total > 0:
            pct = round(attended * 100 / total)
            self._attendance_label.setText(f"{pct}%")
            self._attendance_bar.setValue(pct)
        else:
            self._attendance_label.setText("—")
            self._attendance_bar.setValue(0)
        self._total_lessons_label.setText(str(total))
        self._absences_label.setText(f"Пропусков: {absences}")

    def _clear_mastery_rows(self) -> None:
        while self._mastery_rows_layout.count() > 0:
            item = self._mastery_rows_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _update_subject_mastery(self, entries: Sequence[ProgressEntry]) -> None:
        self._clear_mastery_rows()
        by_subject: dict[str, list[float]] = defaultdict(list)
        max_grade = 0.0
        for entry in entries:
            parsed = _parse_grades(entry.grade)
            if parsed:
                by_subject[entry.subject].extend(parsed)
                max_grade = max(max_grade, max(parsed))

        if not by_subject:
            self._mastery_panel.hide()
            return

        # ITTOP uses a 12-point scale when grades exceed 5, otherwise standard 5-point scale.
        scale_max = 5.0 if max_grade <= 5.0 else 12.0
        ranked = sorted(
            by_subject.items(),
            key=lambda pair: (-len(pair[1]), pair[0].lower()),
        )[:_MAX_MASTERY_SUBJECTS]

        for subject, grades in ranked:
            avg = sum(grades) / len(grades)
            row_widget = self._build_mastery_row(subject, avg, len(grades), scale_max)
            self._mastery_rows_layout.addWidget(row_widget)

        self._mastery_panel.show()

    def _build_mastery_row(
        self,
        subject: str,
        average: float,
        count: int,
        scale_max: float,
    ) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        name_label = _ElidedLabel(subject)
        name_label.setObjectName("masterySubject")
        name_label.setToolTip(subject)
        name_label.setFixedWidth(190)
        name_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        bar = QProgressBar()
        bar.setObjectName("masteryBar")
        bar.setRange(0, round(scale_max * 10))
        bar.setValue(min(round(average * 10), round(scale_max * 10)))
        bar.setFixedHeight(5)
        bar.setTextVisible(False)

        avg_label = QLabel(f"{average:.1f}")
        avg_label.setObjectName("masteryValue")
        avg_label.setFont(self._mono_font)
        avg_label.setFixedWidth(40)
        avg_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        count_label = QLabel(f"{count} оц.")
        count_label.setObjectName("mutedText")
        count_label.setFixedWidth(52)
        count_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(name_label)
        layout.addWidget(bar, 1)
        layout.addWidget(avg_label)
        layout.addWidget(count_label)
        return row

    def _apply_filters(self) -> None:
        if not self._entries:
            self._table.setRowCount(0)
            return

        query = self._search_input.text().strip().lower()
        mode = self._filter_combo.currentText()

        filtered: list[ProgressEntry] = []
        for entry in self._entries:
            if query and query not in entry.subject.lower():
                continue
            if mode in {"С оценкой", "С оценками"} and entry.grade.strip() in _EMPTY_MARKERS:
                continue
            if mode == "Пропуски" and not _is_absent(entry.attendance):
                continue
            filtered.append(entry)

        self._render_rows(filtered)

    def _render_rows(self, entries: Sequence[ProgressEntry]) -> None:
        self._table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            values = (
                entry.date,
                entry.subject,
                entry.teacher,
                entry.attendance,
                entry.grade,
                entry.comment,
            )
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                if col == 0:
                    item.setFont(self._mono_font)
                elif col == 4:
                    item.setFont(self._mono_font)
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self._table.setItem(row, col, item)
        self._table.resizeRowsToContents()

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

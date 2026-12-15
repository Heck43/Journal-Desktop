"""Grades and attendance: subject list on the left, journal of the selected subject on the right."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFontDatabase
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ui.motion import install_smooth_scroll

ViewState = Literal["loading", "empty", "error", "data"]
SourceStatus = Literal["online", "cache", "offline"]

_COLUMNS = ("Дата", "Предмет", "Оценка", "Посещение", "Тема урока")
_COL_DATE, _COL_SUBJECT, _COL_GRADE, _COL_ATTENDANCE, _COL_TOPIC = range(len(_COLUMNS))
_MODES = ("Все", "С оценкой", "Пропуски")
_ALL_SUBJECTS = "Все предметы"
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
_EMPTY_MARKERS = {"", "-", "—"}
_ABSENCE_MARKERS = ("пропуск", "отсутств", "не был", "absent")
_ABSENCE_EXACT = {"н", "0", "нет"}

_GOOD = QColor("#00838F")
_MID = QColor("#D97706")
_BAD = QColor("#D91B42")
_MUTED = QColor("#64748B")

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


@dataclass(frozen=True, slots=True)
class _SubjectStats:
    subject: str
    average: float | None
    grade_count: int
    lessons: int
    absences: int
    teacher: str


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


def _format_date(raw: str) -> str:
    try:
        return date.fromisoformat(raw.strip()[:10]).strftime("%d.%m.%Y")
    except ValueError:
        return raw


def _grade_color(value: float, scale_max: float) -> QColor:
    ratio = value / scale_max
    if ratio >= 0.8:
        return _GOOD
    if ratio >= 0.6:
        return _MID
    return _BAD


def _plural(n: int, one: str, few: str, many: str) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


class ProgressView(QWidget):
    """Grades screen: pick a subject on the left, read its journal and totals on the right."""

    refresh_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state: ViewState = "empty"
        self._source_status: SourceStatus | None = None
        self._entries: list[ProgressEntry] = []
        self._stats: list[_SubjectStats] = []
        self._visible_subjects: list[str | None] = []
        self._scale_max = 5.0
        self._mode = "Все"
        self._mono_font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)

        self._avg_grade_label = QLabel("—")
        self._avg_grade_label.setObjectName("statValue")
        self._avg_grade_hint = QLabel("")
        self._avg_grade_hint.setObjectName("mutedText")

        self._attendance_label = QLabel("—")
        self._attendance_label.setObjectName("statValue")
        self._attendance_bar = QProgressBar()
        self._attendance_bar.setRange(0, 100)
        self._attendance_bar.setFixedHeight(4)
        self._attendance_bar.setTextVisible(False)
        self._attendance_hint = QLabel("")
        self._attendance_hint.setObjectName("mutedText")

        self._absences_label = QLabel("0")
        self._absences_label.setObjectName("statValue")
        self._absences_hint = QLabel("")
        self._absences_hint.setObjectName("mutedText")

        self._summary_bar = QFrame()
        self._summary_bar.setObjectName("summaryBar")
        summary_layout = QHBoxLayout(self._summary_bar)
        summary_layout.setContentsMargins(0, 0, 0, 0)
        summary_layout.setSpacing(10)
        summary_layout.addWidget(
            self._metric_tile("Средний балл", self._avg_grade_label, self._avg_grade_hint), 1
        )
        summary_layout.addWidget(
            self._metric_tile(
                "Посещаемость", self._attendance_label, self._attendance_bar, self._attendance_hint
            ),
            1,
        )
        summary_layout.addWidget(
            self._metric_tile("Пропуски", self._absences_label, self._absences_hint), 1
        )

        self._source_badge = QLabel()
        self._source_badge.setObjectName("sourceBadge")
        self._source_badge.hide()
        self._updated_label = QLabel()
        self._updated_label.setObjectName("headerMetaText")
        self._updated_label.hide()
        self._refresh_btn = QPushButton("Обновить")
        self._refresh_btn.clicked.connect(self.refresh_requested.emit)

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

        self._data_page = self._build_workspace()

        self._stack.addWidget(self._loading_page)
        self._stack.addWidget(self._empty_page)
        self._stack.addWidget(self._error_page)
        self._stack.addWidget(self._data_page)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(self._summary_bar)
        layout.addWidget(self._stack, 1)

        self.set_empty()

    # ---- construction -------------------------------------------------

    @staticmethod
    def _metric_tile(caption: str, value: QLabel, *extras: QWidget) -> QFrame:
        tile = QFrame()
        tile.setObjectName("metricTile")
        layout = QVBoxLayout(tile)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(4)
        caption_label = QLabel(caption)
        caption_label.setObjectName("statLabel")
        layout.addWidget(caption_label)
        layout.addWidget(value)
        for extra in extras:
            layout.addWidget(extra)
        return tile

    def _build_workspace(self) -> QSplitter:
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Найти предмет...")
        self._search_input.setClearButtonEnabled(True)
        self._search_input.textChanged.connect(self._rebuild_subject_list)

        self._subject_list = QListWidget()
        self._subject_list.setObjectName("subjectList")
        self._subject_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._subject_list.currentRowChanged.connect(self._on_subject_changed)
        install_smooth_scroll(self._subject_list)

        left = QWidget()
        left.setMinimumWidth(260)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(8)
        left_layout.addWidget(self._search_input)
        left_layout.addWidget(self._subject_list, 1)

        self._journal_title = QLabel(_ALL_SUBJECTS)
        self._journal_title.setObjectName("sectionTitle")
        self._journal_title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._journal_teacher = QLabel("")
        self._journal_teacher.setObjectName("mutedText")
        self._journal_teacher.hide()

        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(8)
        title_row.addWidget(self._journal_title, 1)
        title_row.addWidget(self._source_badge)
        title_row.addWidget(self._updated_label)
        title_row.addWidget(self._refresh_btn)

        self._mode_pills: dict[str, QPushButton] = {}
        pills_row = QHBoxLayout()
        pills_row.setContentsMargins(0, 0, 0, 0)
        pills_row.setSpacing(6)
        for mode in _MODES:
            pill = QPushButton(mode)
            pill.setObjectName("filterPill")
            pill.setCursor(Qt.CursorShape.PointingHandCursor)
            pill.setProperty("active", "true" if mode == self._mode else "false")
            pill.clicked.connect(lambda _checked=False, m=mode: self.set_mode(m))
            self._mode_pills[mode] = pill
            pills_row.addWidget(pill)
        pills_row.addStretch(1)

        self._table = QTableWidget(0, len(_COLUMNS))
        self._table.setObjectName("journalTable")
        self._table.setFrameShape(QFrame.Shape.NoFrame)
        self._table.setHorizontalHeaderLabels(list(_COLUMNS))
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self._table.verticalHeader().setDefaultSectionSize(36)
        self._table.setShowGrid(False)
        self._table.setWordWrap(False)
        self._table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        install_smooth_scroll(self._table)
        header = self._table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for col, width in ((_COL_DATE, 104), (_COL_GRADE, 80), (_COL_ATTENDANCE, 120)):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            self._table.setColumnWidth(col, width)
        header.setSectionResizeMode(_COL_SUBJECT, QHeaderView.ResizeMode.Interactive)
        self._table.setColumnWidth(_COL_SUBJECT, 220)
        header.setSectionResizeMode(_COL_TOPIC, QHeaderView.ResizeMode.Stretch)

        self._no_rows_label = QLabel("Нет записей под выбранный фильтр.")
        self._no_rows_label.setObjectName("mutedText")
        self._no_rows_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._no_rows_label.hide()

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(12, 0, 0, 0)
        right_layout.setSpacing(8)
        right_layout.addLayout(title_row)
        right_layout.addWidget(self._journal_teacher)
        right_layout.addLayout(pills_row)
        right_layout.addWidget(self._table, 1)
        right_layout.addWidget(self._no_rows_label)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 30)
        splitter.setStretchFactor(1, 70)
        splitter.setSizes([320, 760])
        return splitter

    # ---- public API ---------------------------------------------------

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

    def subject_list(self) -> QListWidget:
        return self._subject_list

    def selected_subject(self) -> str | None:
        row = self._subject_list.currentRow()
        if 0 <= row < len(self._visible_subjects):
            return self._visible_subjects[row]
        return None

    def select_subject(self, subject: str | None) -> None:
        if subject in self._visible_subjects:
            self._subject_list.setCurrentRow(self._visible_subjects.index(subject))

    def set_mode(self, mode: str) -> None:
        if mode not in _MODES:
            raise ValueError(f"Unknown mode: {mode}")
        self._mode = mode
        for label, pill in self._mode_pills.items():
            pill.setProperty("active", "true" if label == mode else "false")
            _repolish(pill)
        self._refresh_journal()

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
        self._reset_data()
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
        self._reset_data()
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
        if not entries:
            self.set_empty(source=source, updated_at=updated_at)
            return

        previous = self.selected_subject()
        self._state = "data"
        self._entries = sorted(entries, key=lambda e: e.date, reverse=True)
        all_grades = [g for e in self._entries for g in _parse_grades(e.grade)]
        # ITTOP uses a 12-point scale when grades exceed 5, otherwise the 5-point scale.
        self._scale_max = 12.0 if all_grades and max(all_grades) > 5.0 else 5.0
        self._stats = self._compute_stats(self._entries)
        self.set_source_status(source, updated_at)
        self._rebuild_subject_list(selected=previous)
        self._stack.setCurrentWidget(self._data_page)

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

    # ---- data ---------------------------------------------------------

    def _reset_data(self) -> None:
        self._entries = []
        self._stats = []
        self._visible_subjects = []
        self._subject_list.blockSignals(True)
        self._subject_list.clear()
        self._subject_list.blockSignals(False)
        self._table.setRowCount(0)
        self._update_summary([])

    @staticmethod
    def _compute_stats(entries: Sequence[ProgressEntry]) -> list[_SubjectStats]:
        grouped: dict[str, list[ProgressEntry]] = defaultdict(list)
        for entry in entries:
            grouped[entry.subject].append(entry)
        stats: list[_SubjectStats] = []
        for subject, rows in grouped.items():
            grades = [g for row in rows for g in _parse_grades(row.grade)]
            teacher = next((row.teacher for row in rows if row.teacher.strip()), "")
            stats.append(
                _SubjectStats(
                    subject=subject,
                    average=sum(grades) / len(grades) if grades else None,
                    grade_count=len(grades),
                    lessons=len(rows),
                    absences=sum(1 for row in rows if _is_absent(row.attendance)),
                    teacher=teacher,
                )
            )
        return sorted(stats, key=lambda s: s.subject.lower())

    def _scoped_entries(self) -> list[ProgressEntry]:
        subject = self.selected_subject()
        if subject is None:
            return self._entries
        return [e for e in self._entries if e.subject == subject]

    def _update_summary(self, entries: Sequence[ProgressEntry]) -> None:
        total = len(entries)
        grades = [g for e in entries for g in _parse_grades(e.grade)]
        absences = sum(1 for e in entries if _is_absent(e.attendance))
        marked = sum(1 for e in entries if e.attendance.strip() not in _EMPTY_MARKERS)

        if grades:
            self._avg_grade_label.setText(f"{sum(grades) / len(grades):.2f}")
            word = _plural(len(grades), "оценка", "оценки", "оценок")
            self._avg_grade_hint.setText(f"{len(grades)} {word}, шкала {self._scale_max:g}")
        else:
            self._avg_grade_label.setText("—")
            self._avg_grade_hint.setText("оценок пока нет")

        if marked:
            pct = round((marked - absences) * 100 / marked)
            self._attendance_label.setText(f"{pct}%")
            self._attendance_bar.setValue(pct)
            self._attendance_hint.setText(f"был на {marked - absences} из {marked} пар")
        else:
            self._attendance_label.setText("—")
            self._attendance_bar.setValue(0)
            self._attendance_hint.setText("")

        self._absences_label.setText(str(absences))
        self._absences_hint.setText(
            f"из {total} {_plural(total, 'пары', 'пар', 'пар')} в журнале" if total else ""
        )

    # ---- subject list -------------------------------------------------

    def _rebuild_subject_list(self, *_args: object, selected: str | None = None) -> None:
        if selected is None:
            selected = self.selected_subject()
        query = self._search_input.text().strip().lower()
        visible = [s for s in self._stats if not query or query in s.subject.lower()]

        self._subject_list.blockSignals(True)
        self._subject_list.clear()
        self._visible_subjects = []
        if not query:
            self._add_subject_row(None, self._overall_stats())
        for stats in visible:
            self._add_subject_row(stats.subject, stats)
        self._subject_list.blockSignals(False)

        if selected in self._visible_subjects:
            row = self._visible_subjects.index(selected)
        else:
            row = 0 if self._visible_subjects else -1
        self._subject_list.setCurrentRow(row)
        self._on_subject_changed(row)

    def _overall_stats(self) -> _SubjectStats:
        grades = [g for e in self._entries for g in _parse_grades(e.grade)]
        return _SubjectStats(
            subject=_ALL_SUBJECTS,
            average=sum(grades) / len(grades) if grades else None,
            grade_count=len(grades),
            lessons=len(self._entries),
            absences=sum(1 for e in self._entries if _is_absent(e.attendance)),
            teacher="",
        )

    def _add_subject_row(self, key: str | None, stats: _SubjectStats) -> None:
        widget = self._build_subject_row(stats)
        widget.adjustSize()
        hint = widget.sizeHint().expandedTo(widget.minimumSizeHint())
        item = QListWidgetItem()
        item.setSizeHint(QSize(0, hint.height() + 4))
        item.setToolTip(stats.subject)
        self._subject_list.addItem(item)
        self._subject_list.setItemWidget(item, widget)
        self._visible_subjects.append(key)

    def _build_subject_row(self, stats: _SubjectStats) -> QWidget:
        row = QWidget()
        row.setObjectName("subjectRow")
        row.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout = QVBoxLayout(row)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(5)

        top = QHBoxLayout()
        top.setSpacing(8)
        name = QLabel(stats.subject)
        name.setObjectName("masterySubject")
        name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        value = QLabel(f"{stats.average:.1f}" if stats.average is not None else "—")
        value.setObjectName("masteryValue")
        value.setFont(self._mono_font)
        if stats.average is not None:
            value.setStyleSheet(f"color: {_grade_color(stats.average, self._scale_max).name()};")
        top.addWidget(name, 1)
        top.addWidget(value)

        bar = QProgressBar()
        bar.setObjectName("masteryBar")
        bar.setRange(0, round(self._scale_max * 10))
        bar.setValue(round((stats.average or 0) * 10))
        bar.setFixedHeight(4)
        bar.setTextVisible(False)

        meta_parts = [f"{stats.grade_count} {_plural(stats.grade_count, 'оценка', 'оценки', 'оценок')}"]
        if stats.absences:
            meta_parts.append(
                f"{stats.absences} {_plural(stats.absences, 'пропуск', 'пропуска', 'пропусков')}"
            )
        meta = QLabel(" · ".join(meta_parts))
        meta.setObjectName("mutedText")

        layout.addLayout(top)
        layout.addWidget(bar)
        layout.addWidget(meta)
        return row

    def _on_subject_changed(self, _row: int) -> None:
        subject = self.selected_subject()
        stats = next((s for s in self._stats if s.subject == subject), None)
        self._journal_title.setText(subject or _ALL_SUBJECTS)
        self._journal_title.setToolTip(subject or "")
        teacher = stats.teacher if stats else ""
        self._journal_teacher.setText(f"Преподаватель: {teacher}" if teacher else "")
        self._journal_teacher.setVisible(bool(teacher))
        self._table.setColumnHidden(_COL_SUBJECT, subject is not None)
        self._update_summary(self._scoped_entries())
        self._refresh_journal()

    # ---- journal ------------------------------------------------------

    def _refresh_journal(self) -> None:
        scoped = self._scoped_entries()
        graded = [e for e in scoped if e.grade.strip() not in _EMPTY_MARKERS]
        absent = [e for e in scoped if _is_absent(e.attendance)]
        by_mode = {"Все": scoped, "С оценкой": graded, "Пропуски": absent}
        for mode, pill in self._mode_pills.items():
            pill.setText(f"{mode}  {len(by_mode[mode])}")
        rows = by_mode[self._mode]
        self._render_rows(rows)
        self._no_rows_label.setVisible(self._state == "data" and not rows)

    def _render_rows(self, entries: Sequence[ProgressEntry]) -> None:
        self._table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            absent = _is_absent(entry.attendance)
            grades = _parse_grades(entry.grade)
            grade_text = entry.grade.strip() if entry.grade.strip() not in _EMPTY_MARKERS else ""

            cells = {
                _COL_DATE: QTableWidgetItem(_format_date(entry.date)),
                _COL_SUBJECT: QTableWidgetItem(entry.subject),
                _COL_GRADE: QTableWidgetItem(grade_text),
                _COL_ATTENDANCE: QTableWidgetItem(entry.attendance),
                _COL_TOPIC: QTableWidgetItem(entry.comment),
            }
            cells[_COL_DATE].setFont(self._mono_font)
            cells[_COL_DATE].setToolTip(entry.date)
            cells[_COL_SUBJECT].setToolTip(entry.subject)
            cells[_COL_GRADE].setFont(self._mono_font)
            if grades:
                avg = sum(grades) / len(grades)
                cells[_COL_GRADE].setForeground(QBrush(_grade_color(avg, self._scale_max)))
            if absent:
                cells[_COL_ATTENDANCE].setForeground(QBrush(_BAD))
            elif entry.attendance.strip() in _EMPTY_MARKERS:
                cells[_COL_ATTENDANCE].setForeground(QBrush(_MUTED))
            topic_tip = entry.comment
            if entry.teacher:
                topic_tip = f"{entry.comment}\n\nПреподаватель: {entry.teacher}".strip()
            cells[_COL_TOPIC].setToolTip(topic_tip)

            for col, item in cells.items():
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                self._table.setItem(row, col, item)

    # ---- state panels -------------------------------------------------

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

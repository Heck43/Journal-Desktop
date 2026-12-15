"""Dashboard overview screen modeled on the Journal web home page using real data."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ui.homework_view import HomeworkEntry, _is_overdue, _status_bucket
from ui.motion import install_smooth_scroll
from ui.progress_view import ProgressEntry, _is_absent, _parse_grades
from ui.schedule_view import ScheduleEntry, SourceStatus

_SOURCE_LABELS: dict[SourceStatus, str] = {
    "online": "Онлайн",
    "cache": "Кэш",
    "offline": "Оффлайн",
}


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


class _SparklineWidget(QWidget):
    """Smooth cubic line chart rendered with QPainter from real series points."""

    def __init__(
        self,
        line_color: str,
        y_min: float,
        y_max: float,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._line_color = QColor(line_color)
        self._y_min = y_min
        self._y_max = y_max
        self._points: list[tuple[str, float]] = []
        self.setMinimumHeight(130)

    def set_series(self, points: Sequence[tuple[str, float]], y_max: float | None = None) -> None:
        self._points = list(points)
        if y_max is not None and y_max > self._y_min:
            self._y_max = y_max
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect()
        left_pad = 34
        right_pad = 14
        top_pad = 12
        bottom_pad = 26
        plot_w = max(10, rect.width() - left_pad - right_pad)
        plot_h = max(10, rect.height() - top_pad - bottom_pad)

        # Horizontal grid lines
        grid_pen = QPen(QColor("#E2ECEA"), 1)
        label_pen = QPen(QColor("#64748B"), 1)
        steps = 5 if (self._y_min == 0.0 and self._y_max == 5.0) else 4
        span = max(1.0, self._y_max - self._y_min)
        for idx in range(steps + 1):
            ratio = idx / steps
            y = top_pad + plot_h * (1.0 - ratio)
            painter.setPen(grid_pen)
            painter.drawLine(QPointF(left_pad, y), QPointF(left_pad + plot_w, y))
            val = self._y_min + span * ratio
            painter.setPen(label_pen)
            painter.drawText(
                2,
                int(y - 7),
                left_pad - 8,
                14,
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{val:.0f}",
            )

        if not self._points:
            painter.setPen(QColor("#64748B"))
            painter.drawText(
                left_pad,
                top_pad,
                plot_w,
                plot_h,
                Qt.AlignmentFlag.AlignCenter,
                "Недостаточно данных для графика",
            )
            return

        # Downsample dense series (>45 points) so the trend line stays legible.
        series = self._points
        if len(series) > 45:
            bucket_size = len(series) / 40.0
            sampled: list[tuple[str, float]] = []
            for i in range(40):
                start = int(i * bucket_size)
                end = max(start + 1, int((i + 1) * bucket_size))
                chunk = series[start:end]
                avg_val = sum(v for _, v in chunk) / len(chunk)
                sampled.append((chunk[len(chunk) // 2][0], avg_val))
            series = sampled

        coords: list[QPointF] = []
        count = len(series)
        for idx, (_, val) in enumerate(series):
            x = left_pad + (plot_w * 0.5 if count == 1 else plot_w * (idx / (count - 1)))
            clamped = max(self._y_min, min(self._y_max, val))
            norm = (clamped - self._y_min) / span
            y = top_pad + plot_h * (1.0 - norm)
            coords.append(QPointF(x, y))

        path = QPainterPath(coords[0])
        for i in range(1, len(coords)):
            prev_pt = coords[i - 1]
            curr_pt = coords[i]
            mid_x = (prev_pt.x() + curr_pt.x()) / 2.0
            path.cubicTo(
                QPointF(mid_x, prev_pt.y()),
                QPointF(mid_x, curr_pt.y()),
                curr_pt,
            )

        painter.setPen(QPen(self._line_color, 2.2))
        painter.drawPath(path)

        # Draw dots only for sparse series so dense timelines do not turn into blobs.
        if len(self._points) <= 45:
            painter.setBrush(self._line_color)
            for pt in coords:
                painter.drawEllipse(pt, 2.5, 2.5)

        # X-axis labels (up to 6 evenly spaced, clamped away from Y-axis)
        painter.setPen(QColor("#64748B"))
        step = max(1, (count - 1) // 5) if count > 6 else 1
        for idx in range(0, count, step):
            label = series[idx][0]
            raw_x = int(coords[idx].x() - 24)
            clamped_x = max(left_pad, min(rect.width() - 48, raw_x))
            painter.drawText(
                clamped_x,
                int(top_pad + plot_h + 6),
                48,
                16,
                Qt.AlignmentFlag.AlignCenter,
                label,
            )


class DashboardView(QWidget):
    """Home overview aggregating real grades, attendance, homework counts, and schedule."""

    refresh_requested = Signal()
    navigate_requested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._source_status: SourceStatus | None = None

        title = QLabel("ГЛАВНАЯ")
        title.setObjectName("pageTitle")

        self._source_badge = QLabel()
        self._source_badge.setObjectName("sourceBadge")
        self._source_badge.hide()

        self._updated_label = QLabel()
        self._updated_label.setObjectName("headerMetaText")
        self._updated_label.hide()

        self._refresh_btn = QPushButton("Обновить")
        self._refresh_btn.clicked.connect(self.refresh_requested)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(10)
        header.addWidget(title)
        header.addWidget(self._source_badge)
        header.addWidget(self._updated_label)
        header.addStretch(1)
        header.addWidget(self._refresh_btn)

        # ---- Card 1: Grades ----
        grades_card, grades_body = self._make_card("Оценки", "Подробнее ›", 2)
        self._avg_grade_value = QLabel("—")
        self._avg_grade_value.setObjectName("statValue")
        avg_sub = QLabel("Средний балл")
        avg_sub.setObjectName("statLabel")
        self._grades_chart = _SparklineWidget("#00838F", 0.0, 5.0)
        grades_body.addWidget(self._avg_grade_value)
        grades_body.addWidget(avg_sub)
        grades_body.addWidget(self._grades_chart, 1)

        # ---- Card 2: Attendance ----
        att_card, att_body = self._make_card("Посещаемость", "Подробнее ›", 2)
        self._att_value = QLabel("—")
        self._att_value.setObjectName("statValue")
        att_sub = QLabel("Посещаемость")
        att_sub.setObjectName("statLabel")
        self._att_chart = _SparklineWidget("#D91B42", 0.0, 100.0)
        att_body.addWidget(self._att_value)
        att_body.addWidget(att_sub)
        att_body.addWidget(self._att_chart, 1)

        # ---- Card 3: Homework summary ----
        hw_card, hw_body = self._make_card("Домашние задания", "Подробнее ›", 3)
        self._hw_total_value = QLabel("0")
        self._hw_total_value.setObjectName("statValue")
        self._hw_total_value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hw_total_lbl = QLabel("Все задания")
        hw_total_lbl.setObjectName("statLabel")
        hw_total_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hw_body.addWidget(self._hw_total_value)
        hw_body.addWidget(hw_total_lbl)

        hw_sub_card = QFrame()
        hw_sub_card.setObjectName("dashSubCard")
        hw_grid = QGridLayout(hw_sub_card)
        hw_grid.setContentsMargins(16, 12, 16, 12)
        hw_grid.setSpacing(10)

        self._hw_active_lbl = self._make_hw_stat_cell(hw_grid, 0, 0, "Текущие", "#4F46E5")
        self._hw_checked_lbl = self._make_hw_stat_cell(hw_grid, 0, 1, "Проверено", "#00838F")
        self._hw_submitted_lbl = self._make_hw_stat_cell(hw_grid, 1, 0, "На проверке", "#D97706")
        self._hw_overdue_lbl = self._make_hw_stat_cell(hw_grid, 1, 1, "Просрочено", "#D91B42")
        hw_body.addWidget(hw_sub_card)
        hw_body.addStretch(1)

        # ---- Card 4: Today schedule ----
        sched_card, sched_body = self._make_card("Ближайшие пары", "Расписание ›", 1)
        self._schedule_list_layout = QVBoxLayout()
        self._schedule_list_layout.setContentsMargins(0, 0, 0, 0)
        self._schedule_list_layout.setSpacing(6)
        self._schedule_empty = QLabel("Нет занятий на выбранный день")
        self._schedule_empty.setObjectName("mutedText")
        sched_body.addLayout(self._schedule_list_layout)
        sched_body.addWidget(self._schedule_empty)
        sched_body.addStretch(1)

        # ---- Banner CTA ----
        banner_btn = QPushButton("Открыть активные домашние задания и сдать работы  ›")
        banner_btn.setObjectName("dashBannerBtn")
        banner_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        banner_btn.clicked.connect(lambda: self.navigate_requested.emit(3))

        # ---- Grid container ----
        content = QWidget()
        grid = QGridLayout(content)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(14)
        grid.addWidget(grades_card, 0, 0)
        grid.addWidget(att_card, 0, 1)
        grid.addWidget(hw_card, 1, 0)
        grid.addWidget(sched_card, 1, 1)
        grid.addWidget(banner_btn, 2, 0, 1, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(content)
        install_smooth_scroll(scroll)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(14)
        root.addLayout(header)
        root.addWidget(scroll, 1)

    def _make_card(
        self,
        title_text: str,
        link_text: str,
        target_section: int,
    ) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("dashCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        lbl = QLabel(title_text)
        lbl.setObjectName("sectionTitle")
        btn = QPushButton(link_text)
        btn.setObjectName("linkButton")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda: self.navigate_requested.emit(target_section))
        top.addWidget(lbl)
        top.addStretch(1)
        top.addWidget(btn)
        layout.addLayout(top)
        return card, layout

    def _make_hw_stat_cell(
        self,
        grid: QGridLayout,
        row: int,
        col: int,
        caption: str,
        color: str,
    ) -> QLabel:
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(2)
        val = QLabel("0")
        val.setStyleSheet(f"font-size: 13pt; font-weight: 700; color: {color};")
        lbl = QLabel(caption)
        lbl.setObjectName("mutedText")
        box.addWidget(val)
        box.addWidget(lbl)
        grid.addLayout(box, row, col)
        return val

    def set_source_status(
        self,
        source: SourceStatus | None,
        updated_at: str | None = None,
        *,
        is_demo: bool = False,
    ) -> None:
        self._source_status = source
        if source is None:
            self._source_badge.hide()
            self._updated_label.hide()
            return
        if is_demo:
            self._source_badge.setText("Демо")
            self._source_badge.setProperty("sourceState", "demo")
        else:
            self._source_badge.setText(_SOURCE_LABELS[source])
            self._source_badge.setProperty("sourceState", source)
        _repolish(self._source_badge)
        self._source_badge.show()
        if updated_at:
            self._updated_label.setText(f"Обновлено: {updated_at}")
            self._updated_label.show()
        else:
            self._updated_label.hide()

    def set_progress_data(self, entries: Sequence[ProgressEntry]) -> None:
        all_grades: list[int] = []
        by_date_grades: dict[str, list[int]] = defaultdict(list)
        present = 0
        total_visits = 0
        by_date_att: dict[str, list[int]] = defaultdict(list)

        for entry in entries:
            short_date = entry.date[5:10] if len(entry.date) >= 10 else entry.date
            grades = _parse_grades(entry.grade)
            if grades:
                all_grades.extend(grades)
                by_date_grades[short_date].extend(grades)

            att_low = entry.attendance.strip().lower()
            if att_low and att_low != "—":
                total_visits += 1
                is_present = 0 if _is_absent(entry.attendance) else 1
                present += is_present
                by_date_att[short_date].append(is_present)

        if all_grades:
            avg = sum(all_grades) / len(all_grades)
            self._avg_grade_value.setText(f"{avg:.2f}".rstrip("0").rstrip("."))
            y_max = 12.0 if max(all_grades) > 5 else 5.0
            grade_series = [
                (day, sum(vals) / len(vals))
                for day, vals in sorted(by_date_grades.items())
            ]
            self._grades_chart.set_series(grade_series, y_max=y_max)
        else:
            self._avg_grade_value.setText("—")
            self._grades_chart.set_series([], y_max=5.0)

        if total_visits:
            pct = (present / total_visits) * 100.0
            self._att_value.setText(f"{pct:.0f}%")
            att_series = [
                (day, (sum(vals) / len(vals)) * 100.0)
                for day, vals in sorted(by_date_att.items())
            ]
            self._att_chart.set_series(att_series, y_max=100.0)
        else:
            self._att_value.setText("—")
            self._att_chart.set_series([], y_max=100.0)

    def set_homework_data(self, entries: Sequence[HomeworkEntry]) -> None:
        total = len(entries)
        active = 0
        overdue = 0
        submitted = 0
        checked = 0
        for entry in entries:
            bucket = _status_bucket(entry)
            if bucket == "active":
                if _is_overdue(entry.deadline):
                    overdue += 1
                else:
                    active += 1
            elif bucket == "submitted":
                submitted += 1
            else:
                checked += 1

        self._hw_total_value.setText(str(total))
        self._hw_active_lbl.setText(str(active))
        self._hw_checked_lbl.setText(str(checked))
        self._hw_submitted_lbl.setText(str(submitted))
        self._hw_overdue_lbl.setText(str(overdue))

    def set_schedule_data(self, entries: Sequence[ScheduleEntry]) -> None:
        while self._schedule_list_layout.count():
            item = self._schedule_list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        if not entries:
            self._schedule_empty.show()
            return

        self._schedule_empty.hide()
        for entry in entries[:5]:
            row = QFrame()
            row.setObjectName("dashSubCard")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(12, 8, 12, 8)
            row_layout.setSpacing(10)

            time_lbl = QLabel(entry.time)
            time_lbl.setObjectName("lessonTime")
            subj_lbl = QLabel(entry.subject)
            subj_lbl.setObjectName("lessonSubject")
            meta_parts = [p for p in (entry.room, entry.teacher) if p]
            meta_lbl = QLabel(" · ".join(meta_parts))
            meta_lbl.setObjectName("mutedText")

            row_layout.addWidget(time_lbl)
            row_layout.addWidget(subj_lbl, 1)
            if meta_parts:
                row_layout.addWidget(meta_lbl)
            self._schedule_list_layout.addWidget(row)

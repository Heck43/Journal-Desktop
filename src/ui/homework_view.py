"""Journal-style homework card grid with hover actions, info tooltips, and submit modal."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher
from typing import Literal

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRectF, QStringListModel, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QCompleter,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from ui.motion import install_smooth_scroll
from ui.theme import apply_pointing_cursors

ViewState = Literal["loading", "empty", "error", "data"]
SourceStatus = Literal["online", "cache", "offline"]
HomeworkBucket = Literal["active", "submitted", "checked"]
CardBucket = Literal["overdue", "active", "submitted", "checked"]

_STATUS_FILTERS = ("Все", "Активные", "Сдано", "Проверено")
_STATUS_GROUPS: dict[str, set[str]] = {
    "Активные": {
        "активные",
        "активное",
        "активно",
        "новое",
        "не сдано",
        "active",
        "new",
        "draft",
        "pending",
        "open",
    },
    "Сдано": {"сдано", "на проверке", "отправлено", "submitted", "uploaded", "sent"},
    "Проверено": {"проверено", "оценено", "зачтено", "checked", "graded", "approved", "done"},
}
_SOURCE_LABELS: dict[SourceStatus, str] = {
    "online": "Онлайн",
    "cache": "Кэш",
    "offline": "Оффлайн",
}
_CARD_WIDTH = 200
_CARD_MAX_WIDTH = 280
_CARD_HEIGHT = 242
_CARD_GAP = 14


def _make_doc_pixmap() -> QPixmap:
    """Draw a clean monochrome document icon without relying on emoji glyphs."""
    pix = QPixmap(24, 24)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor("#475569"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.drawRoundedRect(QRectF(5.0, 2.5, 14.0, 19.0), 2.0, 2.0)
    painter.drawLine(QPointF(8.0, 8.0), QPointF(16.0, 8.0))
    painter.drawLine(QPointF(8.0, 12.0), QPointF(16.0, 12.0))
    painter.drawLine(QPointF(8.0, 16.0), QPointF(13.0, 16.0))
    painter.end()
    return pix


@dataclass(frozen=True, slots=True)
class HomeworkEntry:
    """Single homework assignment rendered by HomeworkView."""

    assignment_id: str
    subject: str
    title: str
    deadline: str
    status: str
    description: str
    attachment_name: str = ""
    attachment_url: str = ""
    has_existing_submission: bool = False
    grade: str = ""
    teacher_comment: str = ""
    submitted_answer: str = ""
    submitted_filename: str = ""


def _matches_status_filter(status: str, filter_label: str) -> bool:
    if filter_label == "Все":
        return True
    normalized = status.strip().lower()
    group = _STATUS_GROUPS.get(filter_label)
    if group and normalized in group:
        return True
    return filter_label.lower() in normalized


def _matches_search(query: str, entry: HomeworkEntry) -> bool:
    if not query:
        return True
    haystack = f"{entry.subject} {entry.title}".lower()
    if query in haystack:
        return True
    query_words = [w for w in query.split() if w]
    if not query_words:
        return True
    tokens = [t.strip(".,:;!?()«»\"'") for t in haystack.split()]
    for word in query_words:
        if word in haystack:
            continue
        min_ratio = 0.72 if len(word) >= 5 else 0.75
        if len(word) >= 4 and any(
            len(tok) >= 4 and SequenceMatcher(None, word, tok).ratio() >= min_ratio
            for tok in tokens
        ):
            continue
        return False
    return True


def _status_bucket(entry: HomeworkEntry) -> HomeworkBucket:
    normalized = entry.status.strip().lower()
    if entry.grade.strip() or normalized in _STATUS_GROUPS["Проверено"]:
        return "checked"
    if entry.has_existing_submission or normalized in _STATUS_GROUPS["Сдано"]:
        return "submitted"
    return "active"


def _card_bucket(entry: HomeworkEntry) -> CardBucket:
    bucket = _status_bucket(entry)
    if bucket == "active" and _is_overdue(entry.deadline):
        return "overdue"
    return bucket


def _parse_deadline(deadline: str) -> date | None:
    text = deadline.strip()
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _is_overdue(deadline: str, today: date | None = None) -> bool:
    parsed = _parse_deadline(deadline)
    if parsed is None:
        return False
    return parsed < (today or date.today())


def _format_short_date(deadline: str) -> str:
    parsed = _parse_deadline(deadline)
    if parsed is None:
        return deadline or "-"
    return parsed.strftime("%d.%m.%Y")


def _sort_key(entry: HomeworkEntry) -> tuple[int, int, str]:
    bucket = _card_bucket(entry)
    bucket_rank = {"overdue": 0, "active": 1, "submitted": 2, "checked": 3}[bucket]
    parsed = _parse_deadline(entry.deadline)
    date_rank = parsed.toordinal() if parsed is not None else 9_999_999
    if bucket == "checked" and parsed is not None:
        date_rank = -date_rank
    return (bucket_rank, date_rank, entry.subject.lower())


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


class _DropZoneFrame(QFrame):
    """Dashed file drop zone matching the reference upload modal."""

    file_dropped = Signal(str)
    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("hwDropZone")
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Выбрать файл для загрузки")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("dragActive", "false")

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            self.setProperty("dragActive", "true")
            _repolish(self)
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragLeaveEvent(self, event) -> None:  # noqa: N802
        self.setProperty("dragActive", "false")
        _repolish(self)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        self.setProperty("dragActive", "false")
        _repolish(self)
        urls = event.mimeData().urls()
        if urls:
            local = urls[0].toLocalFile()
            if local:
                self.file_dropped.emit(local)
                event.acceptProposedAction()
                return
        super().dropEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class HomeworkSubmitDialog(QDialog):
    """Modal dialog for viewing assignment details and submitting a homework solution."""

    draft_changed = Signal(str, str, str)
    submit_requested = Signal(str, str, str, bool)
    attachment_preview_requested = Signal(str, str, str)
    attachment_open_requested = Signal(str, str, str)

    def __init__(
        self,
        entry: HomeworkEntry,
        draft_comment: str = "",
        draft_file: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("hwModal")
        self.setWindowTitle("Загрузка домашнего задания")
        self.setModal(True)
        self.setMinimumWidth(520)

        self._entry = entry
        self._selected_file = draft_file

        title_lbl = QLabel("Загрузка домашнего задания")
        title_lbl.setObjectName("sectionTitle")
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        meta_lbl = QLabel(
            f"{entry.subject}  ·  {entry.title}\n"
            f"Срок: {_format_short_date(entry.deadline)}  ·  Статус: {entry.status}"
        )
        meta_lbl.setObjectName("mutedText")
        meta_lbl.setWordWrap(True)

        desc_lbl = QLabel(entry.description.strip() or "Описание задания отсутствует.")
        desc_lbl.setWordWrap(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)
        root.addWidget(title_lbl)
        root.addWidget(meta_lbl)
        root.addWidget(desc_lbl)

        if entry.attachment_name.strip():
            att_row = QHBoxLayout()
            att_row.setContentsMargins(0, 0, 0, 0)
            att_row.setSpacing(8)
            raw_name = entry.attachment_name.strip()
            display_name = (
                raw_name if len(raw_name) <= 36 else f"{raw_name[:18]}...{raw_name[-12:]}"
            )
            att_lbl = QLabel(f"Файл задания: {display_name}")
            att_lbl.setObjectName("mutedText")
            att_lbl.setToolTip(raw_name)
            att_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            att_lbl.setWordWrap(True)
            self._preview_btn = QPushButton("Просмотреть")
            self._preview_btn.clicked.connect(
                lambda: self.attachment_preview_requested.emit(
                    entry.assignment_id, entry.attachment_name, entry.attachment_url
                )
            )
            self._open_btn = QPushButton("Открыть файл")
            self._open_btn.clicked.connect(
                lambda: self.attachment_open_requested.emit(
                    entry.assignment_id, entry.attachment_name, entry.attachment_url
                )
            )
            att_row.addWidget(att_lbl, 1)
            att_row.addWidget(self._preview_btn)
            att_row.addWidget(self._open_btn)
            root.addLayout(att_row)

        if (
            entry.submitted_filename.strip()
            or entry.submitted_answer.strip()
            or entry.grade.strip()
            or entry.teacher_comment.strip()
        ):
            fb_card = QFrame()
            fb_card.setObjectName("hwFeedbackCard")
            fb_layout = QVBoxLayout(fb_card)
            fb_layout.setContentsMargins(12, 10, 12, 10)
            fb_layout.setSpacing(4)
            parts: list[str] = []
            if entry.submitted_filename.strip():
                parts.append(f"Отправленный файл: {entry.submitted_filename}")
            if entry.submitted_answer.strip():
                parts.append(f"Ваш ответ: {entry.submitted_answer}")
            if entry.grade.strip():
                parts.append(f"Оценка: {entry.grade}")
            if entry.teacher_comment.strip():
                parts.append(f"Комментарий преподавателя: {entry.teacher_comment}")
            fb_lbl = QLabel("\n".join(parts))
            fb_lbl.setWordWrap(True)
            fb_layout.addWidget(fb_lbl)
            root.addWidget(fb_card)

        self._drop_zone = _DropZoneFrame()
        drop_layout = QVBoxLayout(self._drop_zone)
        drop_layout.setContentsMargins(16, 16, 16, 16)
        drop_layout.setSpacing(6)
        drop_hint = QLabel(
            "Рекомендуется загружать файлы в архиве.\n"
            "Вы можете перетащить файл сюда или кликнуть для выбора"
        )
        drop_hint.setObjectName("mutedText")
        drop_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_hint.setWordWrap(True)

        self._file_label = QLabel()
        self._file_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._file_label.setWordWrap(True)

        file_actions = QHBoxLayout()
        file_actions.setContentsMargins(0, 0, 0, 0)
        file_actions.setSpacing(8)
        choose_btn = QPushButton("Выбрать файл")
        choose_btn.clicked.connect(self._choose_file)
        self._clear_file_btn = QPushButton("Убрать файл")
        self._clear_file_btn.clicked.connect(self._clear_file)
        file_actions.addStretch(1)
        file_actions.addWidget(choose_btn)
        file_actions.addWidget(self._clear_file_btn)
        file_actions.addStretch(1)

        drop_layout.addWidget(drop_hint)
        drop_layout.addWidget(self._file_label)
        drop_layout.addLayout(file_actions)
        self._drop_zone.clicked.connect(self._choose_file)
        self._drop_zone.file_dropped.connect(self._set_file_path)

        self._comment_edit = QPlainTextEdit()
        self._comment_edit.setPlaceholderText("Здесь Вы можете написать ваш текстовый ответ")
        self._comment_edit.setFixedHeight(88)
        self._comment_edit.setPlainText(draft_comment)
        self._comment_edit.textChanged.connect(self._on_input_changed)

        self._cancel_btn = QPushButton("Закрыть")
        self._cancel_btn.setObjectName("secondaryMutedButton")
        self._cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cancel_btn.clicked.connect(self.reject)

        self._submit_btn = QPushButton("Отправить")
        self._submit_btn.setObjectName("primaryButton")
        self._submit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._submit_btn.clicked.connect(self._on_submit)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 4, 0, 0)
        footer.addWidget(self._cancel_btn)
        footer.addStretch(1)
        footer.addWidget(self._submit_btn)

        root.addWidget(self._drop_zone)
        root.addWidget(self._comment_edit)
        root.addLayout(footer)

        self._sync_file_ui()
        self._update_submit_state()
        apply_pointing_cursors(self)

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Выберите файл решения")
        if path:
            self._set_file_path(path)

    def _set_file_path(self, path: str) -> None:
        self._selected_file = path
        self._sync_file_ui()
        self._on_input_changed()

    def _clear_file(self) -> None:
        self._selected_file = ""
        self._sync_file_ui()
        self._on_input_changed()

    def _sync_file_ui(self) -> None:
        has_file = bool(self._selected_file.strip())
        self._file_label.setText(
            f"Выбран файл: {self._selected_file}" if has_file else "Файл не выбран"
        )
        self._clear_file_btn.setEnabled(has_file)

    def _on_input_changed(self) -> None:
        self._update_submit_state()
        self.draft_changed.emit(
            self._entry.assignment_id,
            self._comment_edit.toPlainText(),
            self._selected_file,
        )

    def _update_submit_state(self) -> None:
        has_content = bool(
            self._comment_edit.toPlainText().strip() or self._selected_file.strip()
        )
        self._submit_btn.setEnabled(has_content)

    def _on_submit(self) -> None:
        comment = self._comment_edit.toPlainText().strip()
        file_path = self._selected_file.strip()
        if not comment and not file_path:
            return
        allow_overwrite = False
        if self._entry.has_existing_submission:
            answer = QMessageBox.question(
                self,
                "Перезаписать предыдущую сдачу?",
                "По этому заданию уже есть загруженное решение. "
                "Отправить новое решение с заменой предыдущего?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            allow_overwrite = True

        self.submit_requested.emit(
            self._entry.assignment_id, comment, file_path, allow_overwrite
        )
        self.accept()


class _HomeworkCard(QFrame):
    """Vertical homework card with grade/status badge, info button, and hover overlay."""

    open_modal_requested = Signal(HomeworkEntry)
    download_requested = Signal(HomeworkEntry)

    def __init__(
        self,
        entry: HomeworkEntry,
        card_width: int = _CARD_WIDTH,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("hwCard")
        self.setFixedSize(card_width, _CARD_HEIGHT)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(f"{entry.subject}: {entry.title}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._entry = entry

        bucket = _card_bucket(entry)

        # Header: subject + (i) button
        subj_lbl = QLabel(entry.subject)
        subj_lbl.setObjectName("hwCardSubject")
        subj_lbl.setWordWrap(False)
        metrics = subj_lbl.fontMetrics()
        subj_lbl.setText(
            metrics.elidedText(entry.subject, Qt.TextElideMode.ElideRight, max(80, card_width - 52))
        )

        info_btn = QPushButton("i")
        info_btn.setObjectName("hwInfoBtn")
        info_btn.setAccessibleName(f"Подробнее о задании: {entry.title}")
        info_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        info_tooltip = (
            f"{entry.subject}\n"
            f"Тема: {entry.title}\n"
            f"Срок: {_format_short_date(entry.deadline)}\n"
            f"Статус: {entry.status}"
        )
        info_btn.setToolTip(info_tooltip)
        info_btn.clicked.connect(
            lambda: QToolTip.showText(
                info_btn.mapToGlobal(QPoint(0, info_btn.height())),
                info_tooltip,
                info_btn,
            )
        )

        header = QHBoxLayout()
        header.setContentsMargins(10, 8, 10, 0)
        header.setSpacing(6)
        header.addWidget(subj_lbl, 1)
        header.addWidget(info_btn)

        # Center: big grade circle or document badge
        center_box = QVBoxLayout()
        center_box.setContentsMargins(10, 4, 10, 4)
        center_box.setSpacing(4)
        center_box.addStretch(1)

        if entry.grade.strip():
            circle = QLabel(entry.grade.strip())
            circle.setObjectName("hwGradeCircle")
            circle.setAlignment(Qt.AlignmentFlag.AlignCenter)
            tone = "good"
            if bucket == "overdue" or entry.grade.strip() in {"1", "2"}:
                tone = "bad"
            circle.setProperty("gradeTone", tone)
            center_box.addWidget(circle, 0, Qt.AlignmentFlag.AlignCenter)
        else:
            doc_badge = QLabel()
            doc_badge.setObjectName("hwDocBadge")
            doc_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if bucket == "submitted":
                doc_badge.setText("✓")
            else:
                doc_badge.setPixmap(_make_doc_pixmap())
            center_box.addWidget(doc_badge, 0, Qt.AlignmentFlag.AlignCenter)

        clean_title = entry.title.strip()
        if len(clean_title) > 44:
            clean_title = clean_title[:41].rstrip() + "..."
        title_lbl = QLabel(clean_title)
        title_lbl.setObjectName("mutedText")
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        title_lbl.setWordWrap(True)
        title_lbl.setToolTip(entry.title)
        center_box.addWidget(title_lbl)
        center_box.addStretch(1)

        # Footer strip
        footer = QFrame()
        footer.setObjectName("hwCardFooter")
        footer.setProperty("hwBucket", bucket)
        footer.setFixedHeight(36)
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(10, 4, 10, 4)
        footer_layout.setSpacing(4)

        short_date = _format_short_date(entry.deadline)
        left_lbl = QLabel(f"Срок\n{short_date}")
        left_lbl.setObjectName("hwFooterText")
        right_text = {
            "overdue": "Истекший",
            "checked": "Проверено",
            "submitted": "На проверке",
            "active": "Активно",
        }[bucket]
        right_lbl = QLabel(right_text)
        right_lbl.setObjectName("hwFooterText")
        right_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        footer_layout.addWidget(left_lbl)
        footer_layout.addStretch(1)
        footer_layout.addWidget(right_lbl)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addLayout(header)
        root.addLayout(center_box, 1)
        root.addWidget(footer)

        # Hover overlay (below header so the info button remains accessible)
        self._overlay = QFrame(self)
        self._overlay.setObjectName("hwHoverOverlay")
        self._overlay.setGeometry(0, 34, card_width, _CARD_HEIGHT - 36 - 34)
        overlay_layout = QVBoxLayout(self._overlay)
        overlay_layout.setContentsMargins(12, 10, 12, 10)
        overlay_layout.setSpacing(8)
        overlay_layout.addStretch(1)

        if entry.attachment_name.strip():
            dl_btn = QPushButton("↓ Задание")
            dl_btn.setObjectName("hwOverlayBtn")
            dl_btn.setToolTip("Скачать / просмотреть задание")
            dl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            dl_btn.clicked.connect(lambda: self.download_requested.emit(self._entry))
            overlay_layout.addWidget(dl_btn)

        upload_label = "↑ Открыть" if bucket in {"checked", "submitted"} else "↑ Сдать"
        upload_btn = QPushButton(upload_label)
        upload_btn.setObjectName("hwOverlayBtn")
        upload_btn.setToolTip("Открыть окно задания")
        upload_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        upload_btn.clicked.connect(lambda: self.open_modal_requested.emit(self._entry))
        overlay_layout.addWidget(upload_btn)
        overlay_layout.addStretch(1)
        self._overlay.hide()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._overlay.show()
        self._overlay.raise_()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._overlay.hide()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.open_modal_requested.emit(self._entry)
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.open_modal_requested.emit(self._entry)
            event.accept()
            return
        super().keyPressEvent(event)


class HomeworkView(QWidget):
    """Homework card-grid workspace with grouped sections, filters, and submit modal."""

    refresh_requested = Signal()
    submit_requested = Signal(str, str, str, bool)
    draft_changed = Signal(str, str, str)
    attachment_preview_requested = Signal(str, str, str)
    attachment_open_requested = Signal(str, str, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state: ViewState = "empty"
        self._source_status: SourceStatus | None = None
        self._entries: list[HomeworkEntry] = []
        self._filtered: list[HomeworkEntry] = []
        self._selected_id: str | None = None
        self._active_status_filter = "Все"
        self._drafts: dict[str, tuple[str, str]] = {}
        self._attachment_loading = False
        self._active_modal: HomeworkSubmitDialog | None = None
        self._last_layout_dims: tuple[int, int] = (0, 0)

        self._draft_timer = QTimer(self)
        self._draft_timer.setSingleShot(True)
        self._draft_timer.setInterval(250)
        self._pending_draft_id = ""
        self._pending_draft_text = ""
        self._pending_draft_file = ""
        self._draft_timer.timeout.connect(self._emit_pending_draft)

        title = QLabel("ДОМАШНИЕ ЗАДАНИЯ")
        title.setObjectName("pageTitle")

        self._source_badge = QLabel()
        self._source_badge.setObjectName("sourceBadge")
        self._source_badge.hide()

        self._updated_label = QLabel()
        self._updated_label.setObjectName("headerMetaText")
        self._updated_label.hide()

        self._total_label = QLabel("Все задания: 0")
        self._total_label.setObjectName("headerMetaText")

        self._refresh_btn = QPushButton("Обновить")
        self._refresh_btn.clicked.connect(self.refresh_requested.emit)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(10)
        header.addWidget(title)
        header.addWidget(self._source_badge)
        header.addWidget(self._updated_label)
        header.addStretch(1)
        header.addWidget(self._total_label)
        header.addWidget(self._refresh_btn)

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Все предметы или поиск по теме…")
        self._search_input.setClearButtonEnabled(True)
        self._search_input.setMinimumWidth(260)
        self._search_input.textChanged.connect(self._apply_filters)

        self._subjects_model = QStringListModel(["Все предметы"], self)
        self._subject_completer = QCompleter(self._subjects_model, self)
        self._subject_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._subject_completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self._subject_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self._subject_completer.popup().setObjectName("subjectCompleterPopup")
        self._subject_completer.activated.connect(self._on_subject_picked)
        self._search_input.setCompleter(self._subject_completer)

        self._subjects_toggle_btn = QPushButton("▾")
        self._subjects_toggle_btn.setObjectName("subjectsToggleBtn")
        self._subjects_toggle_btn.setAccessibleName("Показать все предметы")
        self._subjects_toggle_btn.setToolTip("Показать все предметы")
        self._subjects_toggle_btn.setFixedWidth(28)
        self._subjects_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._subjects_toggle_btn.clicked.connect(self._show_all_subjects_popup)

        self._filter_buttons: dict[str, QPushButton] = {}
        filters_row = QHBoxLayout()
        filters_row.setContentsMargins(0, 0, 0, 0)
        filters_row.setSpacing(8)
        filters_row.addWidget(self._search_input)
        filters_row.addWidget(self._subjects_toggle_btn)
        filters_row.addSpacing(8)
        for label in _STATUS_FILTERS:
            btn = QPushButton(label)
            btn.setObjectName("filterPill")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setProperty("active", "true" if label == "Все" else "false")
            btn.clicked.connect(lambda _checked=False, name=label: self._set_status_filter(name))
            self._filter_buttons[label] = btn
            filters_row.addWidget(btn)
        filters_row.addStretch(1)

        self._stack = QStackedWidget()
        self._loading_label = QLabel("Загрузка списка домашних заданий...")
        self._loading_label.setObjectName("mutedText")
        self._loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._loading_bar = QProgressBar()
        self._loading_bar.setRange(0, 0)
        self._loading_bar.setFixedWidth(220)
        self._loading_bar.setTextVisible(False)
        self._loading_page = self._wrap_loading_panel()

        self._empty_label = QLabel("Домашних заданий нет.")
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

        self._sections_host = QWidget()
        self._sections_layout = QVBoxLayout(self._sections_host)
        self._sections_layout.setContentsMargins(0, 4, 6, 12)
        self._sections_layout.setSpacing(18)

        self._scroll_area = QScrollArea()
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_area.setWidget(self._sections_host)
        self._scroll_area.viewport().installEventFilter(self)
        install_smooth_scroll(self._scroll_area)

        self._stack.addWidget(self._loading_page)
        self._stack.addWidget(self._empty_page)
        self._stack.addWidget(self._error_page)
        self._stack.addWidget(self._scroll_area)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)
        root.addLayout(header)
        root.addLayout(filters_row)
        root.addWidget(self._stack, 1)

        self.set_empty()
        apply_pointing_cursors(self)

    def _wrap_loading_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("statePanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        layout.addStretch(1)
        layout.addWidget(self._loading_label)
        layout.addWidget(self._loading_bar, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)
        return panel

    def _wrap_state_panel(self, label: QLabel) -> QFrame:
        panel = QFrame()
        panel.setObjectName("statePanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.addStretch(1)
        layout.addWidget(label)
        layout.addStretch(1)
        return panel

    def _build_error_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("statePanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        layout.addStretch(1)
        layout.addWidget(self._error_label)
        layout.addWidget(self._retry_btn, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)
        return panel

    def state(self) -> ViewState:
        return self._state

    def source_status(self) -> SourceStatus | None:
        return self._source_status

    def entries(self) -> list[HomeworkEntry]:
        return list(self._entries)

    def filtered_entries(self) -> list[HomeworkEntry]:
        return list(self._filtered)

    def row_count(self) -> int:
        return len(self._filtered)

    def visible_count(self) -> int:
        return len(self._filtered)

    def selected_entry(self) -> HomeworkEntry | None:
        if not self._selected_id:
            return None
        for entry in self._entries:
            if entry.assignment_id == self._selected_id:
                return entry
        return None

    def set_loading(self, message: str = "Загрузка списка домашних заданий...") -> None:
        self._state = "loading"
        self._loading_label.setText(message)
        self._refresh_btn.setEnabled(False)
        self._stack.setCurrentWidget(self._loading_page)

    def set_empty(
        self,
        message: str = "Домашних заданий нет.",
        *,
        source: SourceStatus | None = None,
        updated_at: str | None = None,
    ) -> None:
        self._state = "empty"
        self._entries = []
        self._filtered = []
        self._selected_id = None
        self._clear_sections()
        self._empty_label.setText(message)
        self._total_label.setText("Все задания: 0")
        self._refresh_btn.setEnabled(True)
        self.set_source_status(source, updated_at)
        self._update_filter_counts()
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

    def set_entries(
        self,
        entries: Sequence[HomeworkEntry],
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
        self._total_label.setText(f"Все задания: {len(self._entries)}")
        subjects = sorted({e.subject for e in self._entries if e.subject.strip()})
        self._subjects_model.setStringList(["Все предметы", *subjects])
        self._apply_filters()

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

    def set_drafts(self, drafts: dict[str, tuple[str, str]]) -> None:
        self._drafts = dict(drafts)

    def clear_draft(self, assignment_id: str) -> None:
        self._drafts.pop(assignment_id, None)

    def set_attachment_loading(self, loading: bool) -> None:
        self._attachment_loading = loading
        if self._active_modal is not None:
            self._active_modal.setEnabled(not loading)

    def show_attachment_preview(self, filename: str, text: str) -> None:
        dlg = QDialog(self)
        dlg.setObjectName("hwModal")
        dlg.setWindowTitle(f"Предпросмотр: {filename}")
        dlg.resize(560, 420)
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        viewer = QPlainTextEdit()
        viewer.setReadOnly(True)
        viewer.setPlainText(text)
        close_btn = QPushButton("Закрыть")
        close_btn.setObjectName("primaryButton")
        close_btn.clicked.connect(dlg.accept)
        layout.addWidget(viewer, 1)
        layout.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignRight)
        dlg.exec()

    def _on_subject_picked(self, text: str) -> None:
        if text == "Все предметы":
            self._search_input.clear()
        else:
            self._search_input.setText(text)

    def _show_all_subjects_popup(self) -> None:
        self._subject_completer.setCompletionPrefix("")
        self._subject_completer.complete()

    def _set_status_filter(self, label: str) -> None:
        self._active_status_filter = label
        for name, btn in self._filter_buttons.items():
            btn.setProperty("active", "true" if name == label else "false")
            _repolish(btn)
        self._apply_filters()

    def _update_filter_counts(self) -> None:
        counts = {name: 0 for name in _STATUS_FILTERS}
        counts["Все"] = len(self._entries)
        for entry in self._entries:
            for name in _STATUS_FILTERS[1:]:
                if _matches_status_filter(entry.status, name):
                    counts[name] += 1
        for name, btn in self._filter_buttons.items():
            btn.setText(f"{name} ({counts[name]})" if self._entries else name)

    def _apply_filters(self) -> None:
        if not self._entries:
            return
        query = self._search_input.text().strip().lower()
        self._update_filter_counts()
        filtered = [
            entry
            for entry in self._entries
            if _matches_status_filter(entry.status, self._active_status_filter)
            and _matches_search(query, entry)
        ]
        filtered.sort(key=_sort_key)
        self._filtered = filtered
        self._rebuild_grid()

    def _clear_sections(self) -> None:
        while self._sections_layout.count() > 0:
            item = self._sections_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def _grid_geometry(self) -> tuple[int, int]:
        avail = max(_CARD_WIDTH, self._scroll_area.viewport().width() - 24)
        cols = max(1, (avail + _CARD_GAP) // (_CARD_WIDTH + _CARD_GAP))
        card_w = min(_CARD_MAX_WIDTH, max(_CARD_WIDTH, (avail - _CARD_GAP * (cols - 1)) // cols))
        return cols, card_w

    def _rebuild_grid(self) -> None:
        self._clear_sections()
        if not self._filtered:
            self._last_layout_dims = (0, 0)
            self._empty_label.setText("По выбранным фильтрам заданий не найдено.")
            self._stack.setCurrentWidget(self._empty_page)
            return

        groups: dict[CardBucket, list[HomeworkEntry]] = {
            "overdue": [],
            "active": [],
            "submitted": [],
            "checked": [],
        }
        for entry in self._filtered:
            groups[_card_bucket(entry)].append(entry)

        titles: list[tuple[CardBucket, str]] = [
            ("overdue", "Просрочено"),
            ("active", "Текущие"),
            ("submitted", "На проверке"),
            ("checked", "Проверено"),
        ]
        cols, card_w = self._grid_geometry()
        self._last_layout_dims = (cols, card_w)
        for bucket, label in titles:
            items = groups[bucket]
            if not items:
                continue
            sec_title = QLabel(f"{label}: {len(items)}")
            sec_title.setObjectName("sectionTitle")
            self._sections_layout.addWidget(sec_title)

            grid_host = QWidget()
            grid = QGridLayout(grid_host)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(_CARD_GAP)
            grid.setVerticalSpacing(_CARD_GAP)
            for idx, entry in enumerate(items):
                card = _HomeworkCard(entry, card_width=card_w)
                card.open_modal_requested.connect(self.open_assignment_modal)
                card.download_requested.connect(self._on_card_download)
                grid.addWidget(card, idx // cols, idx % cols, Qt.AlignmentFlag.AlignLeft)
            grid.setColumnStretch(cols, 1)
            self._sections_layout.addWidget(grid_host)

        self._sections_layout.addStretch(1)
        self._stack.setCurrentWidget(self._scroll_area)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if (
            watched is self._scroll_area.viewport()
            and event.type() == QEvent.Type.Resize
            and self._state == "data"
            and self._filtered
        ):
            dims = self._grid_geometry()
            if dims != self._last_layout_dims:
                self._rebuild_grid()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._state == "data" and self._filtered:
            dims = self._grid_geometry()
            if dims != self._last_layout_dims:
                self._rebuild_grid()

    def _on_card_download(self, entry: HomeworkEntry) -> None:
        self._selected_id = entry.assignment_id
        self.attachment_open_requested.emit(
            entry.assignment_id, entry.attachment_name, entry.attachment_url
        )

    def open_assignment_modal(self, entry: HomeworkEntry) -> None:
        self._selected_id = entry.assignment_id
        draft_comment, draft_file = self._drafts.get(entry.assignment_id, ("", ""))
        dlg = HomeworkSubmitDialog(entry, draft_comment, draft_file, self)
        dlg.draft_changed.connect(self._schedule_draft_emit)
        dlg.submit_requested.connect(self.submit_requested.emit)
        dlg.attachment_preview_requested.connect(self.attachment_preview_requested.emit)
        dlg.attachment_open_requested.connect(self.attachment_open_requested.emit)
        self._active_modal = dlg
        try:
            dlg.exec()
        finally:
            self._active_modal = None
            if self._draft_timer.isActive():
                self._draft_timer.stop()
                self._emit_pending_draft()

    def _schedule_draft_emit(self, assignment_id: str, comment: str, file_path: str) -> None:
        self._drafts[assignment_id] = (comment, file_path)
        self._pending_draft_id = assignment_id
        self._pending_draft_text = comment
        self._pending_draft_file = file_path
        self._draft_timer.start()

    def _emit_pending_draft(self) -> None:
        if self._pending_draft_id:
            self.draft_changed.emit(
                self._pending_draft_id,
                self._pending_draft_text,
                self._pending_draft_file,
            )

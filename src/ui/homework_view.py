"""Linear-inspired master-detail homework workspace with status/subject filters and submit guard."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher
from typing import Literal

from PySide6.QtCore import QStringListModel, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QComboBox,
    QCompleter,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.motion import install_smooth_scroll

ViewState = Literal["loading", "empty", "error", "data"]
SourceStatus = Literal["online", "cache", "offline"]
HomeworkBucket = Literal["active", "submitted", "checked"]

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
_BUCKET_DOTS: dict[HomeworkBucket, str] = {
    "active": "●",
    "submitted": "◐",
    "checked": "✓",
}
_BUCKET_ORDER: dict[HomeworkBucket, int] = {"active": 0, "submitted": 1, "checked": 2}
_OVERDUE_BRUSH = QBrush(QColor("#f87171"))
_MUTED_BRUSH = QBrush(QColor("#7c8294"))
_SOURCE_LABELS: dict[SourceStatus, str] = {
    "online": "Онлайн",
    "cache": "Кэш",
    "offline": "Оффлайн",
}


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


def _status_bucket(status: str) -> HomeworkBucket:
    if _matches_status_filter(status, "Проверено"):
        return "checked"
    if _matches_status_filter(status, "Сдано"):
        return "submitted"
    return "active"


def _parse_deadline(raw: str) -> date | None:
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError:
        return None


def _is_overdue(entry: HomeworkEntry) -> bool:
    due = _parse_deadline(entry.deadline)
    return due is not None and _status_bucket(entry.status) == "active" and due < date.today()


def _deadline_caption(entry: HomeworkEntry) -> str:
    due = _parse_deadline(entry.deadline)
    if due is None:
        return entry.deadline
    text = due.strftime("%d.%m.%Y")
    if _status_bucket(entry.status) != "active":
        return f"срок {text}"
    days = (due - date.today()).days
    if days < 0:
        return f"просрочено · {text}"
    if days == 0:
        return "сегодня"
    if days == 1:
        return "завтра"
    return f"до {text}"


def _sort_key(entry: HomeworkEntry) -> tuple[int, int, int]:
    """Active first (nearest deadline, then overdue), then submitted, then checked (newest first)."""
    bucket = _status_bucket(entry.status)
    due = _parse_deadline(entry.deadline)
    ordinal = due.toordinal() if due else 0
    if bucket == "active":
        if due is None:
            return (0, 2, 0)
        if due >= date.today():
            return (0, 0, ordinal)
        return (0, 1, -ordinal)
    return (_BUCKET_ORDER[bucket], 0, -ordinal)


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


class HomeworkView(QWidget):
    """Master-detail homework workspace styled as a compact issue tracker."""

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
        self._filtered_entries: list[HomeworkEntry] = []
        self._subjects: list[str] = []
        self._subjects_lower: set[str] = set()
        self._selected_file_path: str = ""
        self._drafts: dict[str, tuple[str, str]] = {}
        self._loading_draft = False
        self._active_assignment_id: str | None = None
        self._draft_timer = QTimer(self)
        self._draft_timer.setSingleShot(True)
        self._draft_timer.setInterval(350)
        self._draft_timer.timeout.connect(self._flush_draft)
        self._filter_pills: dict[str, QPushButton] = {}

        # Hidden combo stays synchronized with the filter pills for external callers/tests.
        self._status_filter = QComboBox(self)
        self._status_filter.addItems(list(_STATUS_FILTERS))
        self._status_filter.hide()
        self._status_filter.currentTextChanged.connect(self._on_status_filter_changed)

        self._source_badge = QLabel()
        self._source_badge.setObjectName("sourceBadge")
        self._source_badge.hide()

        self._updated_label = QLabel()
        self._updated_label.setObjectName("mutedText")
        self._updated_label.hide()

        self._refresh_btn = QPushButton("Обновить")
        self._refresh_btn.clicked.connect(self.refresh_requested.emit)

        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(0, 0, 0, 0)
        toolbar.setSpacing(6)
        for label in _STATUS_FILTERS:
            pill = QPushButton(label)
            pill.setObjectName("filterPill")
            pill.setCursor(Qt.CursorShape.PointingHandCursor)
            pill.setProperty("active", "true" if label == "Все" else "false")
            pill.clicked.connect(lambda _checked=False, text=label: self._select_filter(text))
            self._filter_pills[label] = pill
            toolbar.addWidget(pill)

        toolbar.addStretch(1)
        toolbar.addWidget(self._source_badge)
        toolbar.addWidget(self._updated_label)
        toolbar.addWidget(self._refresh_btn)

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Поиск по предмету или заданию...")
        self._search_input.setClearButtonEnabled(True)
        self._search_input.textChanged.connect(self._apply_filters)

        self._subject_model = QStringListModel(self)
        self._subject_completer = QCompleter(self._subject_model, self)
        self._subject_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._subject_completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self._subject_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self._subject_completer.setMaxVisibleItems(10)
        popup = self._subject_completer.popup()
        if popup is not None:
            popup.setObjectName("subjectCompleterPopup")
        self._subject_completer.activated.connect(self._on_subject_completed)
        self._search_input.setCompleter(self._subject_completer)

        self._subjects_btn = QPushButton("▾")
        self._subjects_btn.setObjectName("subjectsToggleBtn")
        self._subjects_btn.setToolTip("Показать все предметы")
        self._subjects_btn.setFixedWidth(34)
        self._subjects_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._subjects_btn.clicked.connect(self._show_all_subjects)

        self._stack = QStackedWidget()

        self._loading_label = QLabel("Загрузка домашних заданий...")
        self._loading_label.setObjectName("mutedText")
        self._loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._loading_bar = QProgressBar()
        self._loading_bar.setRange(0, 0)
        self._loading_bar.setFixedWidth(240)
        self._loading_bar.setTextVisible(False)
        self._loading_page = self._wrap_loading_panel(self._loading_label, self._loading_bar)

        self._empty_label = QLabel("Домашних заданий пока нет.")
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
        layout.setSpacing(10)
        layout.addLayout(toolbar)
        layout.addWidget(self._stack, 1)

        self.set_empty()

    def _build_workspace(self) -> QSplitter:
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        self._list = QListWidget()
        self._list.setObjectName("hwList")
        self._list.setMinimumWidth(260)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._list.setWordWrap(False)
        self._list.currentRowChanged.connect(self._on_selection_changed)
        install_smooth_scroll(self._list)

        search_row = QHBoxLayout()
        search_row.setContentsMargins(0, 0, 0, 0)
        search_row.setSpacing(6)
        search_row.addWidget(self._search_input, 1)
        search_row.addWidget(self._subjects_btn)

        master_pane = QWidget()
        master_layout = QVBoxLayout(master_pane)
        master_layout.setContentsMargins(0, 0, 0, 0)
        master_layout.setSpacing(8)
        master_layout.addLayout(search_row)
        master_layout.addWidget(self._list, 1)

        detail_scroll = QScrollArea()
        detail_scroll.setWidgetResizable(True)
        detail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        detail_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        detail_scroll.setMinimumWidth(0)
        install_smooth_scroll(detail_scroll)

        detail_content = QWidget()
        detail_content.setMinimumWidth(0)
        right_layout = QVBoxLayout(detail_content)
        right_layout.setContentsMargins(20, 2, 10, 12)
        right_layout.setSpacing(12)

        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(10)

        self._detail_title = QLabel("Выберите задание")
        self._detail_title.setObjectName("sectionTitle")
        self._detail_title.setWordWrap(True)
        self._detail_title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        self._detail_status = QLabel()
        self._detail_status.setObjectName("hwStatusBadge")
        self._detail_status.hide()

        title_row.addWidget(self._detail_title, 1)
        title_row.addWidget(self._detail_status, 0, Qt.AlignmentFlag.AlignTop)

        meta_row = QHBoxLayout()
        meta_row.setContentsMargins(0, 0, 0, 0)
        meta_row.setSpacing(6)

        self._detail_subject = QLabel("—")
        self._detail_subject.setObjectName("mutedText")
        self._detail_subject.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._meta_sep = QLabel("·")
        self._meta_sep.setObjectName("mutedText")
        self._detail_deadline = QLabel("—")
        self._detail_deadline.setObjectName("mutedText")

        meta_row.addWidget(self._detail_subject, 1)
        meta_row.addWidget(self._meta_sep)
        meta_row.addWidget(self._detail_deadline)

        self._attachment_bar = QWidget()
        attachment_row = QHBoxLayout(self._attachment_bar)
        attachment_row.setContentsMargins(0, 0, 0, 0)
        attachment_row.setSpacing(8)

        self._detail_attachment = QLabel()
        self._detail_attachment.setObjectName("pillBadge")
        self._detail_attachment.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._detail_attachment.setMinimumWidth(80)

        self._preview_attachment_btn = QPushButton("Текст")
        self._preview_attachment_btn.setToolTip("Показать извлечённый текст вложения")
        self._preview_attachment_btn.clicked.connect(self._on_preview_attachment)

        self._open_attachment_btn = QPushButton("Открыть файл")
        self._open_attachment_btn.setToolTip("Скачать и открыть в программе по умолчанию")
        self._open_attachment_btn.clicked.connect(self._on_open_attachment)

        attachment_row.addWidget(self._detail_attachment, 1)
        attachment_row.addWidget(self._preview_attachment_btn)
        attachment_row.addWidget(self._open_attachment_btn)
        self._attachment_bar.hide()

        inspector_card = QFrame()
        inspector_card.setObjectName("hwInspectorCard")
        inspector_layout = QVBoxLayout(inspector_card)
        inspector_layout.setContentsMargins(14, 10, 14, 10)
        inspector_layout.setSpacing(6)

        desc_caption = QLabel("Условие задания")
        desc_caption.setObjectName("statLabel")
        self._description_view = QPlainTextEdit()
        self._description_view.setReadOnly(True)
        self._description_view.setMinimumHeight(92)
        self._description_view.setMaximumHeight(140)
        inspector_layout.addWidget(desc_caption)
        inspector_layout.addWidget(self._description_view)

        self._submission_card = QFrame()
        self._submission_card.setObjectName("hwInspectorCard")
        submission_layout = QVBoxLayout(self._submission_card)
        submission_layout.setContentsMargins(14, 10, 14, 10)
        submission_layout.setSpacing(6)
        submission_caption = QLabel("Ваша сдача")
        submission_caption.setObjectName("statLabel")
        self._submission_file = QLabel()
        self._submission_file.setObjectName("pillBadge")
        self._submission_file.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._submission_text = QLabel()
        self._submission_text.setWordWrap(True)
        self._submission_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        submission_layout.addWidget(submission_caption)
        submission_layout.addWidget(self._submission_file)
        submission_layout.addWidget(self._submission_text)
        self._submission_card.hide()

        self._feedback_card = QFrame()
        self._feedback_card.setObjectName("hwFeedbackCard")
        feedback_layout = QVBoxLayout(self._feedback_card)
        feedback_layout.setContentsMargins(14, 10, 14, 10)
        feedback_layout.setSpacing(6)

        feedback_header = QHBoxLayout()
        feedback_header.setContentsMargins(0, 0, 0, 0)
        feedback_header.setSpacing(8)
        feedback_caption = QLabel("Проверка преподавателя")
        feedback_caption.setObjectName("statLabel")
        self._detail_grade = QLabel()
        self._detail_grade.setObjectName("pillBadge")
        feedback_header.addWidget(feedback_caption)
        feedback_header.addStretch(1)
        feedback_header.addWidget(self._detail_grade)

        self._detail_teacher_comment = QLabel()
        self._detail_teacher_comment.setWordWrap(True)

        feedback_layout.addLayout(feedback_header)
        feedback_layout.addWidget(self._detail_teacher_comment)
        self._feedback_card.hide()

        self._composer_panel = QFrame()
        self._composer_panel.setObjectName("composerPanel")
        composer_layout = QVBoxLayout(self._composer_panel)
        composer_layout.setContentsMargins(14, 10, 14, 10)
        composer_layout.setSpacing(8)

        answer_header = QHBoxLayout()
        answer_header.setContentsMargins(0, 0, 0, 0)
        answer_header.setSpacing(8)
        answer_caption = QLabel("Сдать работу")
        answer_caption.setObjectName("statLabel")
        self._draft_status_label = QLabel("")
        self._draft_status_label.setObjectName("mutedText")
        self._draft_status_label.hide()
        answer_header.addWidget(answer_caption)
        answer_header.addStretch(1)
        answer_header.addWidget(self._draft_status_label)

        comment_caption = QLabel("Комментарий к работе (необязательно)")
        comment_caption.setObjectName("mutedText")
        self._comment_edit = QPlainTextEdit()
        self._comment_edit.setPlaceholderText("Если нужно — добавьте пояснение для преподавателя...")
        self._comment_edit.setMinimumHeight(64)
        self._comment_edit.setMaximumHeight(110)
        self._comment_edit.textChanged.connect(self._on_draft_edited)
        self._comment_edit.textChanged.connect(self._refresh_submit_state)

        file_row = QHBoxLayout()
        file_row.setContentsMargins(0, 0, 0, 0)
        file_row.setSpacing(10)
        self._pick_file_btn = QPushButton("Выбрать файл")
        self._pick_file_btn.clicked.connect(self._choose_file)
        self._file_label = QLabel("Файл не выбран")
        self._file_label.setObjectName("mutedText")
        self._file_label.setWordWrap(True)
        self._file_path_label = self._file_label
        file_row.addWidget(self._pick_file_btn)
        file_row.addWidget(self._file_label, 1)

        action_row = QHBoxLayout()
        action_row.setContentsMargins(0, 2, 0, 0)
        action_row.setSpacing(10)
        self._submit_btn = QPushButton("Отправить решение")
        self._submit_btn.setObjectName("primaryButton")
        self._submit_btn.clicked.connect(self._on_submit)
        action_row.addStretch(1)
        action_row.addWidget(self._submit_btn)

        composer_layout.addLayout(answer_header)
        composer_layout.addLayout(file_row)
        composer_layout.addWidget(comment_caption)
        composer_layout.addWidget(self._comment_edit)
        composer_layout.addLayout(action_row)

        right_layout.addLayout(title_row)
        right_layout.addLayout(meta_row)
        right_layout.addWidget(self._attachment_bar)
        right_layout.addWidget(inspector_card)
        right_layout.addWidget(self._submission_card)
        right_layout.addWidget(self._feedback_card)
        right_layout.addWidget(self._composer_panel)
        right_layout.addStretch(1)

        detail_scroll.setWidget(detail_content)

        splitter.addWidget(master_pane)
        splitter.addWidget(detail_scroll)
        splitter.setStretchFactor(0, 33)
        splitter.setStretchFactor(1, 67)
        splitter.setSizes([350, 720])
        return splitter

    def state(self) -> ViewState:
        return self._state

    def source_status(self) -> SourceStatus | None:
        return self._source_status

    def entries(self) -> list[HomeworkEntry]:
        return list(self._entries)

    def list_widget(self) -> QListWidget:
        return self._list

    def row_count(self) -> int:
        return self._list.count()

    def visible_count(self) -> int:
        return self._list.count()

    def selected_entry(self) -> HomeworkEntry | None:
        row = self._list.currentRow()
        if 0 <= row < len(self._filtered_entries):
            return self._filtered_entries[row]
        return None

    def set_selected_file(self, path: str) -> None:
        self._selected_file_path = path.strip()
        self._file_label.setText(self._selected_file_path or "Файл не выбран")
        self._refresh_submit_state()
        if not self._loading_draft:
            self._flush_draft()

    def set_drafts(self, drafts: dict[str, tuple[str, str]]) -> None:
        """Load saved per-assignment drafts (comment, file_path) and restore active one."""
        self._drafts = dict(drafts)
        entry = self.selected_entry()
        if entry is not None:
            self._apply_draft_to_composer(entry.assignment_id)

    def clear_draft(self, assignment_id: str) -> None:
        """Clear saved draft for an assignment (e.g. after successful submission)."""
        self._drafts.pop(assignment_id, None)
        if self._active_assignment_id == assignment_id:
            self._loading_draft = True
            try:
                self._comment_edit.clear()
                self._selected_file_path = ""
                self._file_label.setText("Файл не выбран")
                self._draft_status_label.hide()
            finally:
                self._loading_draft = False

    def set_attachment_loading(self, loading: bool) -> None:
        self._preview_attachment_btn.setEnabled(not loading)
        self._open_attachment_btn.setEnabled(not loading)
        self._preview_attachment_btn.setText("Загрузка..." if loading else "Текст")
        self._open_attachment_btn.setText("Загрузка..." if loading else "Открыть файл")

    def show_attachment_preview(self, filename: str, text: str) -> QDialog:
        """Display extracted attachment text or status in a clean read-only dialog."""
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Вложение: {filename}")
        dialog.resize(620, 440)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        title = QLabel(filename)
        title.setObjectName("sectionTitle")
        viewer = QPlainTextEdit()
        viewer.setReadOnly(True)
        viewer.setPlainText(text)
        close_btn = QPushButton("Закрыть")
        close_btn.clicked.connect(dialog.accept)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_row.addWidget(close_btn)

        layout.addWidget(title)
        layout.addWidget(viewer, 1)
        layout.addLayout(btn_row)
        dialog.open()
        return dialog

    def set_loading(self, message: str = "Загрузка домашних заданий...") -> None:
        self._state = "loading"
        self._loading_label.setText(message)
        self._refresh_btn.setEnabled(False)
        self._stack.setCurrentWidget(self._loading_page)

    def set_empty(
        self,
        message: str = "Домашних заданий пока нет.",
        *,
        source: SourceStatus | None = None,
        updated_at: str | None = None,
    ) -> None:
        self._state = "empty"
        self._entries = []
        self._filtered_entries = []
        self._list.clear()
        self._clear_details()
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
        self._entries = sorted(entries, key=_sort_key)
        self._subjects = sorted({entry.subject for entry in self._entries}, key=str.lower)
        self._subjects_lower = {s.lower() for s in self._subjects}
        self._subject_model.setStringList(self._subjects)
        self._apply_filters()
        self._stack.setCurrentWidget(self._data_page)

    def set_homeworks(
        self,
        entries: Sequence[HomeworkEntry],
        *,
        source: SourceStatus = "online",
        updated_at: str | None = None,
    ) -> None:
        self.set_entries(entries, source=source, updated_at=updated_at)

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

    def _select_filter(self, label: str) -> None:
        if self._status_filter.currentText() != label:
            self._status_filter.setCurrentText(label)

    def _on_status_filter_changed(self, current: str) -> None:
        for label, pill in self._filter_pills.items():
            pill.setProperty("active", "true" if label == current else "false")
            _repolish(pill)
        self._apply_filters()

    def _show_all_subjects(self) -> None:
        self._search_input.setFocus()
        self._subject_completer.setCompletionPrefix("")
        self._subject_completer.complete()

    def _on_subject_completed(self, _subject: str) -> None:
        self._apply_filters()

    def _apply_filters(self) -> None:
        query = self._search_input.text().strip().lower()
        status_filter = self._status_filter.currentText()
        exact_subject = query in self._subjects_lower

        scoped = [
            entry
            for entry in self._entries
            if (entry.subject.lower() == query if exact_subject else _matches_search(query, entry))
        ]
        self._update_pill_counts(scoped)
        self._filtered_entries = [
            entry for entry in scoped if _matches_status_filter(entry.status, status_filter)
        ]

        self._list.blockSignals(True)
        self._list.clear()
        for entry in self._filtered_entries:
            dot = _BUCKET_DOTS[_status_bucket(entry.status)]
            label = f"{dot}  {entry.title}\n{entry.subject} · {_deadline_caption(entry)}"
            item = QListWidgetItem(label)
            item.setToolTip(f"{entry.subject}\n{entry.title}")
            if _is_overdue(entry):
                item.setForeground(_OVERDUE_BRUSH)
            elif _status_bucket(entry.status) != "active":
                item.setForeground(_MUTED_BRUSH)
            self._list.addItem(item)
        self._list.blockSignals(False)

        if self._filtered_entries:
            self._list.setCurrentRow(0)
            self._show_entry(self._filtered_entries[0])
        else:
            self._clear_details()

    def _update_pill_counts(self, entries: Sequence[HomeworkEntry]) -> None:
        for label, pill in self._filter_pills.items():
            count = sum(1 for entry in entries if _matches_status_filter(entry.status, label))
            pill.setText(f"{label}  {count}")

    def _on_selection_changed(self, row: int) -> None:
        if 0 <= row < len(self._filtered_entries):
            self._show_entry(self._filtered_entries[row])
        else:
            self._clear_details()

    def _show_entry(self, entry: HomeworkEntry) -> None:
        if self._draft_timer.isActive():
            self._draft_timer.stop()
            self._flush_draft()

        self._active_assignment_id = entry.assignment_id
        self._detail_title.setText(entry.title)
        self._detail_subject.setText(entry.subject)
        self._detail_deadline.setText(entry.deadline)

        bucket = _status_bucket(entry.status)
        self._detail_status.setText(entry.status)
        self._detail_status.setProperty("hwStatus", bucket)
        _repolish(self._detail_status)
        self._detail_status.show()

        has_attachment = bool(entry.attachment_name)
        elided_name = self._detail_attachment.fontMetrics().elidedText(
            entry.attachment_name, Qt.TextElideMode.ElideMiddle, 280
        )
        self._detail_attachment.setText(elided_name)
        self._detail_attachment.setToolTip(entry.attachment_name)
        self._detail_attachment.setVisible(has_attachment)
        self._preview_attachment_btn.setVisible(has_attachment)
        self._preview_attachment_btn.setEnabled(has_attachment)
        self._preview_attachment_btn.setText("Текст")
        self._open_attachment_btn.setVisible(has_attachment)
        self._open_attachment_btn.setEnabled(has_attachment)
        self._open_attachment_btn.setText("Открыть файл")
        self._attachment_bar.setVisible(has_attachment)

        has_grade = bool(entry.grade.strip())
        has_comment = bool(entry.teacher_comment.strip())
        self._detail_grade.setText(entry.grade)
        self._detail_grade.setVisible(has_grade)
        self._detail_teacher_comment.setText(entry.teacher_comment)
        self._detail_teacher_comment.setVisible(has_comment)
        self._feedback_card.setVisible(has_grade or has_comment)

        self._description_view.setPlainText(entry.description)

        has_submission = bool(entry.submitted_answer.strip() or entry.submitted_filename.strip())
        self._submission_file.setText(entry.submitted_filename)
        self._submission_file.setVisible(bool(entry.submitted_filename.strip()))
        self._submission_text.setText(entry.submitted_answer)
        self._submission_text.setVisible(bool(entry.submitted_answer.strip()))
        self._submission_card.setVisible(bucket != "active" and has_submission)

        self._apply_draft_to_composer(entry.assignment_id)
        self._refresh_submit_state()
        self._composer_panel.setVisible(bucket == "active")

    def _apply_draft_to_composer(self, assignment_id: str) -> None:
        comment, file_path = self._drafts.get(assignment_id, ("", ""))
        self._loading_draft = True
        try:
            self._comment_edit.setPlainText(comment)
            self._selected_file_path = file_path
            self._file_label.setText(file_path or "Файл не выбран")
            has_draft = bool(comment.strip() or file_path.strip())
            self._draft_status_label.setText("Черновик сохранён" if has_draft else "")
            self._draft_status_label.setVisible(has_draft)
        finally:
            self._loading_draft = False
        self._refresh_submit_state()

    def _refresh_submit_state(self) -> None:
        has_content = bool(self._comment_edit.toPlainText().strip() or self._selected_file_path)
        self._submit_btn.setEnabled(self.selected_entry() is not None and has_content)

    def _on_draft_edited(self) -> None:
        if self._loading_draft or not self._active_assignment_id:
            return
        self._draft_timer.start()

    def _flush_draft(self) -> None:
        assignment_id = self._active_assignment_id
        if not assignment_id:
            return
        comment = self._comment_edit.toPlainText()
        file_path = self._selected_file_path
        has_draft = bool(comment.strip() or file_path.strip())
        if has_draft:
            self._drafts[assignment_id] = (comment, file_path)
            self._draft_status_label.setText("Черновик сохранён")
            self._draft_status_label.show()
        else:
            self._drafts.pop(assignment_id, None)
            self._draft_status_label.hide()
        self.draft_changed.emit(assignment_id, comment, file_path)

    def _on_preview_attachment(self) -> None:
        entry = self.selected_entry()
        if entry is None or not entry.attachment_name:
            return
        self.attachment_preview_requested.emit(
            entry.assignment_id,
            entry.attachment_name,
            entry.attachment_url,
        )

    def _on_open_attachment(self) -> None:
        entry = self.selected_entry()
        if entry is None or not entry.attachment_name:
            return
        self.attachment_open_requested.emit(
            entry.assignment_id,
            entry.attachment_name,
            entry.attachment_url,
        )

    def _clear_details(self) -> None:
        self._draft_timer.stop()
        self._active_assignment_id = None
        self._detail_title.setText("Выберите задание")
        self._detail_subject.setText("—")
        self._detail_deadline.setText("—")
        self._detail_status.clear()
        self._detail_status.hide()
        self._detail_attachment.clear()
        self._detail_attachment.hide()
        self._preview_attachment_btn.hide()
        self._open_attachment_btn.hide()
        self._attachment_bar.hide()
        self._detail_grade.clear()
        self._detail_teacher_comment.clear()
        self._feedback_card.hide()
        self._submission_card.hide()
        self._description_view.clear()
        self._loading_draft = True
        try:
            self._comment_edit.clear()
            self._selected_file_path = ""
            self._file_label.setText("Файл не выбран")
            self._draft_status_label.hide()
        finally:
            self._loading_draft = False
        self._submit_btn.setEnabled(False)
        self._composer_panel.show()

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Выберите файл решения")
        if path:
            self.set_selected_file(path)

    def _on_submit(self) -> None:
        entry = self.selected_entry()
        if entry is None:
            return

        comment = self._comment_edit.toPlainText().strip()
        if not comment and not self._selected_file_path:
            return

        allow_overwrite = False
        if entry.has_existing_submission:
            answer = QMessageBox.question(
                self,
                "Переотправка решения",
                "У этого задания уже есть отправленное решение. Заменить его (mark=1)?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            allow_overwrite = True

        self.submit_requested.emit(
            entry.assignment_id,
            comment,
            self._selected_file_path,
            allow_overwrite,
        )

    _on_submit_clicked = _on_submit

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

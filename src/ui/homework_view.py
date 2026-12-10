"""Homework master-detail workspace with filtering, uniqueness check, and submit guard."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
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
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.uniqueness import highest_similarity

ViewState = Literal["loading", "empty", "error", "data"]
SourceStatus = Literal["online", "cache", "offline"]

_STATUS_FILTERS = ("Все", "Активные", "Сдано", "Проверено")
_STATUS_GROUPS: dict[str, set[str]] = {
    "Активные": {"активные", "активное", "активно", "новое", "не сдано", "active", "new", "draft", "pending", "open"},
    "Сдано": {"сдано", "на проверке", "отправлено", "submitted", "uploaded", "sent"},
    "Проверено": {"проверено", "оценено", "зачтено", "checked", "graded", "approved", "done"},
}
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
    has_existing_submission: bool = False
    grade: str = ""
    teacher_comment: str = ""


def _matches_status_filter(status: str, filter_label: str) -> bool:
    if filter_label == "Все":
        return True
    normalized = status.strip().lower()
    group = _STATUS_GROUPS.get(filter_label)
    if group and normalized in group:
        return True
    return filter_label.lower() in normalized


class HomeworkView(QWidget):
    """Master-detail homework workspace with scrollable detail pane and clean 2-line list."""

    refresh_requested = Signal()
    submit_requested = Signal(str, str, str, bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state: ViewState = "empty"
        self._source_status: SourceStatus | None = None
        self._entries: list[HomeworkEntry] = []
        self._filtered_entries: list[HomeworkEntry] = []
        self._peer_texts: list[str] = []
        self._selected_file_path: str = ""

        self._title_label = QLabel("Домашние задания")
        self._title_label.setObjectName("pageTitle")

        self._source_badge = QLabel()
        self._source_badge.setObjectName("sourceBadge")
        self._source_badge.hide()

        self._updated_label = QLabel()
        self._updated_label.setObjectName("mutedText")
        self._updated_label.hide()

        self._refresh_btn = QPushButton("Обновить")
        self._refresh_btn.clicked.connect(self.refresh_requested.emit)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(10)
        header.addWidget(self._title_label)
        header.addWidget(self._source_badge)
        header.addWidget(self._updated_label)
        header.addStretch(1)
        header.addWidget(self._refresh_btn)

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
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        layout.addLayout(header)
        layout.addWidget(self._stack, 1)

        self.set_empty()

    def _build_workspace(self) -> QSplitter:
        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_pane = QWidget()
        left_pane.setMinimumWidth(300)
        left_layout = QVBoxLayout(left_pane)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(10)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Поиск по предмету или названию...")
        self._search_input.setClearButtonEnabled(True)
        self._search_input.textChanged.connect(self._apply_filters)

        self._status_filter = QComboBox()
        self._status_filter.addItems(list(_STATUS_FILTERS))
        self._status_filter.currentTextChanged.connect(self._apply_filters)

        filter_row.addWidget(self._search_input, 1)
        filter_row.addWidget(self._status_filter)

        self._list = QListWidget()
        self._list.setObjectName("hwList")
        self._list.setWordWrap(True)
        self._list.currentRowChanged.connect(self._on_selection_changed)

        left_layout.addLayout(filter_row)
        left_layout.addWidget(self._list, 1)

        right_pane = QFrame()
        right_pane.setObjectName("statePanel")
        right_outer = QVBoxLayout(right_pane)
        right_outer.setContentsMargins(0, 0, 0, 0)

        detail_scroll = QScrollArea()
        detail_scroll.setWidgetResizable(True)
        detail_scroll.setFrameShape(QFrame.Shape.NoFrame)

        detail_content = QWidget()
        right_layout = QVBoxLayout(detail_content)
        right_layout.setContentsMargins(20, 18, 20, 18)
        right_layout.setSpacing(12)

        self._detail_title = QLabel("Выберите задание")
        self._detail_title.setObjectName("pageTitle")
        self._detail_title.setWordWrap(True)

        meta_form = QFormLayout()
        meta_form.setContentsMargins(0, 0, 0, 0)
        meta_form.setSpacing(6)
        self._detail_subject = QLabel("—")
        self._detail_deadline = QLabel("—")
        self._detail_status = QLabel("—")
        self._detail_attachment = QLabel("Нет вложения")
        self._detail_grade = QLabel("—")
        self._detail_teacher_comment = QLabel("—")
        self._detail_teacher_comment.setWordWrap(True)
        meta_form.addRow("Предмет:", self._detail_subject)
        meta_form.addRow("Срок:", self._detail_deadline)
        meta_form.addRow("Статус:", self._detail_status)
        meta_form.addRow("Вложение:", self._detail_attachment)
        meta_form.addRow("Оценка:", self._detail_grade)
        meta_form.addRow("Комментарий:", self._detail_teacher_comment)

        desc_caption = QLabel("Условие задания")
        desc_caption.setObjectName("sectionTitle")
        self._description_view = QPlainTextEdit()
        self._description_view.setReadOnly(True)
        self._description_view.setMinimumHeight(88)
        self._description_view.setMaximumHeight(130)

        answer_caption = QLabel("Ваш ответ / комментарий")
        answer_caption.setObjectName("sectionTitle")
        self._comment_edit = QPlainTextEdit()
        self._comment_edit.setPlaceholderText("Введите комментарий или текст решения...")
        self._comment_edit.setMinimumHeight(96)

        file_row = QHBoxLayout()
        file_row.setSpacing(10)
        self._pick_file_btn = QPushButton("Прикрепить файл")
        self._pick_file_btn.clicked.connect(self._choose_file)
        self._file_path_label = QLabel("Файл не выбран")
        self._file_path_label.setObjectName("mutedText")
        self._file_path_label.setWordWrap(True)
        file_row.addWidget(self._pick_file_btn)
        file_row.addWidget(self._file_path_label, 1)

        self._uniqueness_label = QLabel("")
        self._uniqueness_label.setObjectName("mutedText")
        self._uniqueness_label.setWordWrap(True)

        action_row = QHBoxLayout()
        action_row.setSpacing(10)
        self._check_uniqueness_btn = QPushButton("Проверить уникальность")
        self._check_uniqueness_btn.clicked.connect(self._check_uniqueness)
        self._submit_btn = QPushButton("Отправить решение")
        self._submit_btn.setObjectName("primaryButton")
        self._submit_btn.clicked.connect(self._on_submit_clicked)
        action_row.addWidget(self._check_uniqueness_btn)
        action_row.addStretch(1)
        action_row.addWidget(self._submit_btn)

        right_layout.addWidget(self._detail_title)
        right_layout.addLayout(meta_form)
        right_layout.addWidget(desc_caption)
        right_layout.addWidget(self._description_view)
        right_layout.addWidget(answer_caption)
        right_layout.addWidget(self._comment_edit)
        right_layout.addLayout(file_row)
        right_layout.addWidget(self._uniqueness_label)
        right_layout.addLayout(action_row)
        right_layout.addStretch(1)

        detail_scroll.setWidget(detail_content)
        right_outer.addWidget(detail_scroll)

        splitter.addWidget(left_pane)
        splitter.addWidget(right_pane)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([380, 580])
        return splitter

    def state(self) -> ViewState:
        return self._state

    def source_status(self) -> SourceStatus | None:
        return self._source_status

    def list_widget(self) -> QListWidget:
        return self._list

    def row_count(self) -> int:
        return self._list.count()

    def selected_entry(self) -> HomeworkEntry | None:
        row = self._list.currentRow()
        if 0 <= row < len(self._filtered_entries):
            return self._filtered_entries[row]
        return None

    def set_selected_file(self, path: str) -> None:
        self._selected_file_path = path.strip()
        self._file_path_label.setText(self._selected_file_path or "Файл не выбран")

    def set_peer_texts(self, texts: Sequence[str]) -> None:
        self._peer_texts = [t for t in texts if t.strip()]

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
        peer_texts: Sequence[str] | None = None,
    ) -> None:
        self._refresh_btn.setEnabled(True)
        self.set_source_status(source, updated_at)
        if peer_texts is not None:
            self.set_peer_texts(peer_texts)

        if not entries:
            self.set_empty(source=source, updated_at=updated_at)
            return

        self._state = "data"
        self._entries = list(entries)
        self._apply_filters()
        self._stack.setCurrentWidget(self._data_page)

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

    def _apply_filters(self) -> None:
        query = self._search_input.text().strip().lower()
        status_filter = self._status_filter.currentText()

        self._filtered_entries = [
            entry
            for entry in self._entries
            if _matches_status_filter(entry.status, status_filter)
            and (not query or query in entry.subject.lower() or query in entry.title.lower())
        ]

        self._list.blockSignals(True)
        self._list.clear()
        for entry in self._filtered_entries:
            label = f"{entry.title}\n{entry.subject} · {entry.deadline} · {entry.status}"
            item = QListWidgetItem(label)
            self._list.addItem(item)
        self._list.blockSignals(False)

        if self._filtered_entries:
            self._list.setCurrentRow(0)
            self._show_entry(self._filtered_entries[0])
        else:
            self._clear_details()

    def _on_selection_changed(self, row: int) -> None:
        if 0 <= row < len(self._filtered_entries):
            self._show_entry(self._filtered_entries[row])
        else:
            self._clear_details()

    def _show_entry(self, entry: HomeworkEntry) -> None:
        self._detail_title.setText(entry.title)
        self._detail_subject.setText(entry.subject)
        self._detail_deadline.setText(entry.deadline)
        self._detail_status.setText(entry.status)
        self._detail_attachment.setText(entry.attachment_name or "Нет вложения")
        self._detail_grade.setText(entry.grade or "—")
        self._detail_teacher_comment.setText(entry.teacher_comment or "—")
        self._description_view.setPlainText(entry.description)
        self._uniqueness_label.setText("")
        self._check_uniqueness_btn.setEnabled(True)
        self._submit_btn.setEnabled(True)

    def _clear_details(self) -> None:
        self._detail_title.setText("Выберите задание")
        self._detail_subject.setText("—")
        self._detail_deadline.setText("—")
        self._detail_status.setText("—")
        self._detail_attachment.setText("Нет вложения")
        self._detail_grade.setText("—")
        self._detail_teacher_comment.setText("—")
        self._description_view.clear()
        self._comment_edit.clear()
        self.set_selected_file("")
        self._uniqueness_label.setText("")
        self._check_uniqueness_btn.setEnabled(False)
        self._submit_btn.setEnabled(False)

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Выберите файл решения")
        if path:
            self.set_selected_file(path)

    def _check_uniqueness(self) -> None:
        text = self._comment_edit.toPlainText().strip()
        if not text:
            self._uniqueness_label.setText("Введите текст решения для проверки уникальности.")
            return

        if not self._peer_texts:
            self._uniqueness_label.setText("Локальная проверка: совпадений не найдено (100% уникально).")
            return

        score, _ = highest_similarity(text, self._peer_texts)
        uniqueness_pct = max(0, round((1.0 - score) * 100))
        self._uniqueness_label.setText(
            f"Уникальность: {uniqueness_pct}% (макс. совпадение {round(score * 100)}%)."
        )

    def _on_submit_clicked(self) -> None:
        entry = self.selected_entry()
        if entry is None:
            return

        comment = self._comment_edit.toPlainText().strip()
        if not comment and not self._selected_file_path:
            self._uniqueness_label.setText("Добавьте текст ответа или прикрепите файл перед отправкой.")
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

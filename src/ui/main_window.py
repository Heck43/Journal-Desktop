"""Main application window with Linear Precision Dark rail, top bar, and command palette."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QKeyEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from ui.login_dialog import AuthMode, LoginDialog
from ui.motion import StackFadeTransition
from ui.schedule_view import ScheduleView

try:
    from ui.progress_view import ProgressView as _ImportedProgressView
except ImportError:
    _ImportedProgressView = None

try:
    from ui.homework_view import HomeworkView as _ImportedHomeworkView
except ImportError:
    _ImportedHomeworkView = None


_SECTIONS: tuple[tuple[str, str, str], ...] = (
    ("Расписание", "G S", "ITTOP  /  Расписание"),
    ("Оценки", "G P", "ITTOP  /  Оценки"),
    ("Домашние задания", "G H", "ITTOP  /  Домашние задания"),
)


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


def _initials_from_title(title: str) -> str:
    cleaned = title.strip()
    if not cleaned or cleaned.lower() == "не авторизован":
        return "?"
    if cleaned.upper().startswith("[DEMO]"):
        return "DM"
    parts = [
        "".join(ch for ch in part if ch.isalnum())
        for part in cleaned.replace("-", " ").split()
    ]
    parts = [part for part in parts if part]
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    if parts:
        return parts[0][:2].upper()
    return "?"


class CommandPaletteDialog(QDialog):
    """Lightweight keyboard-first command palette modal (Ctrl+K)."""

    def __init__(
        self,
        actions: list[tuple[str, str, Callable[[], None]]],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("cmdPalette")
        self.setWindowTitle("Палитра команд")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(True)
        self.setFixedWidth(440)

        self._actions = actions
        self._filtered: list[tuple[str, str, Callable[[], None]]] = []

        self._search = QLineEdit()
        self._search.setPlaceholderText("Перейти к разделу или действию…")
        self._search.textChanged.connect(self._apply_filter)
        self._search.installEventFilter(self)

        self._list = QListWidget()
        self._list.setObjectName("cmdPaletteList")
        self._list.itemActivated.connect(self._execute_current)
        self._list.itemClicked.connect(self._execute_current)

        hint = QLabel("↑↓ Выбор · Enter Выполнить · Esc Закрыть")
        hint.setObjectName("mutedText")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 10)
        layout.setSpacing(8)
        layout.addWidget(self._search)
        layout.addWidget(self._list, 1)
        layout.addWidget(hint)

        self._apply_filter("")
        self._search.setFocus()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self._search and event.type() == QEvent.Type.KeyPress:
            assert isinstance(event, QKeyEvent)
            key = event.key()
            if key == Qt.Key.Key_Down:
                self._move_selection(1)
                return True
            if key == Qt.Key.Key_Up:
                self._move_selection(-1)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._execute_current()
                return True
            if key == Qt.Key.Key_Escape:
                self.reject()
                return True
        return super().eventFilter(watched, event)

    def _apply_filter(self, query: str) -> None:
        needle = query.strip().lower()
        self._list.clear()
        self._filtered = [
            action
            for action in self._actions
            if not needle or needle in action[0].lower() or needle in action[1].lower()
        ]
        for label, shortcut, _ in self._filtered:
            text = f"{label}    {shortcut}" if shortcut else label
            self._list.addItem(QListWidgetItem(text))
        if self._filtered:
            self._list.setCurrentRow(0)

    def _move_selection(self, delta: int) -> None:
        count = self._list.count()
        if count == 0:
            return
        next_row = (self._list.currentRow() + delta) % count
        self._list.setCurrentRow(next_row)

    def _execute_current(self, *_args: object) -> None:
        row = self._list.currentRow()
        if 0 <= row < len(self._filtered):
            callback = self._filtered[row][2]
            self.accept()
            callback()


class MainWindow(QMainWindow):
    """Primary desktop window hosting the Linear Precision Dark rail, top bar, and views."""

    login_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Journal Desktop")
        target_w, target_h = 1320, 840
        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            target_w = min(target_w, max(960, avail.width() - 80))
            target_h = min(target_h, max(640, avail.height() - 80))
        self.resize(target_w, target_h)
        self.setMinimumSize(900, 600)

        self._nav_rail = self._build_nav_rail()
        self._top_bar = self._build_top_bar()

        self._schedule_view = ScheduleView()
        self._progress_view: Any = (
            _ImportedProgressView()
            if _ImportedProgressView is not None
            else self._build_placeholder(
                "Оценки",
                "Раздел ещё не подключён к сервису оценок.",
            )
        )
        self._homework_view: Any = (
            _ImportedHomeworkView()
            if _ImportedHomeworkView is not None
            else self._build_placeholder(
                "Домашние задания",
                "Раздел ещё не подключён к сервису домашних заданий.",
            )
        )

        self._stack = QStackedWidget()
        self._stack.addWidget(self._schedule_view)
        self._stack.addWidget(self._progress_view)
        self._stack.addWidget(self._homework_view)
        self._stack_transition = StackFadeTransition(self._stack, duration_ms=170)

        workspace = QWidget()
        workspace_layout = QVBoxLayout(workspace)
        workspace_layout.setContentsMargins(0, 0, 0, 0)
        workspace_layout.setSpacing(0)
        workspace_layout.addWidget(self._top_bar)
        workspace_layout.addWidget(self._stack, 1)

        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(self._nav_rail)
        root_layout.addWidget(workspace, 1)
        self.setCentralWidget(root)

        self._status_bar = QStatusBar()
        self._status_bar.setObjectName("statusBar")
        self._status_bar.showMessage("Готов к работе")
        shortcut_hint = QLabel("Ctrl+K Палитра · Alt+1–3 Разделы · F5 Обновить")
        shortcut_hint.setObjectName("mutedText")
        self._status_bar.addPermanentWidget(shortcut_hint)
        self.setStatusBar(self._status_bar)

        self._shortcuts = self._bind_shortcuts()
        self.select_section(0)

    def _build_nav_rail(self) -> QWidget:
        rail = QWidget()
        rail.setObjectName("navRail")
        rail.setFixedWidth(232)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(2, 0, 2, 0)
        brand_row.setSpacing(8)
        brand_dot = QLabel()
        brand_dot.setObjectName("brandDot")
        brand_title = QLabel("ITTOP Journal")
        brand_title.setObjectName("brandTitle")
        brand_row.addWidget(brand_dot)
        brand_row.addWidget(brand_title)
        brand_row.addStretch(1)

        self._cmd_trigger = QPushButton("Перейти…        Ctrl+K")
        self._cmd_trigger.setObjectName("cmdTrigger")
        self._cmd_trigger.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cmd_trigger.clicked.connect(self.open_command_palette)

        self._nav_buttons: list[QPushButton] = []
        nav_group = QVBoxLayout()
        nav_group.setContentsMargins(0, 0, 0, 0)
        nav_group.setSpacing(4)
        for index, (title, hint, _) in enumerate(_SECTIONS):
            btn = QPushButton(f"{title}   {hint}")
            btn.setObjectName("navItem")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setProperty("active", "false")
            btn.clicked.connect(lambda _checked=False, idx=index: self.select_section(idx))
            self._nav_buttons.append(btn)
            nav_group.addWidget(btn)

        self._account_dock = QFrame()
        self._account_dock.setObjectName("accountDock")
        dock_layout = QVBoxLayout(self._account_dock)
        dock_layout.setContentsMargins(10, 10, 10, 10)
        dock_layout.setSpacing(8)

        identity_row = QHBoxLayout()
        identity_row.setContentsMargins(0, 0, 0, 0)
        identity_row.setSpacing(8)

        self._avatar_badge = QLabel("?")
        self._avatar_badge.setObjectName("avatarBadge")
        self._avatar_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

        profile_text = QVBoxLayout()
        profile_text.setContentsMargins(0, 0, 0, 0)
        profile_text.setSpacing(1)
        self._profile_title = QLabel("Не авторизован")
        self._profile_title.setObjectName("profileTitle")
        self._profile_title.setWordWrap(True)
        self._profile_subtitle = QLabel("Войдите или выберите демо")
        self._profile_subtitle.setObjectName("mutedText")
        self._profile_subtitle.setWordWrap(True)
        profile_text.addWidget(self._profile_title)
        profile_text.addWidget(self._profile_subtitle)

        identity_row.addWidget(self._avatar_badge, 0, Qt.AlignmentFlag.AlignTop)
        identity_row.addLayout(profile_text, 1)

        self._auth_btn = QPushButton("Войти / Разблокировать")
        self._auth_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._auth_btn.clicked.connect(self.login_requested.emit)

        dock_layout.addLayout(identity_row)
        dock_layout.addWidget(self._auth_btn)

        layout = QVBoxLayout(rail)
        layout.setContentsMargins(12, 14, 12, 12)
        layout.setSpacing(12)
        layout.addLayout(brand_row)
        layout.addWidget(self._cmd_trigger)
        layout.addLayout(nav_group)
        layout.addStretch(1)
        layout.addWidget(self._account_dock)
        return rail

    def _build_top_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("topBar")
        bar.setFixedHeight(46)

        self._breadcrumb_label = QLabel(_SECTIONS[0][2])
        self._breadcrumb_label.setObjectName("breadcrumbLabel")

        self._refresh_btn = QPushButton("Обновить  F5")
        self._refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh_btn.clicked.connect(self._refresh_active_view)

        layout = QHBoxLayout(bar)
        layout.setContentsMargins(18, 0, 18, 0)
        layout.setSpacing(12)
        layout.addWidget(self._breadcrumb_label)
        layout.addStretch(1)
        layout.addWidget(self._refresh_btn)
        return bar

    def _bind_shortcuts(self) -> list[QShortcut]:
        bindings: list[tuple[str, Callable[[], None]]] = [
            ("Ctrl+K", self.open_command_palette),
            ("Alt+1", lambda: self.select_section(0)),
            ("Alt+2", lambda: self.select_section(1)),
            ("Alt+3", lambda: self.select_section(2)),
            ("F5", self._refresh_active_view),
        ]
        shortcuts: list[QShortcut] = []
        for sequence, callback in bindings:
            sc = QShortcut(QKeySequence(sequence), self)
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            sc.activated.connect(callback)
            shortcuts.append(sc)
        return shortcuts

    def open_command_palette(self) -> None:
        actions: list[tuple[str, str, Callable[[], None]]] = [
            ("Перейти: Расписание", "Alt+1", lambda: self.select_section(0)),
            ("Перейти: Оценки", "Alt+2", lambda: self.select_section(1)),
            ("Перейти: Домашние задания", "Alt+3", lambda: self.select_section(2)),
            ("Обновить текущий раздел", "F5", self._refresh_active_view),
            ("Войти / Разблокировать аккаунт", "", self.login_requested.emit),
        ]
        dialog = CommandPaletteDialog(actions, self)
        dialog.exec()

    def _refresh_active_view(self) -> None:
        active_widget = self._stack.currentWidget()
        refresh_signal = getattr(active_widget, "refresh_requested", None)
        if refresh_signal is not None:
            refresh_signal.emit()

    def schedule_view(self) -> ScheduleView:
        return self._schedule_view

    def progress_view(self) -> Any:
        return self._progress_view

    def homework_view(self) -> Any:
        return self._homework_view

    def set_profile_status(self, title: str, subtitle: str = "") -> None:
        self._avatar_badge.setText(_initials_from_title(title))
        self._profile_title.setText(title)
        self._profile_subtitle.setText(subtitle)
        self._profile_subtitle.setVisible(bool(subtitle))

    def current_section_index(self) -> int:
        return self._stack.currentIndex()

    def select_section(self, index: int) -> None:
        if not (0 <= index < self._stack.count()):
            return
        self._stack_transition.transition_to_index(index)
        self._breadcrumb_label.setText(_SECTIONS[index][2])
        for idx, btn in enumerate(self._nav_buttons):
            btn.setProperty("active", "true" if idx == index else "false")
            _repolish(btn)

    def create_login_dialog(
        self, mode: AuthMode = "unlock", *, vault_exists: bool = True
    ) -> LoginDialog:
        return LoginDialog(self, mode=mode, vault_exists=vault_exists)

    def _build_placeholder(self, title: str, description: str) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        title_label = QLabel(title)
        title_label.setObjectName("pageTitle")

        panel = QFrame()
        panel.setObjectName("statePanel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(24, 24, 24, 24)
        desc_label = QLabel(description)
        desc_label.setObjectName("mutedText")
        desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc_label.setWordWrap(True)
        panel_layout.addStretch(1)
        panel_layout.addWidget(desc_label)
        panel_layout.addStretch(1)

        layout.addWidget(title_label)
        layout.addWidget(panel, 1)
        return page

"""Main application window with collapsible Journal sidebar, white top bar, and views."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QKeyEvent, QKeySequence, QPainter, QPen, QPixmap, QShortcut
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

from ui.dashboard_view import DashboardView
from ui.login_dialog import AuthMode, LoginDialog
from ui.motion import StackFadeTransition
from ui.schedule_view import ScheduleView
from ui.theme import apply_pointing_cursors

try:
    from ui.progress_view import ProgressView as _ImportedProgressView
except ImportError:
    _ImportedProgressView = None

try:
    from ui.homework_view import HomeworkView as _ImportedHomeworkView
except ImportError:
    _ImportedHomeworkView = None


_SECTIONS: tuple[tuple[str, str, str, str], ...] = (
    ("Главная", "Alt+1", "Journal  /  Главная", "home"),
    ("Расписание", "Alt+2", "Journal  /  Расписание", "calendar"),
    ("Оценки", "Alt+3", "Journal  /  Оценки", "grades"),
    ("Домашние задания", "Alt+4", "Journal  /  Домашние задания", "homework"),
)

_RAIL_COLLAPSED_W = 68
_RAIL_EXPANDED_W = 224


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


def _make_nav_icon(kind: str) -> QIcon:
    """Draw a crisp 18x18 monochrome icon for the dark sidebar."""
    pix = QPixmap(18, 18)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor("#E2ECF2"), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    if kind == "home":
        # Bar chart / dashboard icon
        painter.drawRect(QRectF(2.5, 9.5, 3, 6))
        painter.drawRect(QRectF(7.5, 4.5, 3, 11))
        painter.drawRect(QRectF(12.5, 7.0, 3, 8.5))
    elif kind == "calendar":
        painter.drawRoundedRect(QRectF(2.5, 3.5, 13, 12), 2, 2)
        painter.drawLine(QPointF(2.5, 7.5), QPointF(15.5, 7.5))
        painter.drawLine(QPointF(6.0, 2.0), QPointF(6.0, 4.5))
        painter.drawLine(QPointF(12.0, 2.0), QPointF(12.0, 4.5))
    elif kind == "grades":
        painter.drawRoundedRect(QRectF(2.5, 2.5, 13, 13), 2, 2)
        painter.drawLine(QPointF(5.5, 11.5), QPointF(8.0, 8.5))
        painter.drawLine(QPointF(8.0, 8.5), QPointF(10.5, 10.0))
        painter.drawLine(QPointF(10.5, 10.0), QPointF(13.0, 6.0))
    elif kind == "account":
        painter.drawEllipse(QRectF(6.0, 2.5, 6.0, 6.0))
        painter.drawArc(QRectF(3.0, 10.0, 12.0, 9.0), 0, 180 * 16)
    else:
        # Homework document icon
        painter.drawRoundedRect(QRectF(3.5, 2.0, 11, 14), 2, 2)
        painter.drawLine(QPointF(6.0, 6.0), QPointF(12.0, 6.0))
        painter.drawLine(QPointF(6.0, 9.5), QPointF(12.0, 9.5))
        painter.drawLine(QPointF(6.0, 13.0), QPointF(9.5, 13.0))

    painter.end()
    return QIcon(pix)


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
    """Primary desktop window hosting the collapsible Journal rail, white top bar, and views."""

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

        self._rail_expanded = False
        self._nav_rail = self._build_nav_rail()
        self._top_bar = self._build_top_bar()

        self._dashboard_view = DashboardView()
        self._dashboard_view.navigate_requested.connect(self.select_section)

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
        self._stack.addWidget(self._dashboard_view)
        self._stack.addWidget(self._schedule_view)
        self._stack.addWidget(self._progress_view)
        self._stack.addWidget(self._homework_view)
        self._stack_transition = StackFadeTransition(self._stack, duration_ms=170)

        for view in (
            self._dashboard_view,
            self._schedule_view,
            self._progress_view,
            self._homework_view,
        ):
            refresh_btn = getattr(view, "_refresh_btn", None)
            if refresh_btn is not None:
                refresh_btn.hide()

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
        shortcut_hint = QLabel("Ctrl+K Палитра · Alt+1–4 Разделы · F5 Обновить")
        shortcut_hint.setObjectName("mutedText")
        self._status_bar.addPermanentWidget(shortcut_hint)
        self.setStatusBar(self._status_bar)

        self._shortcuts = self._bind_shortcuts()
        self._apply_rail_state()
        apply_pointing_cursors(self)
        self.select_section(0)

    def _build_nav_rail(self) -> QWidget:
        rail = QWidget()
        rail.setObjectName("navRail")
        rail.setFixedWidth(_RAIL_COLLAPSED_W)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(2, 0, 2, 0)
        brand_row.setSpacing(8)
        self._brand_title = QLabel("Journal")
        self._brand_title.setObjectName("brandTitle")
        self._rail_toggle_btn = QPushButton("›")
        self._rail_toggle_btn.setObjectName("railToggleBtn")
        self._rail_toggle_btn.setAccessibleName("Переключить боковое меню")
        self._rail_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rail_toggle_btn.setToolTip("Развернуть / свернуть меню")
        self._rail_toggle_btn.clicked.connect(self._toggle_rail)

        brand_row.addWidget(self._brand_title)
        brand_row.addStretch(1)
        brand_row.addWidget(self._rail_toggle_btn)

        self._cmd_trigger = QPushButton("Перейти…   Ctrl+K")
        self._cmd_trigger.setObjectName("cmdTrigger")
        self._cmd_trigger.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cmd_trigger.clicked.connect(self.open_command_palette)

        self._nav_buttons: list[QPushButton] = []
        nav_group = QVBoxLayout()
        nav_group.setContentsMargins(0, 0, 0, 0)
        nav_group.setSpacing(6)
        for index, (title, _hint, _crumb, icon_kind) in enumerate(_SECTIONS):
            btn = QPushButton(title)
            btn.setObjectName("navItem")
            btn.setIcon(_make_nav_icon(icon_kind))
            btn.setIconSize(QSize(18, 18))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(title)
            btn.setProperty("active", "false")
            btn.clicked.connect(lambda _checked=False, idx=index: self.select_section(idx))
            self._nav_buttons.append(btn)
            nav_group.addWidget(btn)

        self._hw_badge = QLabel(self._nav_buttons[3])
        self._hw_badge.setObjectName("navBadge")
        self._hw_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hw_badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._hw_badge.hide()

        self._rail_auth_btn = QPushButton("Аккаунт")
        self._rail_auth_btn.setObjectName("navItem")
        self._rail_auth_btn.setAccessibleName("Войти или разблокировать аккаунт")
        self._rail_auth_btn.setIcon(_make_nav_icon("account"))
        self._rail_auth_btn.setIconSize(QSize(18, 18))
        self._rail_auth_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._rail_auth_btn.setToolTip("Войти / Разблокировать аккаунт")
        self._rail_auth_btn.clicked.connect(self.login_requested.emit)

        layout = QVBoxLayout(rail)
        layout.setContentsMargins(10, 12, 10, 12)
        layout.setSpacing(12)
        layout.addLayout(brand_row)
        layout.addWidget(self._cmd_trigger)
        layout.addLayout(nav_group)
        layout.addStretch(1)
        layout.addWidget(self._rail_auth_btn)
        return rail

    def _toggle_rail(self) -> None:
        self._rail_expanded = not self._rail_expanded
        self._apply_rail_state()

    def _apply_rail_state(self) -> None:
        if self._rail_expanded:
            self._nav_rail.setFixedWidth(_RAIL_EXPANDED_W)
            self._brand_title.show()
            self._cmd_trigger.show()
            self._rail_toggle_btn.setText("‹")
            self._rail_auth_btn.setText("  Войти / Аккаунт")
            for idx, btn in enumerate(self._nav_buttons):
                btn.setText(f"  {_SECTIONS[idx][0]}")
        else:
            self._nav_rail.setFixedWidth(_RAIL_COLLAPSED_W)
            self._brand_title.hide()
            self._cmd_trigger.hide()
            self._rail_toggle_btn.setText("›")
            self._rail_auth_btn.setText("")
            for btn in self._nav_buttons:
                btn.setText("")
        self._position_hw_badge()

    def _position_hw_badge(self) -> None:
        if self._hw_badge.isHidden():
            return
        self._hw_badge.adjustSize()
        btn = self._nav_buttons[3]
        bw = max(18, self._hw_badge.sizeHint().width())
        bh = max(16, self._hw_badge.sizeHint().height())
        self._hw_badge.resize(bw, bh)
        btn_w = (_RAIL_EXPANDED_W - 20) if self._rail_expanded else (_RAIL_COLLAPSED_W - 20)
        btn_h = max(36, btn.height())
        if self._rail_expanded:
            self._hw_badge.move(btn_w - bw - 8, (btn_h - bh) // 2)
        else:
            self._hw_badge.move(btn_w - bw - 2, 2)
        self._hw_badge.raise_()

    def _build_top_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("topBar")
        bar.setFixedHeight(52)

        self._breadcrumb_label = QLabel(_SECTIONS[0][2])
        self._breadcrumb_label.setObjectName("breadcrumbLabel")

        self._refresh_btn = QPushButton("Обновить  F5")
        self._refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh_btn.clicked.connect(self._refresh_active_view)

        self._avatar_badge = QLabel("?")
        self._avatar_badge.setObjectName("avatarBadge")
        self._avatar_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

        profile_text = QVBoxLayout()
        profile_text.setContentsMargins(0, 0, 0, 0)
        profile_text.setSpacing(0)
        self._profile_title = QLabel("Не авторизован")
        self._profile_title.setObjectName("profileTitle")
        self._profile_subtitle = QLabel("Войдите или выберите демо")
        self._profile_subtitle.setObjectName("mutedText")
        profile_text.addWidget(self._profile_title)
        profile_text.addWidget(self._profile_subtitle)

        self._auth_btn = QPushButton("Войти")
        self._auth_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._auth_btn.clicked.connect(self.login_requested.emit)

        layout = QHBoxLayout(bar)
        layout.setContentsMargins(18, 0, 18, 0)
        layout.setSpacing(12)
        layout.addWidget(self._breadcrumb_label)
        layout.addStretch(1)
        layout.addWidget(self._refresh_btn)
        layout.addWidget(self._avatar_badge)
        layout.addLayout(profile_text)
        layout.addWidget(self._auth_btn)
        return bar

    def _bind_shortcuts(self) -> list[QShortcut]:
        bindings: list[tuple[str, Callable[[], None]]] = [
            ("Ctrl+K", self.open_command_palette),
            ("Alt+1", lambda: self.select_section(0)),
            ("Alt+2", lambda: self.select_section(1)),
            ("Alt+3", lambda: self.select_section(2)),
            ("Alt+4", lambda: self.select_section(3)),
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
            ("Перейти: Главная", "Alt+1", lambda: self.select_section(0)),
            ("Перейти: Расписание", "Alt+2", lambda: self.select_section(1)),
            ("Перейти: Оценки", "Alt+3", lambda: self.select_section(2)),
            ("Перейти: Домашние задания", "Alt+4", lambda: self.select_section(3)),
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

    def dashboard_view(self) -> DashboardView:
        return self._dashboard_view

    def schedule_view(self) -> ScheduleView:
        return self._schedule_view

    def progress_view(self) -> Any:
        return self._progress_view

    def homework_view(self) -> Any:
        return self._homework_view

    def set_homework_badge(self, count: int) -> None:
        if count > 0:
            self._hw_badge.setText(str(count))
            self._hw_badge.show()
            self._position_hw_badge()
        else:
            self._hw_badge.hide()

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

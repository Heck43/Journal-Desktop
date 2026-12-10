"""Main application window with sidebar navigation and stacked views."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from ui.login_dialog import AuthMode, LoginDialog
from ui.schedule_view import ScheduleView
from ui.theme import DARK_THEME, LIGHT_THEME, apply_theme

try:
    from ui.progress_view import ProgressView as _ImportedProgressView
except ImportError:
    _ImportedProgressView = None

try:
    from ui.homework_view import HomeworkView as _ImportedHomeworkView
except ImportError:
    _ImportedHomeworkView = None


class MainWindow(QMainWindow):
    """Primary desktop window hosting navigation and content views."""

    login_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Journal Desktop")
        self.resize(1040, 680)
        self.setMinimumSize(780, 520)

        self._sidebar = QWidget()
        self._sidebar.setObjectName("sidebar")
        self._sidebar.setFixedWidth(220)

        app_title = QLabel("Journal Desktop")
        app_title.setObjectName("appTitle")

        self._profile_card = QFrame()
        self._profile_card.setObjectName("profileCard")
        self._profile_title = QLabel("Не авторизован")
        self._profile_title.setObjectName("profileTitle")
        self._profile_title.setWordWrap(True)
        self._profile_subtitle = QLabel("Войдите или выберите демо")
        self._profile_subtitle.setObjectName("mutedText")
        self._profile_subtitle.setWordWrap(True)
        profile_layout = QVBoxLayout(self._profile_card)
        profile_layout.setContentsMargins(6, 6, 6, 6)
        profile_layout.setSpacing(2)
        profile_layout.addWidget(self._profile_title)
        profile_layout.addWidget(self._profile_subtitle)

        self._nav_list = QListWidget()
        self._nav_list.setObjectName("navList")
        self._nav_list.addItems(["Расписание", "Оценки и посещаемость", "Домашние задания"])

        self._is_dark_theme = True
        self._theme_btn = QPushButton("Светлая тема")
        self._theme_btn.clicked.connect(self._toggle_theme)

        self._auth_btn = QPushButton("Войти / Разблокировать")
        self._auth_btn.clicked.connect(self.login_requested.emit)

        sidebar_layout = QVBoxLayout(self._sidebar)
        sidebar_layout.setContentsMargins(12, 16, 12, 16)
        sidebar_layout.setSpacing(12)
        sidebar_layout.addWidget(app_title)
        sidebar_layout.addWidget(self._profile_card)
        sidebar_layout.addWidget(self._nav_list, 1)
        sidebar_layout.addWidget(self._theme_btn)
        sidebar_layout.addWidget(self._auth_btn)

        self._schedule_view = ScheduleView()
        self._progress_view: Any = (
            _ImportedProgressView()
            if _ImportedProgressView is not None
            else self._build_placeholder(
                "Оценки и посещаемость",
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

        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(self._sidebar)
        root_layout.addWidget(self._stack, 1)
        self.setCentralWidget(root)

        self._status_bar = QStatusBar()
        self._status_bar.setObjectName("statusBar")
        self._status_bar.showMessage("Готов к работе")
        self.setStatusBar(self._status_bar)

        self._nav_list.currentRowChanged.connect(self._stack.setCurrentIndex)
        self._nav_list.setCurrentRow(0)

    def schedule_view(self) -> ScheduleView:
        return self._schedule_view

    def progress_view(self) -> Any:
        return self._progress_view

    def homework_view(self) -> Any:
        return self._homework_view

    def set_profile_status(self, title: str, subtitle: str = "") -> None:
        self._profile_title.setText(title)
        self._profile_subtitle.setText(subtitle)
        self._profile_subtitle.setVisible(bool(subtitle))

    def current_section_index(self) -> int:
        return self._stack.currentIndex()

    def select_section(self, index: int) -> None:
        self._nav_list.setCurrentRow(index)

    def create_login_dialog(self, mode: AuthMode = "unlock") -> LoginDialog:
        return LoginDialog(self, mode=mode)

    def _toggle_theme(self) -> None:
        self._is_dark_theme = not self._is_dark_theme
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_theme(app, DARK_THEME if self._is_dark_theme else LIGHT_THEME)
        self._theme_btn.setText("Светлая тема" if self._is_dark_theme else "Тёмная тема")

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

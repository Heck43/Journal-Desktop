"""Unlock/login modal dialog with stacked dark layout for vault.enc or TOP Journal."""

from __future__ import annotations

from typing import Literal

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.theme import apply_pointing_cursors

AuthMode = Literal["unlock", "login"]


class LoginDialog(QDialog):
    """Stacked modal dialog for unlocking vault.enc or signing in with credentials."""

    unlock_requested = Signal(str)
    login_requested = Signal(str, str)
    demo_requested = Signal()

    def __init__(
        self,
        parent: QWidget | None = None,
        mode: AuthMode = "unlock",
        *,
        vault_exists: bool = True,
    ) -> None:
        super().__init__(parent)
        self._mode: AuthMode = mode
        self._vault_exists = vault_exists
        self._loading = False

        self.setModal(True)

        card = QFrame(self)
        card.setObjectName("loginCard")
        card.setMinimumWidth(420)

        self._title_label = QLabel()
        self._title_label.setObjectName("pageTitle")

        self._subtitle_label = QLabel()
        self._subtitle_label.setObjectName("mutedText")
        self._subtitle_label.setWordWrap(True)

        header = QVBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(4)
        header.addWidget(self._title_label)
        header.addWidget(self._subtitle_label)

        self._username_group = QWidget()
        username_layout = QVBoxLayout(self._username_group)
        username_layout.setContentsMargins(0, 0, 0, 0)
        username_layout.setSpacing(6)
        self._username_label = QLabel("Логин")
        self._username_label.setObjectName("mutedText")
        self._username_input = QLineEdit()
        self._username_input.setPlaceholderText("student@example.com")
        username_layout.addWidget(self._username_label)
        username_layout.addWidget(self._username_input)

        password_layout = QVBoxLayout()
        password_layout.setContentsMargins(0, 0, 0, 0)
        password_layout.setSpacing(6)
        self._password_label = QLabel("Мастер-пароль")
        self._password_label.setObjectName("mutedText")
        self._password_input = QLineEdit()
        self._password_input.setEchoMode(QLineEdit.EchoMode.Password)
        password_layout.addWidget(self._password_label)
        password_layout.addWidget(self._password_input)

        self._remember_checkbox = QCheckBox("Запомнить вход (автовход)")
        self._remember_checkbox.setChecked(True)

        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 0)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.hide()

        self._status_label = QLabel()
        self._status_label.setObjectName("mutedText")
        self._status_label.hide()

        self._error_label = QLabel()
        self._error_label.setObjectName("errorLabel")
        self._error_label.setWordWrap(True)
        self._error_label.hide()

        self._mode_toggle_btn = QPushButton()
        self._mode_toggle_btn.setObjectName("linkButton")
        self._mode_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mode_toggle_btn.clicked.connect(self._toggle_mode)

        self._demo_btn = QPushButton("Демо-режим")
        self._demo_btn.clicked.connect(self._on_demo_clicked)

        self._cancel_btn = QPushButton("Отмена")
        self._cancel_btn.clicked.connect(self.reject)

        self._submit_btn = QPushButton()
        self._submit_btn.setObjectName("primaryButton")
        self._submit_btn.setDefault(True)
        self._submit_btn.clicked.connect(self._on_submit)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 4, 0, 0)
        footer.setSpacing(8)
        footer.addWidget(self._demo_btn)
        footer.addStretch(1)
        footer.addWidget(self._cancel_btn)
        footer.addWidget(self._submit_btn)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 24, 24, 20)
        card_layout.setSpacing(14)
        card_layout.addLayout(header)
        card_layout.addWidget(self._username_group)
        card_layout.addLayout(password_layout)
        card_layout.addWidget(self._remember_checkbox)
        card_layout.addWidget(self._progress_bar)
        card_layout.addWidget(self._status_label)
        card_layout.addWidget(self._error_label)
        card_layout.addWidget(self._mode_toggle_btn, 0, Qt.AlignmentFlag.AlignLeft)
        card_layout.addLayout(footer)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.addWidget(card)

        self._username_input.returnPressed.connect(self._on_submit)
        self._password_input.returnPressed.connect(self._on_submit)

        self.set_mode(mode)
        apply_pointing_cursors(self)

    def mode(self) -> AuthMode:
        return self._mode

    def remember_me(self) -> bool:
        return self._remember_checkbox.isChecked()

    def set_mode(self, mode: AuthMode) -> None:
        self._mode = mode
        self.clear_error()
        is_login = mode == "login"

        self._username_group.setVisible(is_login)
        self._username_label.setVisible(is_login)
        self._username_input.setVisible(is_login)
        self._remember_checkbox.setVisible(is_login)

        if is_login:
            self.setWindowTitle("Вход в TOP Journal")
            self._title_label.setText("Вход в TOP Journal")
            self._subtitle_label.setText(
                "Введите логин и пароль учётной записи для получения токена."
            )
            self._password_label.setText("Пароль")
            self._password_input.setPlaceholderText("Пароль от портала")
            self._submit_btn.setText("Войти")
            self._mode_toggle_btn.setText("Вернуться к мастер-паролю")
            self._mode_toggle_btn.setVisible(self._vault_exists)
            self._username_input.setFocus()
        else:
            self.setWindowTitle("Разблокировка хранилища")
            self._title_label.setText("Разблокировка vault.enc")
            self._subtitle_label.setText(
                "Введите мастер-пароль для расшифровки локальных учётных данных."
            )
            self._password_label.setText("Мастер-пароль")
            self._password_input.setPlaceholderText("Мастер-пароль")
            self._submit_btn.setText("Разблокировать")
            self._mode_toggle_btn.setText("Войти с логином и паролем")
            self._mode_toggle_btn.setVisible(True)
            self._password_input.setFocus()

    def set_loading(self, loading: bool, message: str = "Выполняется проверка...") -> None:
        self._loading = loading
        self._username_input.setEnabled(not loading)
        self._password_input.setEnabled(not loading)
        self._remember_checkbox.setEnabled(not loading)
        self._submit_btn.setEnabled(not loading)
        self._mode_toggle_btn.setEnabled(not loading)
        self._demo_btn.setEnabled(not loading)
        self._status_label.setText(message if loading else "")
        self._status_label.setVisible(loading)
        self._progress_bar.setVisible(loading)

    def show_error(self, message: str) -> None:
        self._error_label.setText(message)
        self._error_label.setVisible(bool(message))

    set_error = show_error

    def clear_error(self) -> None:
        self._error_label.clear()
        self._error_label.hide()

    def _toggle_mode(self) -> None:
        self.set_mode("login" if self._mode == "unlock" else "unlock")

    def _on_demo_clicked(self) -> None:
        if self._loading:
            return
        self.clear_error()
        self.demo_requested.emit()

    def _on_submit(self) -> None:
        if self._loading:
            return
        self.clear_error()
        password = self._password_input.text()
        if self._mode == "unlock":
            if not password:
                self.show_error("Введите мастер-пароль.")
                self._password_input.setFocus()
                return
            self.unlock_requested.emit(password)
            return

        username = self._username_input.text().strip()
        if not username or not password:
            self.show_error("Введите логин и пароль.")
            (self._username_input if not username else self._password_input).setFocus()
            return
        self.login_requested.emit(username, password)

"""Unlock/login dialog for vault.enc master password or TOP Journal credentials."""

from __future__ import annotations

from typing import Literal

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

AuthMode = Literal["unlock", "login"]


class LoginDialog(QDialog):
    """Modal dialog for unlocking vault.enc or signing in with credentials."""

    unlock_requested = Signal(str)
    login_requested = Signal(str, str)
    demo_requested = Signal()

    def __init__(
        self,
        parent: QWidget | None = None,
        mode: AuthMode = "unlock",
    ) -> None:
        super().__init__(parent)
        self._mode: AuthMode = mode
        self._loading = False

        self.setModal(True)
        self.setMinimumWidth(380)

        self._title_label = QLabel()
        self._title_label.setObjectName("pageTitle")

        self._subtitle_label = QLabel()
        self._subtitle_label.setObjectName("mutedText")
        self._subtitle_label.setWordWrap(True)

        self._username_label = QLabel("Логин")
        self._username_input = QLineEdit()
        self._username_input.setPlaceholderText("student@example.com")

        self._password_label = QLabel("Мастер-пароль")
        self._password_input = QLineEdit()
        self._password_input.setEchoMode(QLineEdit.EchoMode.Password)

        form = QFormLayout()
        form.setContentsMargins(0, 8, 0, 4)
        form.setSpacing(8)
        form.addRow(self._username_label, self._username_input)
        form.addRow(self._password_label, self._password_input)

        self._error_label = QLabel()
        self._error_label.setObjectName("errorLabel")
        self._error_label.setWordWrap(True)
        self._error_label.hide()

        self._status_label = QLabel()
        self._status_label.setObjectName("mutedText")
        self._status_label.hide()

        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 0)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.hide()

        self._mode_toggle_btn = QPushButton()
        self._mode_toggle_btn.setObjectName("linkButton")
        self._mode_toggle_btn.clicked.connect(self._toggle_mode)

        self._cancel_btn = QPushButton("Отмена")
        self._cancel_btn.clicked.connect(self.reject)

        self._submit_btn = QPushButton()
        self._submit_btn.setObjectName("primaryButton")
        self._submit_btn.setDefault(True)
        self._submit_btn.clicked.connect(self._on_submit)

        self._demo_btn = QPushButton("Демо-режим (без входа)")
        self._demo_btn.clicked.connect(self._on_demo_clicked)

        actions = QHBoxLayout()
        actions.addWidget(self._mode_toggle_btn)
        actions.addStretch(1)
        actions.addWidget(self._cancel_btn)
        actions.addWidget(self._submit_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        layout.addWidget(self._title_label)
        layout.addWidget(self._subtitle_label)
        layout.addLayout(form)
        layout.addWidget(self._error_label)
        layout.addWidget(self._status_label)
        layout.addWidget(self._progress_bar)
        layout.addLayout(actions)
        layout.addWidget(self._demo_btn)

        self._username_input.returnPressed.connect(self._on_submit)
        self._password_input.returnPressed.connect(self._on_submit)

        self.set_mode(mode)

    def mode(self) -> AuthMode:
        return self._mode

    def set_mode(self, mode: AuthMode) -> None:
        self._mode = mode
        self.clear_error()
        is_login = mode == "login"

        self._username_label.setVisible(is_login)
        self._username_input.setVisible(is_login)

        if is_login:
            self.setWindowTitle("Вход в TOP Journal")
            self._title_label.setText("Вход в TOP Journal")
            self._subtitle_label.setText(
                "Введите логин и пароль учётной записи для получения токена."
            )
            self._password_label.setText("Пароль")
            self._password_input.setPlaceholderText("Пароль от портала")
            self._submit_btn.setText("Войти")
            self._mode_toggle_btn.setText("У меня есть vault.enc")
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
            self._mode_toggle_btn.setText("Войти по логину и паролю")
            self._password_input.setFocus()

    def set_loading(self, loading: bool, message: str = "Выполняется проверка...") -> None:
        self._loading = loading
        self._username_input.setEnabled(not loading)
        self._password_input.setEnabled(not loading)
        self._submit_btn.setEnabled(not loading)
        self._mode_toggle_btn.setEnabled(not loading)
        self._demo_btn.setEnabled(not loading)
        self._status_label.setText(message if loading else "")
        self._status_label.setVisible(loading)
        self._progress_bar.setVisible(loading)

    def show_error(self, message: str) -> None:
        self._error_label.setText(message)
        self._error_label.setVisible(bool(message))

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

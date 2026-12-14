"""Offscreen PySide6 tests for AppController, LoginDialog demo mode, and MainWindow wiring."""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import httpx
import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from api.client import JournalApiClient
from storage.cache import LocalCacheStore
from storage.secrets import Argon2Params, SecretStorage
from storage.vault import EncryptedCredentialsVault
from ui.controller import AppController
from ui.login_dialog import LoginDialog
from ui.main_window import MainWindow
from ui.theme import apply_theme

FAST_KDF = Argon2Params(memory_cost=8192, time_cost=1, parallelism=1)


@pytest.fixture(scope="session")
def qapp() -> Generator[QApplication, None, None]:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    assert isinstance(app, QApplication)
    apply_theme(app)
    yield app


def _wait_until(predicate: object, timeout_ms: int = 3000) -> None:
    assert callable(predicate)
    loop = QEventLoop()
    timed_out = False

    def check() -> None:
        if predicate():
            loop.quit()

    def on_timeout() -> None:
        nonlocal timed_out
        timed_out = True
        loop.quit()

    poll_timer = QTimer()
    poll_timer.timeout.connect(check)
    poll_timer.start(20)

    timeout_timer = QTimer()
    timeout_timer.setSingleShot(True)
    timeout_timer.timeout.connect(on_timeout)
    timeout_timer.start(timeout_ms)

    if not predicate():
        loop.exec()

    poll_timer.stop()
    timeout_timer.stop()
    assert not timed_out, "Timed out waiting for async controller condition"


def _make_mock_client(*, fail_auth: bool = False) -> JournalApiClient:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/auth/login"):
            if fail_auth:
                return httpx.Response(
                    401,
                    json={"error": "invalid_credentials", "message": "Неверный логин или пароль"},
                )
            return httpx.Response(200, json={"access_token": "tok-123", "token_type": "bearer"})
        if path.endswith("/settings/user-info"):
            return httpx.Response(
                200,
                json={
                    "full_name": "Алексеев Алексей",
                    "student_id": 42,
                    "group_name": "П-21",
                    "email": "alex@example.com",
                },
            )
        if path.endswith("/schedule/operations/get-by-date"):
            return httpx.Response(
                200,
                json=[
                    {
                        "lesson": 1,
                        "started_at": "09:00",
                        "finished_at": "10:30",
                        "subject_name": "Python",
                        "teacher_name": "Иванов И.И.",
                        "room_name": "304",
                        "theme": "PySide6",
                    }
                ],
            )
        if path.endswith("/progress/operations/student-visits"):
            return httpx.Response(200, json=[])
        if path.endswith("/homework/operations/list"):
            return httpx.Response(200, json=[])
        if request.method == "GET" and path in ("", "/"):
            return httpx.Response(
                200,
                text='<script src="/app.123.js"></script>',
            )
        if request.method == "GET" and path == "/app.123.js":
            return httpx.Response(
                200,
                text='AuthModel("1234567890abcdef1234567890abcdef");',
            )
        return httpx.Response(404, json={"detail": f"Unhandled path: {path}"})

    transport = httpx.MockTransport(handler)
    return JournalApiClient(transport=transport)


def test_main_window_profile_status_and_views(qapp: QApplication) -> None:
    window = MainWindow()
    assert window.statusBar() is not None
    assert window.progress_view() is not None
    assert window.homework_view() is not None
    assert window._profile_title.text() == "Не авторизован"

    window.set_profile_status("Иван Петров", "Группа ИС-31")
    assert window._profile_title.text() == "Иван Петров"
    assert window._profile_subtitle.text() == "Группа ИС-31"
    assert window._profile_subtitle.isHidden() is False

    window.set_profile_status("Гость")
    assert window._profile_title.text() == "Гость"
    assert window._profile_subtitle.isHidden() is True
    window.close()


def test_login_dialog_demo_requested_signal(qapp: QApplication) -> None:
    dlg = LoginDialog(mode="login")
    demos: list[bool] = []
    dlg.demo_requested.connect(lambda: demos.append(True))

    dlg._demo_btn.click()
    assert demos == [True]

    dlg.set_loading(True)
    assert not dlg._demo_btn.isEnabled()
    dlg.set_loading(False)
    assert dlg._demo_btn.isEnabled()
    dlg.close()


def test_controller_demo_mode_populates_views_and_profile(
    qapp: QApplication, tmp_path: Path
) -> None:
    vault = EncryptedCredentialsVault(tmp_path / "vault.enc", kdf_params=FAST_KDF)
    window = MainWindow()
    controller = AppController(
        window,
        vault=vault,
        cache=LocalCacheStore(tmp_path / "cache.db"),
        client=_make_mock_client(),
    )

    dlg = controller.open_login_dialog()
    assert dlg.mode() == "login"

    dlg._demo_btn.click()
    assert controller.is_demo_mode is True
    assert window._profile_title.text() == "[DEMO] Режим просмотра"
    assert "[DEMO]" in window.statusBar().currentMessage()

    schedule = window.schedule_view()
    assert schedule.state() == "data"
    assert schedule.row_count() >= 1
    assert "[DEMO]" in schedule._updated_label.text()

    progress = window.progress_view()
    assert progress is not None
    assert progress.state() == "data"
    assert progress.table().rowCount() >= 1

    homework = window.homework_view()
    assert homework is not None
    assert homework.state() == "data"
    assert homework.row_count() >= 1
    window.close()


def test_controller_vault_unlock_error_and_success(
    qapp: QApplication, tmp_path: Path
) -> None:
    vault = EncryptedCredentialsVault(tmp_path / "vault.enc", kdf_params=FAST_KDF)
    vault.create("correct-master", "student1", "secret123")
    vault.lock()

    window = MainWindow()
    controller = AppController(
        window,
        vault=vault,
        cache=LocalCacheStore(tmp_path / "cache.db"),
        client=_make_mock_client(),
    )

    dlg = controller.open_login_dialog()
    assert dlg.mode() == "unlock"

    dlg._password_input.setText("wrong-master")
    dlg._on_submit()
    _wait_until(lambda: not dlg._loading and not dlg._error_label.isHidden())
    assert "мастер-пароль" in dlg._error_label.text().lower()
    assert controller.current_user is None

    dlg._password_input.setText("correct-master")
    dlg._on_submit()
    _wait_until(
        lambda: controller.current_user is not None
        and window.schedule_view().state() == "data"
    )
    assert controller.current_user is not None
    assert controller.current_user.full_name == "Алексеев Алексей"
    assert window._profile_title.text() == "Алексеев Алексей"
    assert window._profile_subtitle.text() == "П-21"
    assert window.schedule_view().entries()[0].subject == "Python"
    window.close()


def test_controller_login_error_and_success(
    qapp: QApplication, tmp_path: Path
) -> None:
    vault = EncryptedCredentialsVault(tmp_path / "vault.enc", kdf_params=FAST_KDF)
    window = MainWindow()
    failing_controller = AppController(
        window,
        vault=vault,
        cache=LocalCacheStore(tmp_path / "cache_fail.db"),
        client=_make_mock_client(fail_auth=True),
    )

    dlg = failing_controller.open_login_dialog()
    dlg._username_input.setText("bad-user")
    dlg._password_input.setText("bad-pass")
    dlg._on_submit()
    _wait_until(lambda: not dlg._loading and not dlg._error_label.isHidden())
    assert "логин или пароль" in dlg._error_label.text().lower()
    dlg.close()

    ok_window = MainWindow()
    ok_controller = AppController(
        ok_window,
        vault=vault,
        cache=LocalCacheStore(tmp_path / "cache_ok.db"),
        client=_make_mock_client(fail_auth=False),
    )
    ok_dlg = ok_controller.open_login_dialog()
    ok_dlg._username_input.setText("student1")
    ok_dlg._password_input.setText("pass123")
    ok_dlg._on_submit()
    _wait_until(lambda: ok_controller.current_user is not None)
    assert ok_controller.current_user is not None
    assert ok_window._profile_title.text() == "Алексеев Алексей"
    ok_window.close()


def test_controller_hides_unlock_toggle_and_handles_missing_vault(
    qapp: QApplication,
    tmp_path: Path,
) -> None:
    window = MainWindow()
    vault = EncryptedCredentialsVault(tmp_path / "missing_vault.enc")
    controller = AppController(
        window,
        vault=vault,
        cache=LocalCacheStore(tmp_path / "cache.db"),
        client=_make_mock_client(),
    )

    dlg = controller.open_login_dialog()
    assert dlg.mode() == "login"
    assert dlg._mode_toggle_btn.isHidden()

    # Even if unlock is triggered directly without vault.enc, switch cleanly to login mode
    controller._handle_unlock(dlg, "any-master")
    assert dlg.mode() == "login"
    assert "vault.enc ещё не создано" in dlg._error_label.text()
    dlg.close()
    window.close()


def test_controller_saves_credentials_and_auto_logins_on_startup(
    qapp: QApplication,
    tmp_path: Path,
) -> None:
    class MemoryKeyring:
        def __init__(self) -> None:
            self.data: dict[tuple[str, str], str] = {}

        def get_password(self, service_name: str, username: str) -> str | None:
            return self.data.get((service_name, username))

        def set_password(self, service_name: str, username: str, password: str) -> None:
            self.data[(service_name, username)] = password

        def delete_password(self, service_name: str, username: str) -> None:
            self.data.pop((service_name, username), None)

    backend = MemoryKeyring()
    secrets = SecretStorage(service_name="TestJournalAuto", backend=backend)

    win1 = MainWindow()
    ctrl1 = AppController(
        win1,
        vault=EncryptedCredentialsVault(tmp_path / "vault.enc"),
        cache=LocalCacheStore(tmp_path / "cache.db"),
        secret_storage=secrets,
        client=_make_mock_client(fail_auth=False),
    )
    dlg = ctrl1.open_login_dialog()
    assert dlg.remember_me() is True
    dlg._username_input.setText("student1")
    dlg._password_input.setText("pass123")
    dlg._on_submit()
    _wait_until(lambda: ctrl1.current_user is not None)
    assert secrets.get_credentials() == ("student1", "pass123")
    win1.close()

    # Second launch: startup_auth() logs in automatically without opening LoginDialog
    win2 = MainWindow()
    ctrl2 = AppController(
        win2,
        vault=EncryptedCredentialsVault(tmp_path / "vault.enc"),
        cache=LocalCacheStore(tmp_path / "cache.db"),
        secret_storage=secrets,
        client=_make_mock_client(fail_auth=False),
    )
    ctrl2.startup_auth()
    assert ctrl2._login_dialog is None
    _wait_until(lambda: ctrl2.current_user is not None)
    assert ctrl2.current_user is not None
    assert ctrl2.current_user.full_name == "Алексеев Алексей"
    win2.close()

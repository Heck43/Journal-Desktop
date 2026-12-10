"""Application entrypoint for Journal Desktop."""

from __future__ import annotations

import ctypes
import sys
from collections.abc import Sequence

from PySide6.QtWidgets import QApplication

from storage.secrets import SecretStorage
from ui.controller import AppController
from ui.main_window import MainWindow
from ui.theme import apply_theme


def _set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    shell32 = getattr(ctypes, "windll", None)
    if shell32 is not None:
        shell32.shell32.SetCurrentProcessExplicitAppUserModelID("ITTOP.JournalDesktop")


def main(argv: Sequence[str] | None = None) -> int:
    """Initialize QApplication, apply theme, show MainWindow, and run event loop."""
    raw_args = list(argv) if argv is not None else list(sys.argv)
    smoke_check = "--smoke-check" in raw_args
    qt_args = [arg for arg in raw_args if arg != "--smoke-check"]

    _set_windows_app_id()

    app = QApplication(qt_args)
    app.setApplicationName("Journal Desktop")
    apply_theme(app)

    window = MainWindow()
    controller = AppController(window, secret_storage=SecretStorage())
    if smoke_check:
        controller.enable_demo_mode()
        window.show()
        app.processEvents()
        window.close()
        return 0

    window.show()
    controller.startup_auth()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

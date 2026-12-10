"""Application entrypoint for Journal Desktop."""

from __future__ import annotations

import sys
from collections.abc import Sequence

from PySide6.QtWidgets import QApplication

from ui.controller import AppController
from ui.main_window import MainWindow
from ui.theme import apply_theme


def main(argv: Sequence[str] | None = None) -> int:
    """Initialize QApplication, apply theme, show MainWindow, and run event loop."""
    app = QApplication(list(argv) if argv is not None else sys.argv)
    app.setApplicationName("Journal Desktop")
    apply_theme(app)

    window = MainWindow()
    controller = AppController(window)
    window.show()
    controller.open_login_dialog()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

"""Build JournalDesktop.exe for Windows using PyInstaller."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
ENTRYPOINT = SRC_DIR / "main.py"
BUILD_DIR = ROOT / "build"
DIST_DIR = ROOT / "dist"
ICON_PATH = BUILD_DIR / "journal_desktop.ico"

EXCLUDED_MODULES = (
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DRender",
    "PySide6.QtBluetooth",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtDesigner",
    "PySide6.QtGraphs",
    "PySide6.QtGraphsWidgets",
    "PySide6.QtHelp",
    "PySide6.QtLocation",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtNetworkAuth",
    "PySide6.QtNfc",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtPositioning",
    "PySide6.QtPrintSupport",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuick3D",
    "PySide6.QtQuickControls2",
    "PySide6.QtQuickWidgets",
    "PySide6.QtRemoteObjects",
    "PySide6.QtScxml",
    "PySide6.QtSensors",
    "PySide6.QtSerialBus",
    "PySide6.QtSerialPort",
    "PySide6.QtSpatialAudio",
    "PySide6.QtSql",
    "PySide6.QtStateMachine",
    "PySide6.QtSvg",
    "PySide6.QtSvgWidgets",
    "PySide6.QtTest",
    "PySide6.QtTextToSpeech",
    "PySide6.QtUiTools",
    "PySide6.QtWebChannel",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebSockets",
    "PySide6.QtXml",
    "tkinter",
    "unittest",
    "pytest",
)

HIDDEN_IMPORTS = (
    "keyring.backends.Windows",
)


def _generate_app_icon(output_path: Path) -> Path:
    """Render a crisp Linear Dark monogram .ico file using PySide6."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QApplication)

    size = 256
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    rect = QRectF(8, 8, size - 16, size - 16)
    path = QPainterPath()
    path.addRoundedRect(rect, 48, 48)
    painter.fillPath(path, QColor("#0E1016"))
    painter.setPen(QPen(QColor("#2B3144"), 6))
    painter.drawPath(path)

    accent_dot = QRectF(size - 64, 34, 24, 24)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#6366F1"))
    painter.drawEllipse(accent_dot)

    font = QFont("Segoe UI", 132, QFont.Weight.Bold)
    painter.setFont(font)
    painter.setPen(QColor("#EDEFF5"))
    painter.drawText(rect.adjusted(0, -6, 0, 0), Qt.AlignmentFlag.AlignCenter, "J")
    painter.end()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not image.save(str(output_path), "ICO"):
        raise RuntimeError(f"Failed to save application icon to {output_path}")
    return output_path


def build_executable(onedir: bool = False) -> Path:
    icon_path = _generate_app_icon(ICON_PATH)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onedir" if onedir else "--onefile",
        "--name",
        "JournalDesktop",
        "--paths",
        str(SRC_DIR),
        "--distpath",
        str(DIST_DIR),
        "--workpath",
        str(BUILD_DIR / "pyinstaller"),
        "--specpath",
        str(BUILD_DIR),
        "--icon",
        str(icon_path),
    ]
    for module in EXCLUDED_MODULES:
        cmd.extend(["--exclude-module", module])
    for hidden in HIDDEN_IMPORTS:
        cmd.extend(["--hidden-import", hidden])
    cmd.append(str(ENTRYPOINT))

    subprocess.run(cmd, cwd=ROOT, check=True)
    return DIST_DIR / "JournalDesktop" / "JournalDesktop.exe" if onedir else DIST_DIR / "JournalDesktop.exe"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build JournalDesktop.exe with PyInstaller.")
    parser.add_argument(
        "--onedir",
        action="store_true",
        help="Build a directory bundle instead of a single-file .exe.",
    )
    args = parser.parse_args()
    artifact = build_executable(onedir=args.onedir)
    size_mb = artifact.stat().st_size / (1024 * 1024)
    print(f"Built: {artifact} ({size_mb:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

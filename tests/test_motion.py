"""Offscreen PySide6 tests for SmoothScroller and StackFadeTransition."""

from __future__ import annotations

import os
from collections.abc import Generator

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEventLoop, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QLabel,
    QListWidget,
    QStackedWidget,
)

from ui.main_window import MainWindow
from ui.motion import StackFadeTransition, install_smooth_scroll
from ui.theme import apply_theme


@pytest.fixture(scope="session")
def qapp() -> Generator[QApplication, None, None]:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    assert isinstance(app, QApplication)
    apply_theme(app)
    yield app


def _wait_ms(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def _wheel_event(angle_y: int, modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier) -> QWheelEvent:
    return QWheelEvent(
        QPointF(10, 10),
        QPointF(10, 10),
        QPoint(0, 0),
        QPoint(0, angle_y),
        Qt.MouseButton.NoButton,
        modifiers,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )


def test_smooth_scroller_sets_per_pixel_and_interpolates_wheel(qapp: QApplication) -> None:
    list_widget = QListWidget()
    list_widget.resize(260, 160)
    for i in range(40):
        list_widget.addItem(f"Элемент {i}")
    list_widget.show()
    qapp.processEvents()

    scroller = install_smooth_scroll(list_widget, step_px=80, duration_ms=40)
    assert list_widget.verticalScrollMode() == QAbstractItemView.ScrollMode.ScrollPerPixel

    bar = list_widget.verticalScrollBar()
    assert bar.maximum() > 0

    # Ctrl+Wheel must pass through unhandled.
    ctrl_ev = _wheel_event(-120, Qt.KeyboardModifier.ControlModifier)
    assert not scroller.eventFilter(list_widget.viewport(), ctrl_ev)
    assert not scroller.is_animating()

    # Two rapid wheel ticks accumulate target smoothly.
    assert scroller.eventFilter(list_widget.viewport(), _wheel_event(-120))
    assert scroller.is_animating()
    assert scroller.target_value() == min(80, bar.maximum())

    assert scroller.eventFilter(list_widget.viewport(), _wheel_event(-120))
    expected = min(160, bar.maximum())
    assert scroller.target_value() == expected

    _wait_ms(90)
    assert not scroller.is_animating()
    assert bar.value() == expected
    list_widget.close()


def test_stack_fade_transition_cleans_up_opacity_effect(qapp: QApplication) -> None:
    stack = QStackedWidget()
    pages = [QLabel(f"Page {i}") for i in range(3)]
    for page in pages:
        stack.addWidget(page)
    stack.resize(300, 200)
    stack.show()
    qapp.processEvents()

    transition = StackFadeTransition(stack, duration_ms=40)
    transition.transition_to_index(1)
    assert stack.currentIndex() == 1
    assert transition.is_running()
    assert pages[1].graphicsEffect() is not None

    # Rapid switch cleans up the interrupted page's effect immediately.
    transition.transition_to_index(2)
    assert stack.currentIndex() == 2
    assert pages[1].graphicsEffect() is None
    assert pages[2].graphicsEffect() is not None

    _wait_ms(90)
    assert not transition.is_running()
    assert pages[2].graphicsEffect() is None
    stack.close()


def test_main_window_section_switch_animates_and_clears_effect(qapp: QApplication) -> None:
    window = MainWindow()
    window.show()
    qapp.processEvents()

    window.select_section(1)
    assert window.current_section_index() == 1
    assert window._stack_transition.is_running()

    window.select_section(2)
    assert window.current_section_index() == 2
    assert window.progress_view().graphicsEffect() is None

    _wait_ms(240)
    assert not window._stack_transition.is_running()
    assert window.homework_view().graphicsEffect() is None
    window.close()

"""Lightweight Qt motion helpers: pixel-smooth scrolling and fade transitions."""

from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QPropertyAnimation,
    Qt,
    QVariantAnimation,
)
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractScrollArea,
    QGraphicsOpacityEffect,
    QStackedWidget,
    QWidget,
)


class SmoothScroller(QObject):
    """Interpolates mouse-wheel scrolling on any QAbstractScrollArea viewport."""

    def __init__(
        self,
        area: QAbstractScrollArea,
        *,
        step_px: int = 96,
        duration_ms: int = 180,
    ) -> None:
        super().__init__(area)
        self._area = area
        self._step_px = step_px
        self._target = 0

        if isinstance(area, QAbstractItemView):
            area.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            area.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(duration_ms)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._apply_value)

        bar = area.verticalScrollBar()
        if bar is not None:
            bar.sliderPressed.connect(self._anim.stop)

        viewport = area.viewport()
        if viewport is not None:
            viewport.installEventFilter(self)

    def target_value(self) -> int:
        return self._target

    def is_animating(self) -> bool:
        return self._anim.state() == QVariantAnimation.State.Running

    def _apply_value(self, value: object) -> None:
        bar = self._area.verticalScrollBar()
        if bar is not None and isinstance(value, (int, float)):
            bar.setValue(round(value))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.Wheel or watched is not self._area.viewport():
            return super().eventFilter(watched, event)

        assert isinstance(event, QWheelEvent)
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            return False

        bar = self._area.verticalScrollBar()
        if bar is None or bar.maximum() <= bar.minimum():
            return False

        # Precision trackpads already send pixel-level deltas; apply directly without extra lag.
        pixel_y = event.pixelDelta().y()
        if pixel_y != 0:
            self._anim.stop()
            bar.setValue(max(bar.minimum(), min(bar.maximum(), bar.value() - pixel_y)))
            event.accept()
            return True

        angle_y = event.angleDelta().y()
        if angle_y == 0:
            return False

        delta = -round((angle_y / 120.0) * self._step_px)
        base = self._target if self.is_animating() else bar.value()
        new_target = max(bar.minimum(), min(bar.maximum(), base + delta))

        if new_target == bar.value() and not self.is_animating():
            return False

        self._target = new_target
        self._anim.stop()
        self._anim.setStartValue(float(bar.value()))
        self._anim.setEndValue(float(new_target))
        self._anim.start()
        event.accept()
        return True


def install_smooth_scroll(
    area: QAbstractScrollArea,
    *,
    step_px: int = 96,
    duration_ms: int = 180,
) -> SmoothScroller:
    """Attach a SmoothScroller to a list, table, or scroll area."""
    return SmoothScroller(area, step_px=step_px, duration_ms=duration_ms)


class StackFadeTransition(QObject):
    """Fades in the incoming page of a QStackedWidget and clears the effect afterwards."""

    def __init__(
        self,
        stack: QStackedWidget,
        *,
        duration_ms: int = 160,
        start_opacity: float = 0.25,
    ) -> None:
        super().__init__(stack)
        self._stack = stack
        self._duration_ms = duration_ms
        self._start_opacity = start_opacity
        self._anim: QPropertyAnimation | None = None
        self._active_widget: QWidget | None = None

    def is_running(self) -> bool:
        return self._anim is not None and self._anim.state() == QPropertyAnimation.State.Running

    def transition_to_index(self, index: int) -> None:
        if not (0 <= index < self._stack.count()):
            return
        previous = self._stack.currentWidget()
        self._stack.setCurrentIndex(index)
        target = self._stack.currentWidget()
        if target is not None and target is not previous:
            self._animate(target)

    def transition_to_widget(self, widget: QWidget) -> None:
        previous = self._stack.currentWidget()
        self._stack.setCurrentWidget(widget)
        if widget is not previous:
            self._animate(widget)

    def _clear_active(self) -> None:
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        if self._active_widget is not None:
            self._active_widget.setGraphicsEffect(None)
            self._active_widget = None

    def _animate(self, target: QWidget) -> None:
        self._clear_active()
        if not self._stack.isVisible():
            return

        effect = QGraphicsOpacityEffect(target)
        effect.setOpacity(self._start_opacity)
        target.setGraphicsEffect(effect)

        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(self._duration_ms)
        anim.setStartValue(self._start_opacity)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(lambda w=target: self._on_finished(w))

        self._active_widget = target
        self._anim = anim
        anim.start()

    def _on_finished(self, target: QWidget) -> None:
        if self._active_widget is target:
            target.setGraphicsEffect(None)
            self._active_widget = None
            self._anim = None

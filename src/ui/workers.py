"""Thread-pool worker executing async coroutines on a persistent background event loop."""

from __future__ import annotations

import asyncio
import inspect
import logging
import threading
from collections.abc import Callable, Coroutine
from typing import Any

from PySide6.QtCore import QObject, QRunnable, Signal, Slot

logger = logging.getLogger(__name__)

_LOOP_LOCK = threading.Lock()
_SHARED_LOOP: asyncio.AbstractEventLoop | None = None
_SHARED_THREAD: threading.Thread | None = None


def _get_shared_loop() -> asyncio.AbstractEventLoop:
    """Return a single persistent asyncio event loop running on a daemon thread."""
    global _SHARED_LOOP, _SHARED_THREAD
    with _LOOP_LOCK:
        if _SHARED_LOOP is not None and not _SHARED_LOOP.is_closed():
            return _SHARED_LOOP

        ready = threading.Event()
        holder: list[asyncio.AbstractEventLoop] = []

        def _run_loop() -> None:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            holder.append(loop)
            ready.set()
            loop.run_forever()

        thread = threading.Thread(target=_run_loop, name="journal-async-loop", daemon=True)
        thread.start()
        ready.wait()
        _SHARED_LOOP = holder[0]
        _SHARED_THREAD = thread
        return _SHARED_LOOP


class WorkerSignals(QObject):
    """Qt signals emitted by AsyncWorker."""

    started = Signal()
    result = Signal(object)
    error = Signal(str)
    finished = Signal()


class AsyncWorker(QRunnable):
    """Run an async coroutine or factory in QThreadPool on the shared event loop."""

    def __init__(
        self,
        fn_or_coro: Callable[..., Coroutine[Any, Any, Any]] | Coroutine[Any, Any, Any],
        *args: Any,
        **kwargs: Any,
    ) -> None:
        super().__init__()
        self._fn_or_coro = fn_or_coro
        self._args = args
        self._kwargs = kwargs
        self.signals = WorkerSignals()

    @Slot()
    def run(self) -> None:
        self.signals.started.emit()
        try:
            coro = (
                self._fn_or_coro
                if inspect.iscoroutine(self._fn_or_coro)
                else self._fn_or_coro(*self._args, **self._kwargs)
            )
            loop = _get_shared_loop()
            value = asyncio.run_coroutine_threadsafe(coro, loop).result()
        except Exception as exc:
            logger.exception("AsyncWorker task failed")
            self.signals.error.emit(str(exc) or exc.__class__.__name__)
        else:
            self.signals.result.emit(value)
        finally:
            self.signals.finished.emit()

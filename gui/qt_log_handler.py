from __future__ import annotations

import logging
from PySide6.QtCore import QObject, Signal


class LogSignal(QObject):
    message = Signal(str)


class QtLogHandler(logging.Handler):
    """
    Logging.Handler that forwards log messages to the Qt UI via a signal.
    """

    def __init__(self, signal: LogSignal) -> None:
        super().__init__()
        self._signal = signal

    def emit(self, record: logging.LogRecord) -> None:
        msg = self.format(record)
        # Signal is thread-safe; pipeline may run outside the UI thread.
        self._signal.message.emit(msg)
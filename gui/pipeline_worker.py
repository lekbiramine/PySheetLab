from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QObject, Signal, Slot

from gui.qt_log_handler import LogSignal, QtLogHandler
from pipeline_runner import run_pipeline
from infrastructure.environment import AppEnvironment
from infrastructure.logger import get_logger


class PipelineWorker(QObject):
    progress = Signal(str, int)  # stage, percent
    finished = Signal(dict)
    error = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.log_signal = LogSignal()
        self._input_dir: str | None = None
        self._output_formats: list[str] | None = None
        self._generate_report: bool = True
        self._send_email: bool = False

    @property
    def log_message(self) -> Signal:
        return self.log_signal.message

    def _build_logger(self, env: AppEnvironment) -> logging.Logger:
        # Use a unique logger name per run to avoid handler reuse surprises.
        logger = get_logger(env.logs_dir, log_name=f"excel_pipeline_gui_{id(self)}")
        formatter = logging.Formatter("%(asctime)s | %(levelname)s => %(message)s")

        qt_handler = QtLogHandler(self.log_signal)
        qt_handler.setFormatter(formatter)
        logger.addHandler(qt_handler)
        return logger

    def configure(
        self,
        *,
        input_dir: str,
        output_formats: list[str],
        generate_report: bool,
        send_email: bool,
    ) -> None:
        self._input_dir = input_dir
        self._output_formats = output_formats
        self._generate_report = generate_report
        self._send_email = send_email

    @Slot()
    def run(self) -> None:
        try:
            if self._input_dir is None or self._output_formats is None:
                raise RuntimeError("PipelineWorker not configured.")

            env = AppEnvironment()
            env.input_dir = Path(self._input_dir)
            env.create_dirs()

            logger = self._build_logger(env)

            progress_cb = lambda stage, pct: self.progress.emit(stage, pct)
            result = run_pipeline(
                input_dir=Path(self._input_dir),
                output_formats=self._output_formats,
                generate_report=self._generate_report,
                send_email=self._send_email,
                logger=logger,
                progress_cb=progress_cb,
            )
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))
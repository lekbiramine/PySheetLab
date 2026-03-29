from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

from dotenv import load_dotenv
from PySide6.QtCore import QUrl, QThread
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from gui.pipeline_worker import PipelineWorker
from gui.schema_builder_dialog import SchemaBuilderDialog


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Excel Cleaning Pipeline")
        self.setMinimumSize(900, 650)

        # Use user-provided icon for taskbar/window branding.
        # Note: absolute path; if you move the file, update this value.
        icon_path = r"C:\Users\lekbi\Downloads\Images\pysheetlab.ico"
        icon_file = Path(icon_path)
        if icon_file.exists():
            icon = QIcon(str(icon_file))
            if not icon.isNull():
                self.setWindowIcon(icon)

        self._setup_ui()
        self._connect_signals()

        self._current_result: dict | None = None

    def _setup_ui(self) -> None:
        project_root = Path(__file__).resolve().parent.parent
        default_input = project_root / "input"
        default_output = project_root / "output"
        self._output_dir = default_output

        # Input folder
        self.input_line = QLineEdit(str(default_input))
        self.input_browse_btn = QPushButton("Browse...")

        # Options
        self.csv_checkbox = QCheckBox("CSV output")
        self.csv_checkbox.setChecked(True)
        self.xlsx_checkbox = QCheckBox("XLSX output")
        self.xlsx_checkbox.setChecked(True)

        self.report_checkbox = QCheckBox("Generate report (XLSX)")
        self.report_checkbox.setChecked(True)

        load_dotenv()
        self.email_checkbox = QCheckBox("Send email (SMTP)")
        # Disable if SMTP env vars are missing.
        self._email_available = all(
            os.getenv(k) is not None
            for k in ("SMTP_HOST", "SMTP_PORT", "SENDER_EMAIL", "SENDER_PASSWORD", "RECEIVER_EMAIL")
        )
        self.email_checkbox.setChecked(self._email_available)
        self.email_checkbox.setEnabled(self._email_available)

        # Run controls
        self.run_button = QPushButton("Run pipeline")
        self.run_button.setEnabled(True)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)

        self.status_label = QLabel("Ready")

        # Logs
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)

        # Results
        self.results_list = QListWidget()
        self.results_list.setMinimumHeight(120)

        self.metrics_label = QLabel("")
        self.metrics_label.setWordWrap(True)

        self.open_output_btn = QPushButton("Open output folder")

        self.schema_rules_btn = QPushButton("Schema & rules…")
        self.schema_rules_btn.setToolTip(
            "Inspect a sample spreadsheet and edit cleaning rules (config/schema.json & config/rules.yaml)"
        )

        # Layout
        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QVBoxLayout()

        row_input = QHBoxLayout()
        row_input.addWidget(QLabel("Input folder:"))
        row_input.addWidget(self.input_line, 1)
        row_input.addWidget(self.input_browse_btn)
        main_layout.addLayout(row_input)

        row_options = QHBoxLayout()
        col_left = QVBoxLayout()
        col_left.addWidget(self.csv_checkbox)
        col_left.addWidget(self.xlsx_checkbox)
        row_options.addLayout(col_left)

        col_right = QVBoxLayout()
        col_right.addWidget(self.report_checkbox)
        col_right.addWidget(self.email_checkbox)
        row_options.addLayout(col_right)

        row_options.addStretch(1)
        main_layout.addLayout(row_options)

        row_run = QHBoxLayout()
        row_run.addWidget(self.run_button)
        row_run.addWidget(self.schema_rules_btn)
        row_run.addWidget(self.open_output_btn)
        row_run.addStretch(1)
        main_layout.addLayout(row_run)

        row_progress = QHBoxLayout()
        row_progress.addWidget(self.progress_bar, 1)
        main_layout.addLayout(row_progress)

        main_layout.addWidget(self.status_label)
        main_layout.addWidget(QLabel("Logs:"))
        main_layout.addWidget(self.log_text, 1)

        main_layout.addWidget(QLabel("Generated files:"))
        main_layout.addWidget(self.results_list, 0)
        main_layout.addWidget(QLabel("Diagnostics:"))
        main_layout.addWidget(self.metrics_label)

        central.setLayout(main_layout)

    def _connect_signals(self) -> None:
        self.input_browse_btn.clicked.connect(self._on_browse_input)
        self.run_button.clicked.connect(self._on_run)
        self.open_output_btn.clicked.connect(self._on_open_output)
        self.schema_rules_btn.clicked.connect(self._on_schema_rules)

    def _append_log(self, message: str) -> None:
        # Keep UI responsive; avoid expensive operations for huge outputs.
        self.log_text.append(message)

    def _on_browse_input(self) -> None:
        directory = QFileDialog.getExistingDirectory(
            self, "Select input folder", self.input_line.text() or "."
        )
        if directory:
            self.input_line.setText(directory)

    def _on_open_output(self) -> None:
        url = QUrl.fromLocalFile(str(self._output_dir))
        if url.isValid():
            QDesktopServices.openUrl(url)

    def _on_schema_rules(self) -> None:
        dlg = SchemaBuilderDialog(self)
        dlg.exec()

    def _validate_inputs(self) -> tuple[Path, list[str], bool, bool] | None:
        input_dir = Path(self.input_line.text().strip())
        if not input_dir.exists():
            QMessageBox.critical(
                self, "Invalid input", f"Input folder does not exist:\n{input_dir}"
            )
            return None

        output_formats: list[str] = []
        if self.csv_checkbox.isChecked():
            output_formats.append("csv")
        if self.xlsx_checkbox.isChecked():
            output_formats.append("xlsx")

        if not output_formats:
            QMessageBox.critical(
                self, "Invalid output formats", "Select at least one output format (CSV/XLSX)."
            )
            return None

        generate_report = self.report_checkbox.isChecked()
        send_email = self.email_checkbox.isChecked()

        return input_dir, output_formats, generate_report, send_email

    def _set_running_state(self, running: bool) -> None:
        self.run_button.setEnabled(not running)
        self.input_browse_btn.setEnabled(not running)
        self.schema_rules_btn.setEnabled(not running)
        self.csv_checkbox.setEnabled(not running)
        self.xlsx_checkbox.setEnabled(not running)
        self.report_checkbox.setEnabled(not running)
        self.email_checkbox.setEnabled(self._email_available and not running)
        self.progress_bar.setEnabled(not running)

    def _on_run(self) -> None:
        validated = self._validate_inputs()
        if not validated:
            return

        input_dir, output_formats, generate_report, send_email = validated

        self._current_result = None
        self.results_list.clear()
        self.log_text.clear()
        self.metrics_label.setText("")
        self.progress_bar.setValue(0)
        self.status_label.setText("Starting...")

        self._set_running_state(True)

        self._thread = QThread(self)
        self._worker = PipelineWorker()

        # Wiring signals
        self._worker.progress.connect(self._on_progress)
        self._worker.error.connect(self._on_error)
        self._worker.finished.connect(self._on_finished)
        self._worker.log_signal.message.connect(self._append_log)

        self._worker.configure(
            input_dir=str(input_dir),
            output_formats=output_formats,
            generate_report=generate_report,
            send_email=send_email,
        )

        # Run in background
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._thread.start()

    def _on_progress(self, stage: str, percent: int) -> None:
        self.status_label.setText(stage)
        self.progress_bar.setValue(percent)

    def _on_error(self, message: str) -> None:
        self._set_running_state(False)
        self.status_label.setText("Failed")
        self.progress_bar.setValue(0)

        QMessageBox.critical(self, "Pipeline failed", message)

        # Ensure thread resources are freed.
        if hasattr(self, "_thread") and self._thread:
            self._thread.quit()
            self._thread.wait(3000)

    def _on_finished(self, result: dict) -> None:
        self._current_result = result
        self._set_running_state(False)
        self.status_label.setText("Completed")
        self.progress_bar.setValue(100)

        generated_files: Iterable[Path] = result.get("generated_files") or []
        for p in generated_files:
            self.results_list.addItem(str(p))

        cleaned_rows = result.get("cleaned_rows", 0)
        rejected_rows = result.get("rejected_rows", 0)
        dup_rate = result.get("duplicate_rate", 0.0)
        top_reasons = result.get("top_rejection_reasons", {})
        nulls = result.get("null_ratios", {})

        # Keep diagnostics short: show top 5 null columns.
        top_nulls = sorted(nulls.items(), key=lambda kv: kv[1], reverse=True)[:5] if nulls else []
        top_nulls_text = ", ".join(f"{k}={v:.2%}" for k, v in top_nulls) if top_nulls else "n/a"

        # Pro-friendly display (avoid showing dict braces to end users).
        if top_reasons:
            items = sorted(top_reasons.items(), key=lambda kv: kv[1], reverse=True)
            top_items = items[:5]
            total = sum(count for _, count in items) or 1
            top_reasons_text = "\n".join(
                f"  - {reason}: {count} ({count / total:.1%})" for reason, count in top_items
            )
        else:
            top_reasons_text = "n/a"

        metrics_text = (
            f"Cleaned rows: {cleaned_rows}\n"
            f"Rejected rows: {rejected_rows}\n"
            f"Duplicate rate: {dup_rate:.2%}\n"
            f"Top rejection reasons:\n{top_reasons_text}\n"
            f"Top null ratios: {top_nulls_text}"
        )
        self.metrics_label.setText(metrics_text)

        if hasattr(self, "_thread") and self._thread:
            self._thread.quit()
            self._thread.wait(3000)
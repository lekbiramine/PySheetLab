from __future__ import annotations

from collections.abc import Callable
import logging
from pathlib import Path

from core.config import Config
from core.processor import DataProcessor
from core.schema import SchemaAligner
from core.validation import ValidationEngine
from diagnostics.quality import duplicate_rate, null_ratios, top_rejection_reasons
from infrastructure.email_sender import EmailSender
from infrastructure.file_loader import FileLoader
from infrastructure.output_writer import OutputWriter
from infrastructure.report_writer import ReportWriter
from infrastructure.environment import AppEnvironment
from infrastructure.logger import get_logger


ProgressCallback = Callable[[str, int], None]


def run_pipeline(
    *,
    input_dir: Path,
    output_formats: list[str],
    generate_report: bool,
    send_email: bool,
    logger: logging.Logger,
    progress_cb: ProgressCallback | None = None,
    schema: dict | None = None,
    rules: dict | None = None,
) -> dict:
    """
    Execute the excel cleaning pipeline.

    Returns a dict with generated files and basic diagnostics for UI display.
    """

    def progress(stage: str, percent: int) -> None:
        if progress_cb:
            progress_cb(stage, max(0, min(100, int(percent))))

    # Environment & components
    env = AppEnvironment()
    env.input_dir = Path(input_dir)
    env.create_dirs()

    progress("Loading config...", 5)
    if schema is not None and rules is not None:
        config = Config(schema=schema, rules=rules)
    else:
        config = Config(schema_path=env.schema_path, rules_path=env.rules_path)

    schema_aligner = SchemaAligner(logger, config.schema)
    validation_engine = ValidationEngine(logger, config.rules)

    file_loader = FileLoader(logger)
    data_processor = DataProcessor(
        logger=logger,
        schema_aligner=schema_aligner,
        validation_engine=validation_engine,
    )

    output_writer = OutputWriter(logger, base_output_dir=env.output_dir)
    report_writer = ReportWriter(logger, env.reports_dir)
    email_sender = EmailSender(logger)

    # Load files
    progress("Scanning input folder...", 10)
    supported_suffixes = {".xlsx", ".xls", ".csv"}
    files: list[Path] = [
        p for p in env.input_dir.iterdir() if p.is_file() and p.suffix.lower() in supported_suffixes
    ]
    if not files:
        raise RuntimeError(f"No supported input files found in: {env.input_dir}")

    progress(f"Loading {len(files)} file(s)...", 15)
    dfs: list = []
    for file in files:
        dfs.extend(file_loader.load(file))

    # Process
    progress("Processing data...", 45)
    cleaned_df, rejected_df = data_processor.process_multiple(dfs)

    # Write outputs per file name (keeps existing behavior)
    progress("Writing cleaned/rejected outputs...", 70)
    generated_files: list[Path] = []
    for file in files:
        paths = output_writer.write(
            cleaned_df=cleaned_df,
            rejected_df=rejected_df,
            original_filename=file.name,
            formats=output_formats,
        )
        generated_files.extend(paths)

    # Report
    report_path: Path | None = None
    if generate_report:
        progress("Generating report...", 85)
        report_path = report_writer.generate(
            cleaned_df=cleaned_df,
            rejected_df=rejected_df,
            original_filename="pipeline",
            output_format="xlsx",
        )
        if report_path:
            generated_files.append(report_path)

    # Diagnostics (used for UI display and log)
    progress("Computing diagnostics...", 92)
    top_reasons = top_rejection_reasons(df=rejected_df, logger=logger)
    nulls = null_ratios(cleaned_df, logger=logger)
    dup_rate = duplicate_rate(cleaned_df, logger=logger)

    logger.info(f"Duplicate rate: {dup_rate:.2%}")

    # Email
    if send_email and generated_files:
        progress("Sending email...", 98)
        email_sender.send(
            attachments=generated_files,
            subject="Excel Cleaning Pipeline Completed",
            body=(
                "Hello,\n\n"
                "The Excel cleaning pipeline has finished successfully.\n"
                "Attached are the generated outputs and report.\n\n"
            ),
            enable=True,
        )

    progress("Done.", 100)

    return {
        "generated_files": generated_files,
        "report_path": report_path,
        "cleaned_rows": len(cleaned_df),
        "rejected_rows": len(rejected_df),
        "top_rejection_reasons": top_reasons,
        "null_ratios": nulls,
        "duplicate_rate": dup_rate,
    }


def create_default_logger(env: AppEnvironment, *, log_name: str) -> logging.Logger:
    """
    Helper for GUI/CLI: build a logger pointed at the pipeline log directory.
    """
    # get_logger uses a file called pipeline.log, but log_name separates logger identity.
    return get_logger(env.logs_dir, log_name=log_name)


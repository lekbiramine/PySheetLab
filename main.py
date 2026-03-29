from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon

from gui.main_window import MainWindow
from infrastructure.environment import AppEnvironment
from infrastructure.logger import get_logger
from pipeline_runner import run_pipeline


def main_cli() -> None:
    # Keep the same defaults as the previous CLI script.
    config = {
        "output_formats": ["csv", "xlsx"],
        "generate_report": True,
        "send_email": True,
    }

    env = AppEnvironment()
    env.create_dirs()

    logger = get_logger(env.logs_dir, log_name="excel_pipeline_cli")
    logger.info("Pipeline started")

    result = run_pipeline(
        input_dir=env.input_dir,
        output_formats=config["output_formats"],
        generate_report=config["generate_report"],
        send_email=config["send_email"],
        logger=logger,
        progress_cb=None,
    )
    logger.info(f"Pipeline finished sucessfully: cleaned={result['cleaned_rows']} rejected={result['rejected_rows']}")


def main() -> None:
    # Optional CLI mode: `python main.py --cli`
    if "--cli" in sys.argv:
        main_cli()
        return

    app = QApplication(sys.argv)
    # Match the window/taskbar icon.
    icon_path = r"C:\Users\lekbi\Downloads\Images\pysheetlab.ico"
    icon_file = Path(icon_path)
    if icon_file.exists():
        icon = QIcon(str(icon_file))
        if not icon.isNull():
            app.setWindowIcon(icon)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
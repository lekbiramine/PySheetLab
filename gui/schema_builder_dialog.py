from __future__ import annotations

from pathlib import Path

import pandas as pd
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from gui.column_rules_widget import ColumnRulesWidget
from gui.dataframe_table_model import DataFrameTableModel
from gui.schema_state import (
    ColumnRuleState,
    apply_saved_config,
    build_schema_and_rules,
    load_json,
    load_yaml,
    save_config_files,
    states_from_dataframe,
)
from infrastructure.environment import AppEnvironment


PREVIEW_MAX_ROWS = 500

# Explicit text colors fix Windows high-contrast / dark palette: without them, Qt can
# render white WindowText on white backgrounds for labels, checkboxes, and buttons.
SCHEMA_BUILDER_STYLE = """
QDialog, QWidget#schemaBuilderRoot {
    background-color: #f4f6fa;
    color: #2d3436;
    font-size: 13px;
}
QLabel {
    color: #2d3436;
    background-color: transparent;
}
QLabel#schemaBuilderHeading {
    font-size: 18px;
    font-weight: 600;
    color: #2d3436;
}
QLabel#schemaColumnTitle {
    font-size: 15px;
    font-weight: 600;
    color: #2d3436;
}
QLabel#schemaHint {
    color: #636e72;
    font-size: 12px;
}
QLabel#schemaPathLabel {
    color: #2d3436;
    font-size: 12px;
}
QFrame#schemaCard {
    background-color: #ffffff;
    border: 1px solid #dfe6e9;
    border-radius: 10px;
}
QCheckBox {
    color: #2d3436;
    spacing: 8px;
}
QPushButton {
    background-color: #ffffff;
    color: #2d3436;
    border: 1px solid #b2bec3;
    border-radius: 8px;
    padding: 8px 14px;
    min-height: 22px;
}
QPushButton:hover {
    background-color: #eef2f7;
    border-color: #74b9ff;
    color: #2d3436;
}
QPushButton:pressed {
    background-color: #dfe6e9;
    color: #2d3436;
}
QPushButton:disabled {
    color: #b2bec3;
}
QPushButton#schemaPrimary {
    background-color: #0984e3;
    color: #ffffff;
    border: none;
    font-weight: 600;
}
QPushButton#schemaPrimary:hover {
    background-color: #0770c4;
    color: #ffffff;
}
QPushButton#schemaPrimary:pressed {
    background-color: #06579f;
    color: #ffffff;
}
QListWidget {
    background-color: #ffffff;
    color: #2d3436;
    border: 1px solid #dfe6e9;
    border-radius: 8px;
    padding: 4px;
}
QTableView, QTableWidget {
    background-color: #ffffff;
    color: #2d3436;
    border: 1px solid #dfe6e9;
    border-radius: 8px;
    gridline-color: #eceff4;
}
QHeaderView::section {
    background-color: #eef2f7;
    color: #2d3436;
    padding: 6px;
    border: none;
    border-bottom: 1px solid #dfe6e9;
}
QComboBox {
    border: 1px solid #dfe6e9;
    border-radius: 6px;
    padding: 4px 8px;
    background-color: #ffffff;
    color: #2d3436;
    min-height: 22px;
}
QComboBox QAbstractItemView {
    background-color: #ffffff;
    color: #2d3436;
    selection-background-color: #0984e3;
    selection-color: #ffffff;
}
QLineEdit, QPlainTextEdit {
    border: 1px solid #dfe6e9;
    border-radius: 6px;
    padding: 4px 8px;
    background-color: #ffffff;
    color: #2d3436;
}
QGroupBox {
    border: 1px solid #dfe6e9;
    border-radius: 8px;
    margin-top: 10px;
    padding-top: 12px;
    font-weight: 600;
    color: #2d3436;
    background-color: transparent;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: #2d3436;
}
QSplitter::handle {
    background-color: #dfe6e9;
}
"""


class SchemaBuilderDialog(QDialog):
    """
    Visual editor for config/schema.json and config/rules.yaml
    driven by a sample Excel (or CSV) file preview.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Schema & cleaning rules")
        self.setMinimumSize(1100, 720)
        self.setStyleSheet(SCHEMA_BUILDER_STYLE)
        self._apply_readable_palette()

        self._env = AppEnvironment()
        self._df: pd.DataFrame | None = None
        self._states: list[ColumnRuleState] = []
        self._current_path: Path | None = None

        self._heading = QLabel("Define how each column should be cleaned")
        self._heading.setObjectName("schemaBuilderHeading")

        self._path_label = QLabel("No file loaded")
        self._path_label.setObjectName("schemaPathLabel")
        self._path_label.setWordWrap(True)

        browse = QPushButton("Open Excel or CSV…")
        browse.clicked.connect(self._on_browse)
        load_proj = QPushButton("Load project config")
        load_proj.setToolTip(f"Merge {self._env.schema_path.name} + {self._env.rules_path.name} into the columns below")
        load_proj.clicked.connect(self._on_load_project_config)

        top_row = QHBoxLayout()
        top_row.addWidget(self._heading, 1)
        top_row.addWidget(browse)
        top_row.addWidget(load_proj)

        self._sheet_label = QLabel("Sheet:")
        self._sheet_combo = QComboBox()
        self._sheet_combo.setVisible(False)
        self._sheet_label.setVisible(False)
        self._sheet_combo.currentIndexChanged.connect(self._on_sheet_changed)

        path_row = QHBoxLayout()
        path_row.addWidget(self._path_label, 1)
        path_row.addWidget(self._sheet_label)
        path_row.addWidget(self._sheet_combo)

        self._table = QTableView()
        self._table.setAlternatingRowColors(True)
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table_model = DataFrameTableModel()
        self._table.setModel(self._table_model)

        self._column_list = QListWidget()
        self._column_list.currentRowChanged.connect(self._on_column_selected)

        self._rules = ColumnRulesWidget()

        left_card = QFrame()
        left_card.setObjectName("schemaCard")
        left_l = QVBoxLayout(left_card)
        left_l.addWidget(QLabel("Preview (first rows)"))
        left_l.addWidget(self._table, 1)

        right_card = QFrame()
        right_card.setObjectName("schemaCard")
        right_l = QVBoxLayout(right_card)
        col_header = QLabel("Columns")
        col_header.setStyleSheet("font-weight: 600;")
        right_l.addWidget(col_header)
        right_l.addWidget(self._column_list, 1)
        right_l.addWidget(self._rules, 2)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(left_card)
        splitter.addWidget(right_card)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        save_btn = QPushButton("Save to project config")
        save_btn.setObjectName("schemaPrimary")
        save_btn.setToolTip(f"Write {self._env.schema_path} and {self._env.rules_path}")
        save_btn.clicked.connect(self._on_save)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        # Close only — saving is explicit via Save button
        btn_row = QHBoxLayout()
        btn_row.addWidget(save_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(buttons)

        root = QWidget()
        root.setObjectName("schemaBuilderRoot")
        layout = QVBoxLayout(root)
        layout.addLayout(top_row)
        layout.addLayout(path_row)
        layout.addWidget(splitter, 1)
        layout.addLayout(btn_row)

        outer = QVBoxLayout(self)
        outer.addWidget(root)

        self._maybe_autoload_input_sample()

    def _apply_readable_palette(self) -> None:
        """Ensure labels/checkboxes/buttons are readable on Windows (palette vs stylesheet)."""
        p = self.palette()
        text = QColor("#2d3436")
        p.setColor(QPalette.ColorRole.WindowText, text)
        p.setColor(QPalette.ColorRole.Text, text)
        p.setColor(QPalette.ColorRole.ButtonText, text)
        self.setPalette(p)

    def _maybe_autoload_input_sample(self) -> None:
        """If input folder has one spreadsheet, offer quick start."""
        inp = self._env.input_dir
        if not inp.is_dir():
            return
        candidates = sorted(
            p for p in inp.iterdir() if p.suffix.lower() in {".xlsx", ".xls", ".csv"} and p.is_file()
        )
        if len(candidates) == 1:
            self._load_file(candidates[0])

    def _on_browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open spreadsheet",
            str(self._env.input_dir),
            "Spreadsheets (*.xlsx *.xls *.csv);;All files (*.*)",
        )
        if path:
            self._load_file(Path(path))

    def _load_file(self, path: Path) -> None:
        self._current_path = path
        self._path_label.setText(str(path.resolve()))
        suffix = path.suffix.lower()

        try:
            if suffix == ".csv":
                self._sheet_combo.clear()
                self._sheet_combo.setVisible(False)
                self._sheet_label.setVisible(False)
                self._df = pd.read_csv(path)
            elif suffix in (".xlsx", ".xls"):
                xl = pd.ExcelFile(path)
                names = xl.sheet_names
                self._sheet_combo.blockSignals(True)
                self._sheet_combo.clear()
                self._sheet_combo.addItems(names)
                multi = len(names) > 1
                self._sheet_combo.setVisible(multi)
                self._sheet_label.setVisible(multi)
                self._sheet_combo.blockSignals(False)
                sheet = names[0]
                self._df = pd.read_excel(path, sheet_name=sheet)
            else:
                QMessageBox.warning(self, "Unsupported", f"Unsupported file type: {suffix}")
                return
        except Exception as e:
            QMessageBox.critical(self, "Could not load file", str(e))
            return

        self._states = states_from_dataframe(self._df)
        self._populate_column_list()
        self._refresh_preview()
        self._select_column(0)

    def _on_sheet_changed(self, index: int) -> None:
        if self._current_path is None or index < 0:
            return
        suffix = self._current_path.suffix.lower()
        if suffix not in (".xlsx", ".xls"):
            return
        name = self._sheet_combo.itemText(index)
        try:
            self._df = pd.read_excel(self._current_path, sheet_name=name)
        except Exception as e:
            QMessageBox.critical(self, "Could not load sheet", str(e))
            return
        self._states = states_from_dataframe(self._df)
        self._populate_column_list()
        self._refresh_preview()
        self._select_column(0)

    def _populate_column_list(self) -> None:
        self._column_list.clear()
        for st in self._states:
            item = QListWidgetItem(st.original_header)
            self._column_list.addItem(item)

    def _refresh_preview(self) -> None:
        if self._df is None:
            self._table_model.set_dataframe(pd.DataFrame())
            return
        self._table_model.set_dataframe(self._df.head(PREVIEW_MAX_ROWS))

    def _select_column(self, row: int) -> None:
        if row < 0 or row >= len(self._states):
            return
        self._column_list.blockSignals(True)
        self._column_list.setCurrentRow(row)
        self._column_list.blockSignals(False)
        self._rules.set_state(self._states[row])

    def _on_column_selected(self, row: int) -> None:
        if row < 0 or row >= len(self._states):
            return
        self._rules.set_state(self._states[row])

    def _on_load_project_config(self) -> None:
        if not self._states:
            QMessageBox.information(self, "No columns", "Open a spreadsheet first.")
            return
        sp, rp = self._env.schema_path, self._env.rules_path
        if not sp.is_file() or not rp.is_file():
            QMessageBox.warning(
                self,
                "Missing config",
                f"Expected both:\n{sp}\n{rp}",
            )
            return
        try:
            schema = load_json(sp)
            rules = load_yaml(rp)
            apply_saved_config(self._states, schema, rules)
        except Exception as e:
            QMessageBox.critical(self, "Could not load config", str(e))
            return
        row = self._column_list.currentRow()
        if row < 0:
            row = 0
        self._rules.set_state(self._states[row])
        QMessageBox.information(self, "Loaded", "Project schema and rules were merged into the column list.")

    def _on_save(self) -> None:
        if not self._states:
            QMessageBox.information(self, "Nothing to save", "Open a spreadsheet and configure columns first.")
            return
        for i in range(len(self._states)):
            self._select_column(i)
            err = self._rules.validate_current()
            if err:
                QMessageBox.warning(self, "Check column rules", err)
                return

        try:
            schema, rules = build_schema_and_rules(self._states)
        except ValueError as e:
            QMessageBox.warning(self, "Cannot save", str(e))
            return
        try:
            save_config_files(schema, rules, schema_path=self._env.schema_path, rules_path=self._env.rules_path)
        except OSError as e:
            QMessageBox.critical(self, "Save failed", str(e))
            return

        QMessageBox.information(
            self,
            "Saved",
            f"Wrote:\n{self._env.schema_path}\n{self._env.rules_path}\n\n"
            "Run the pipeline as usual; it will use these settings.",
        )

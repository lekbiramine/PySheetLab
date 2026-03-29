from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.schema import normalize_column_name
from gui.schema_state import ColumnRuleState, validate_column_state


class ColumnRulesWidget(QWidget):
    """Edit validation rules for one column."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state: ColumnRuleState | None = None
        self._block = False

        self._title = QLabel("Select a column")
        self._title.setObjectName("schemaColumnTitle")

        self._norm_hint = QLabel("")
        self._norm_hint.setObjectName("schemaHint")
        self._norm_hint.setWordWrap(True)

        self._canonical = QLineEdit()
        self._canonical.setPlaceholderText("e.g. invoice_id")
        self._canonical.textChanged.connect(self._on_field_changed)

        self._required = QCheckBox("Required column (must be present & non-empty in output)")
        self._required.stateChanged.connect(self._on_field_changed)

        self._type = QComboBox()
        self._type.addItems(["string", "numeric", "datetime", "categorical"])
        self._type.currentTextChanged.connect(self._on_type_changed)

        self._allow_null = QCheckBox("Allow empty cells (null / blank)")
        self._allow_null.stateChanged.connect(self._on_field_changed)

        self._allow_future = QCheckBox("Allow future dates")
        self._allow_future.setChecked(True)
        self._allow_future.stateChanged.connect(self._on_field_changed)

        self._min_edit = QLineEdit()
        self._min_edit.setPlaceholderText("Optional")
        self._min_edit.textChanged.connect(self._on_field_changed)

        self._max_edit = QLineEdit()
        self._max_edit.setPlaceholderText("Optional")
        self._max_edit.textChanged.connect(self._on_field_changed)

        self._allowed_text = QPlainTextEdit()
        self._allowed_text.setPlaceholderText("One allowed value per line, e.g.\nPaid\nPending")
        self._allowed_text.setMaximumHeight(100)
        self._allowed_text.textChanged.connect(self._on_field_changed)

        self._alias_table = QTableWidget(0, 2)
        self._alias_table.setHorizontalHeaderLabels(["Alias (as in file)", "Canonical value"])
        self._alias_table.horizontalHeader().setStretchLastSection(True)
        self._alias_table.itemChanged.connect(self._on_field_changed)

        add_alias = QPushButton("Add alias row")
        add_alias.clicked.connect(self._add_alias_row)
        del_alias = QPushButton("Remove selected")
        del_alias.clicked.connect(self._remove_alias_rows)

        alias_btns = QHBoxLayout()
        alias_btns.addWidget(add_alias)
        alias_btns.addWidget(del_alias)
        alias_btns.addStretch(1)

        # Type-specific groups
        self._numeric_box = QGroupBox("Numeric limits")
        num_form = QFormLayout()
        num_form.addRow("Minimum:", self._min_edit)
        num_form.addRow("Maximum:", self._max_edit)
        self._numeric_box.setLayout(num_form)

        self._datetime_box = QGroupBox("Date rules")
        dt_layout = QVBoxLayout()
        dt_layout.addWidget(self._allow_future)
        self._datetime_box.setLayout(dt_layout)

        self._cat_box = QGroupBox("Categories")
        cat_layout = QVBoxLayout()
        cat_layout.addWidget(QLabel("Allowed values"))
        cat_layout.addWidget(self._allowed_text)
        cat_layout.addLayout(alias_btns)
        cat_layout.addWidget(self._alias_table)
        self._cat_box.setLayout(cat_layout)

        form = QFormLayout()
        form.addRow(self._title)
        form.addRow(self._norm_hint)
        form.addRow("Canonical name:", self._canonical)
        form.addRow(self._required)
        form.addRow("Data type:", self._type)
        form.addRow(self._allow_null)

        outer = QVBoxLayout()
        outer.addLayout(form)
        outer.addWidget(self._numeric_box)
        outer.addWidget(self._datetime_box)
        outer.addWidget(self._cat_box)
        outer.addStretch(1)
        self.setLayout(outer)

        self._refresh_type_visibility()

    def _on_field_changed(self, *args: object) -> None:  # noqa: ARG002
        if self._block:
            return
        self._sync_state_from_ui()

    def _on_type_changed(self, _: str) -> None:
        self._refresh_type_visibility()
        self._on_field_changed()

    def _refresh_type_visibility(self) -> None:
        t = self._type.currentText()
        self._numeric_box.setVisible(t == "numeric")
        self._datetime_box.setVisible(t == "datetime")
        self._cat_box.setVisible(t == "categorical")

    def _add_alias_row(self) -> None:
        r = self._alias_table.rowCount()
        self._alias_table.insertRow(r)
        self._alias_table.setItem(r, 0, QTableWidgetItem(""))
        self._alias_table.setItem(r, 1, QTableWidgetItem(""))
        self._on_field_changed()

    def _remove_alias_rows(self) -> None:
        rows = {idx.row() for idx in self._alias_table.selectedIndexes()}
        for r in sorted(rows, reverse=True):
            self._alias_table.removeRow(r)
        self._on_field_changed()

    def set_state(self, state: ColumnRuleState) -> None:
        self._block = True
        self._state = state
        self._title.setText(f"Column: {state.original_header}")
        self._norm_hint.setText(
            f"Normalized from file: “{normalize_column_name(state.original_header)}”"
        )
        self._canonical.setText(state.canonical_name)
        self._required.setChecked(state.required)
        self._type.setCurrentText(state.rule_type)
        self._allow_null.setChecked(state.allow_null)
        self._allow_future.setChecked(state.allow_future)
        self._min_edit.setText("" if state.min_val is None else str(state.min_val))
        self._max_edit.setText("" if state.max_val is None else str(state.max_val))
        self._allowed_text.setPlainText("\n".join(state.allowed_values))

        self._alias_table.blockSignals(True)
        self._alias_table.setRowCount(0)
        for alias, val in state.value_aliases.items():
            r = self._alias_table.rowCount()
            self._alias_table.insertRow(r)
            self._alias_table.setItem(r, 0, QTableWidgetItem(alias))
            self._alias_table.setItem(r, 1, QTableWidgetItem(val))
        self._alias_table.blockSignals(False)

        self._block = False
        self._refresh_type_visibility()

    def _sync_state_from_ui(self) -> None:
        if self._state is None:
            return
        st = self._state
        st.canonical_name = self._canonical.text().strip() or normalize_column_name(st.original_header)
        st.required = self._required.isChecked()
        st.rule_type = self._type.currentText()
        st.allow_null = self._allow_null.isChecked()
        st.allow_future = self._allow_future.isChecked()
        st.min_val = self._parse_optional_float(self._min_edit.text())
        st.max_val = self._parse_optional_float(self._max_edit.text())
        lines = [ln.strip() for ln in self._allowed_text.toPlainText().splitlines() if ln.strip()]
        st.allowed_values = lines
        aliases: dict[str, str] = {}
        for row in range(self._alias_table.rowCount()):
            a_item = self._alias_table.item(row, 0)
            v_item = self._alias_table.item(row, 1)
            a = (a_item.text() if a_item else "").strip()
            v = (v_item.text() if v_item else "").strip()
            if a and v:
                aliases[a] = v
        st.value_aliases = aliases

    @staticmethod
    def _parse_optional_float(s: str) -> float | None:
        s = s.strip()
        if not s:
            return None
        try:
            return float(s)
        except ValueError:
            return None

    def sync_to_state(self) -> None:
        self._sync_state_from_ui()

    def validate_current(self) -> str | None:
        """Return error message or None if OK."""
        if self._state is None:
            return None
        self._sync_state_from_ui()
        st = self._state
        for label, field in (("Minimum", self._min_edit), ("Maximum", self._max_edit)):
            t = field.text().strip()
            if t:
                try:
                    float(t)
                except ValueError:
                    return f"Column “{st.original_header}”: {label} must be a number or empty."
        return validate_column_state(st)

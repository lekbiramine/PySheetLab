from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from core.schema import normalize_column_name


def _norm_schema_aliases(raw: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in (raw or {}).items():
        out[normalize_column_name(str(k))] = normalize_column_name(str(v))
    return out


def _norm_required_list(cols: list[Any]) -> list[str]:
    return [normalize_column_name(str(c)) for c in (cols or [])]


@dataclass
class ColumnRuleState:
    """Per-column settings for schema + rules.yaml."""

    original_header: str
    canonical_name: str
    required: bool = True
    rule_type: str = "string"  # string | numeric | datetime | categorical
    allow_null: bool = False
    allow_future: bool = True
    min_val: float | None = None
    max_val: float | None = None
    allowed_values: list[str] = field(default_factory=list)
    value_aliases: dict[str, str] = field(default_factory=dict)

    @staticmethod
    def default_for_header(header: str) -> ColumnRuleState:
        n = normalize_column_name(str(header))
        return ColumnRuleState(original_header=str(header), canonical_name=n)

    def to_rule_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"type": self.rule_type, "allow_null": self.allow_null}
        if self.rule_type == "numeric":
            if self.min_val is not None:
                d["min"] = self.min_val
            if self.max_val is not None:
                d["max"] = self.max_val
        elif self.rule_type == "datetime":
            d["allow_future"] = self.allow_future
        elif self.rule_type == "categorical":
            d["allowed_values"] = list(self.allowed_values)
            if self.value_aliases:
                d["aliases"] = dict(self.value_aliases)
        return d

    @classmethod
    def from_rule_dict(cls, header: str, canonical: str, d: dict[str, Any]) -> ColumnRuleState:
        st = cls(original_header=header, canonical_name=canonical)
        st.rule_type = str(d.get("type", "string"))
        st.allow_null = bool(d.get("allow_null", False))
        st.allow_future = bool(d.get("allow_future", True))
        st.min_val = d.get("min")
        st.max_val = d.get("max")
        if st.min_val is not None:
            st.min_val = float(st.min_val)
        if st.max_val is not None:
            st.max_val = float(st.max_val)
        st.allowed_values = [str(x) for x in d.get("allowed_values") or []]
        aliases = d.get("aliases") or {}
        st.value_aliases = {str(k): str(v) for k, v in aliases.items()}
        return st


def states_from_dataframe(df: pd.DataFrame) -> list[ColumnRuleState]:
    return [ColumnRuleState.default_for_header(c) for c in df.columns]


def apply_saved_config(
    states: list[ColumnRuleState],
    schema: dict[str, Any],
    rules: dict[str, Any],
) -> None:
    aliases = _norm_schema_aliases(schema.get("aliases") or {})
    required_set = set(_norm_required_list(schema.get("required_columns") or []))

    for st in states:
        n = normalize_column_name(st.original_header)
        canon = aliases.get(n, n)
        st.canonical_name = canon
        st.required = canon in required_set
        raw = rules.get(canon)
        if isinstance(raw, dict):
            merged = ColumnRuleState.from_rule_dict(st.original_header, canon, raw)
            st.rule_type = merged.rule_type
            st.allow_null = merged.allow_null
            st.allow_future = merged.allow_future
            st.min_val = merged.min_val
            st.max_val = merged.max_val
            st.allowed_values = merged.allowed_values
            st.value_aliases = merged.value_aliases


def build_schema_and_rules(
    states: list[ColumnRuleState],
) -> tuple[dict[str, Any], dict[str, Any]]:
    seen_canonical: set[str] = set()
    for st in states:
        c = normalize_column_name(st.canonical_name)
        if c in seen_canonical:
            raise ValueError(f"Duplicate canonical column name: {c}")
        seen_canonical.add(c)

    schema_aliases: dict[str, str] = {}
    required_columns: list[str] = []

    for st in states:
        n = normalize_column_name(st.original_header)
        canon = normalize_column_name(st.canonical_name)
        if n != canon:
            schema_aliases[n] = canon
        if st.required:
            required_columns.append(canon)

    schema: dict[str, Any] = {"required_columns": required_columns}
    if schema_aliases:
        schema["aliases"] = schema_aliases

    rules: dict[str, Any] = {}
    for st in states:
        canon = normalize_column_name(st.canonical_name)
        rules[canon] = st.to_rule_dict()

    return schema, rules


def load_json(path: Path) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_yaml(path: Path) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def save_config_files(
    schema: dict[str, Any],
    rules: dict[str, Any],
    *,
    schema_path: Path,
    rules_path: Path,
) -> None:
    schema_path.parent.mkdir(parents=True, exist_ok=True)
    rules_path.parent.mkdir(parents=True, exist_ok=True)
    with open(schema_path, "w", encoding="utf-8") as f:
        json.dump(schema, f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(rules_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(
            rules,
            f,
            default_flow_style=False,
            allow_unicode=True,
            sort_keys=False,
        )


def validate_column_state(st: ColumnRuleState) -> str | None:
    """Return an error message or None if the column rules are consistent."""
    if st.rule_type == "categorical" and not st.allowed_values:
        return f"Column “{st.original_header}”: add at least one allowed value for categorical type."
    if st.rule_type == "numeric":
        if st.min_val is not None and st.max_val is not None and st.min_val > st.max_val:
            return f"Column “{st.original_header}”: minimum cannot be greater than maximum."
    return None

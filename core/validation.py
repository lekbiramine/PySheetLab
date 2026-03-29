import pandas as pd
from logging import Logger
import re


class ValidationEngine:
    """
    Apply validation rules from rules.yaml.

    Returns:
        cleaned_df
        rejected_df (with rejection_reason column)
    """

    def __init__(self, logger: Logger, rules: dict) -> None:
        self.logger = logger
        self.rules = rules

    def validate(self, df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:

        df = df.copy()
        df["rejection_reason"] = ""

        if "invoice_id" in df.columns:
            df["invoice_id"] = df["invoice_id"].apply(self._normalize_invoice_id)

        for column, rule in self.rules.items():

            if column not in df.columns:
                self.logger.warning(f"Column '{column}' not found in dataframe.")
                continue

            # 1️⃣ NULL RULE
            self._apply_null_rule(df, column, rule)

            # 2️⃣ TYPE-SPECIFIC RULES
            rule_type = rule.get("type")

            if rule_type == "numeric":
                self._apply_numeric_rule(df, column, rule)

            elif rule_type == "datetime":
                self._apply_datetime_rule(df, column, rule)

            elif rule_type == "categorical":
                self._apply_categorical_rule(df, column, rule)

        rejected_df = df[df["rejection_reason"] != ""].copy()
        cleaned_df = df[df["rejection_reason"] == ""].copy()

        cleaned_df.drop(columns=["rejection_reason"], inplace=True)

        self.logger.info(
            f"Validation finished | Clean: {len(cleaned_df)} | Rejected: {len(rejected_df)}"
        )

        return cleaned_df, rejected_df
    
    @staticmethod
    def _normalize_invoice_id(invoice_id: str) -> str:
        
        if pd.isna(invoice_id) or str(invoice_id).strip() == "":
            return None
        
        invoice_str = str(invoice_id)

        digits = re.findall(r"\d+", invoice_str)

        if not digits:
            return None
        
        number = int(digits[0])

        return f"INV-{number:05d}"

    # ==========================================================
    # RULE IMPLEMENTATIONS
    # ==========================================================

    def _apply_null_rule(self, df: pd.DataFrame, column: str, rule: dict) -> None:

        if rule.get("allow_null", True):
            return

        mask = df[column].isna() | (
            df[column].astype(str).str.strip() == ""
        )

        df.loc[mask, "rejection_reason"] += f"{column}_null;"

    # ----------------------------------------------------------

    def _apply_numeric_rule(self, df: pd.DataFrame, column: str, rule: dict) -> None:

        # Clean common numeric formatting issues
        df[column] = (
            df[column]
            .astype(str)
            .str.replace(",", "", regex=False)
            .str.replace("$", "", regex=False)
            .str.strip()
        )

        df[column] = pd.to_numeric(df[column], errors="coerce")

        if "min" in rule:
            mask_min = df[column] < rule["min"]
            df.loc[mask_min, "rejection_reason"] += f"{column}_below_min;"

        if "max" in rule:
            mask_max = df[column] > rule["max"]
            df.loc[mask_max, "rejection_reason"] += f"{column}_above_max;"

    # ----------------------------------------------------------

    def _apply_datetime_rule(self, df: pd.DataFrame, column: str, rule: dict) -> None:

        df[column] = pd.to_datetime(
            df[column],
            errors="coerce"
        )

        # Reject invalid dates if null not allowed
        if not rule.get("allow_null", True):
            mask_null = df[column].isna()
            df.loc[mask_null, "rejection_reason"] += f"{column}_invalid_date;"

        # Reject future dates if not allowed
        if not rule.get("allow_future", True):
            mask_future = df[column] > pd.Timestamp.today()
            df.loc[mask_future, "rejection_reason"] += f"{column}_future;"

    # ----------------------------------------------------------

    def _apply_categorical_rule(self, df: pd.DataFrame, column: str, rule: dict) -> None:

        allowed_values = rule.get("allowed_values")
        aliases = rule.get("aliases", {})

        # Only validate if allowed_values is defined
        if not allowed_values:
            self.logger.warning(
                f"Column '{column}' has categorical type but no allowed_values defined."
            )
            return

        # Normalize allowed_values to lowercase for safe comparison
        allowed = {str(v).lower() for v in allowed_values}

        # Normalize aliases to lowercase keys mapping to canonical values
        alias_map = {str(k).lower(): str(v) for k, v in aliases.items()}

        # Function to map value
        def map_value(val):

            val_str = str(val).lower()

            if val_str in allowed:

                for orig in allowed_values:
                    if str(orig).lower() == val_str:
                        return orig
                    
            elif val_str in alias_map:
                return alias_map[val_str]
            
            else:
                return None
        
        df[column] = df[column].apply(map_value)

        mask = df[column].isnull()
        df.loc[mask, "rejection_reason"] += f"{column}_invalid;"
import pandas as pd
from collections import Counter
from logging import Logger

# ----------------------------

def null_ratios(df: pd.DataFrame, logger: Logger | None = None) -> dict[str, float]:
    """
    Calculate null ratio for each column in the dataframe.
    Returns: {column_name: null_fraction}
    """
    if df.empty:
        return {}
    
    ratios = df.isna().mean().to_dict()

    if logger:
        top_nulls = sorted(ratios.items(), key=lambda kv: kv[1], reverse=True)[:10]
        if top_nulls:
            top_nulls_text = ", ".join(f"{col}={r:.2%}" for col, r in top_nulls)
            logger.info(f"Null ratios per column (top 10): {top_nulls_text}")
        else:
            logger.info("Null ratios per column: n/a")
    
    return ratios

# ----------------------------

def duplicate_rate(df: pd.DataFrame, subset: list[str] | None = None, logger: Logger | None = None) -> float:
    """
    compute fraction of duplicate row.
    subset: list of columns to check duplicates on (optional)
    Returns float between 0.0 and 1.0
    """
    if df.empty:
        return 0.0
    
    rate = df.duplicated(subset=subset).mean()
    
    return rate

# ----------------------------

def top_rejection_reasons(df: pd.DataFrame, top_n: int = 10, logger: Logger | None = None) -> dict[str, int]:
    """
    Return top N rejection reasons.
    Handles multiple reasons per row separated by semicolon.
    """
    if df.empty or "rejection_reason" not in df.columns:
        return {}
    
    all_reasons = df["rejection_reason"].dropna().str.split(";").explode()
    all_reasons = all_reasons[all_reasons != ""]

    counter = Counter(all_reasons)
    top_reasons = dict(counter.most_common(top_n))

    if logger:
        total = sum(counter.values()) or 1
        top_reasons_text = ", ".join(
            f"{reason}={count} ({count / total:.1%})"
            for reason, count in top_reasons.items()
        )
        logger.info(f"Top rejection reasons (top {top_n}): {top_reasons_text}")
    
    return top_reasons
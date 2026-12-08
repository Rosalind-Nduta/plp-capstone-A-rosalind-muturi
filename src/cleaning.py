"""Reusable, logged cleaning for the Olist capstone's source tables."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd


def clean_data(
    frame: pd.DataFrame,
    table_name: str,
    *,
    key_columns: Iterable[str] = (),
    required_columns: Iterable[str] = (),
    date_columns: Iterable[str] = (),
    numeric_columns: Iterable[str] = (),
    nonnegative_columns: Iterable[str] = (),
    normalized_columns: Iterable[str] = (),
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Return a cleaned copy and a compact, value-free audit log."""
    cleaned = frame.copy()
    rows_in = len(cleaned)
    missing_before = int(cleaned.isna().sum().sum())
    duplicates_removed = int(cleaned.duplicated().sum())
    cleaned = cleaned.drop_duplicates().copy()
    keys = [column for column in key_columns if column in cleaned.columns]
    duplicate_key_rows = int(cleaned.duplicated(keys).sum()) if keys else 0
    repeated_key_group_rows = int(cleaned.duplicated(keys, keep=False).sum()) if keys else 0

    for column in normalized_columns:
        if column in cleaned.columns:
            values = cleaned[column].astype("string").str.strip()
            cleaned[column] = values.mask(values.eq(""), pd.NA)

    invalid_dates: dict[str, int] = {}
    for column in date_columns:
        if column in cleaned.columns:
            original = cleaned[column]
            parsed = pd.to_datetime(original, errors="coerce")
            invalid_dates[column] = int((original.notna() & parsed.isna()).sum())
            cleaned[column] = parsed

    invalid_numeric: dict[str, int] = {}
    for column in numeric_columns:
        if column in cleaned.columns:
            original = cleaned[column]
            converted = pd.to_numeric(original, errors="coerce")
            invalid_numeric[column] = int((original.notna() & converted.isna()).sum())
            cleaned[column] = converted

    negative_values: dict[str, int] = {}
    for column in nonnegative_columns:
        if column in cleaned.columns:
            negative = cleaned[column].lt(0).fillna(False)
            negative_values[column] = int(negative.sum())
            cleaned.loc[negative, column] = pd.NA

    required = [column for column in required_columns if column in cleaned.columns]
    required_rows_removed = 0
    if required:
        missing_required = cleaned[required].isna().any(axis=1)
        required_rows_removed = int(missing_required.sum())
        cleaned = cleaned.loc[~missing_required].copy()

    log: dict[str, object] = {
        "table": table_name,
        "rows_before": rows_in,
        "exact_duplicates_removed": duplicates_removed,
        "business_key_columns": ", ".join(keys),
        "duplicate_business_key_rows": duplicate_key_rows,
        "rows_in_repeated_business_key_groups": repeated_key_group_rows,
        "rows_missing_required_removed": required_rows_removed,
        "invalid_dates_by_column": invalid_dates,
        "invalid_numeric_by_column": invalid_numeric,
        "negative_values_nulled_by_column": negative_values,
        "missing_cells_before": missing_before,
        "missing_cells_after": int(cleaned.isna().sum().sum()),
        "rows_after": len(cleaned),
    }
    return cleaned.reset_index(drop=True), log
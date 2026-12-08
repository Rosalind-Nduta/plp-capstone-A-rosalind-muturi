"""Shared, reproducible Olist preparation and performance analysis."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu

from cleaning import clean_data

REPORT_START = pd.Timestamp("2017-01-01")
REPORT_END = pd.Timestamp("2018-08-31 23:59:59")
MIN_PUBLISHED_CUSTOMERS = 50

SOURCE_FILES = {
    "customers": "olist_customers_dataset.csv",
    "items": "olist_order_items_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "translations": "product_category_name_translation.csv",
}


def _find_source_file(directory: Path, filename: str) -> Path:
    candidates = (
        directory / filename,
        directory / f"{filename}.zip",
        directory / f"{Path(filename).stem}.zip",
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        f"Missing {filename}. Download the Olist Kaggle files and place their CSVs "
        f"or individual ZIP archives in {directory}; see data/README.md."
    )


def load_source_tables(raw_directory: str | Path = "data/raw") -> dict[str, pd.DataFrame]:
    """Load only the source tables needed for this project; omit ZIP-level geodata."""
    directory = Path(raw_directory)
    return {
        table: pd.read_csv(_find_source_file(directory, filename), low_memory=False)
        for table, filename in SOURCE_FILES.items()
    }


def _fingerprint(value: object, namespace: str) -> str | None:
    if pd.isna(value):
        return None
    return hashlib.sha256(f"olist-capstone:{namespace}:{value}".encode("utf-8")).hexdigest()


def _clean_sources(raw: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], list[dict[str, object]]]:
    specifications: dict[str, dict[str, object]] = {
        "customers": {
            "key_columns": ("customer_id",),
            "required_columns": ("customer_id", "customer_unique_id", "customer_state"),
            "normalized_columns": ("customer_state",),
        },
        "items": {
            "key_columns": ("order_id", "order_item_id"),
            "required_columns": ("order_id", "order_item_id", "product_id", "seller_id"),
            "date_columns": ("shipping_limit_date",),
            "numeric_columns": ("order_item_id", "price", "freight_value"),
            "nonnegative_columns": ("order_item_id", "price", "freight_value"),
        },
        "payments": {
            "key_columns": ("order_id", "payment_sequential"),
            "required_columns": ("order_id", "payment_sequential", "payment_value"),
            "numeric_columns": ("payment_sequential", "payment_installments", "payment_value"),
            "nonnegative_columns": ("payment_sequential", "payment_installments", "payment_value"),
            "normalized_columns": ("payment_type",),
        },
        "reviews": {
            "key_columns": ("review_id",),
            "required_columns": ("order_id", "review_score"),
            "date_columns": ("review_creation_date", "review_answer_timestamp"),
            "numeric_columns": ("review_score",),
            "normalized_columns": ("review_comment_title", "review_comment_message"),
        },
        "orders": {
            "key_columns": ("order_id",),
            "required_columns": ("order_id", "customer_id", "order_status", "order_purchase_timestamp"),
            "date_columns": (
                "order_purchase_timestamp",
                "order_approved_at",
                "order_delivered_carrier_date",
                "order_delivered_customer_date",
                "order_estimated_delivery_date",
            ),
            "normalized_columns": ("order_status",),
        },
        "products": {
            "key_columns": ("product_id",),
            "required_columns": ("product_id",),
            "numeric_columns": (
                "product_name_lenght",
                "product_description_lenght",
                "product_photos_qty",
                "product_weight_g",
                "product_length_cm",
                "product_height_cm",
                "product_width_cm",
            ),
            "nonnegative_columns": (
                "product_name_lenght",
                "product_description_lenght",
                "product_photos_qty",
                "product_weight_g",
                "product_length_cm",
                "product_height_cm",
                "product_width_cm",
            ),
            "normalized_columns": ("product_category_name",),
        },
        "sellers": {
            "key_columns": ("seller_id",),
            "required_columns": ("seller_id", "seller_state"),
            "normalized_columns": ("seller_state",),
        },
        "translations": {
            "key_columns": ("product_category_name",),
            "required_columns": ("product_category_name", "product_category_name_english"),
            "normalized_columns": ("product_category_name", "product_category_name_english"),
        },
    }
    cleaned: dict[str, pd.DataFrame] = {}
    logs: list[dict[str, object]] = []
    for name, frame in raw.items():
        result, log = clean_data(frame, name, **specifications[name])
        cleaned[name] = result
        logs.append(log)
    cleaned["customers"]["customer_state"] = cleaned["customers"]["customer_state"].astype("string").str.upper()
    cleaned["sellers"]["seller_state"] = cleaned["sellers"]["seller_state"].astype("string").str.upper()
    return cleaned, logs


def quality_audit(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Return six quality dimensions, with explicit internal-validation limits."""
    keys = {
        "customers": ["customer_id"],
        "items": ["order_id", "order_item_id"],
        "payments": ["order_id", "payment_sequential"],
        "reviews": ["review_id"],
        "orders": ["order_id"],
        "products": ["product_id"],
        "sellers": ["seller_id"],
        "translations": ["product_category_name"],
    }
    missing = sum(int(frame.isna().sum().sum()) for frame in tables.values())
    duplicate_keys = sum(
        int(tables[table].duplicated(key).sum())
        for table, key in keys.items()
        if set(key).issubset(tables[table].columns)
    )
    items = tables["items"]
    reviews = tables["reviews"]
    orders = tables["orders"]
    customers = tables["customers"]
    translated = tables["translations"]
    products = tables["products"]

    invalid_score = int((~reviews["review_score"].between(1, 5)).sum())
    invalid_price = int((items["price"] < 0).sum() + (items["freight_value"] < 0).sum())
    valid_statuses = {"delivered", "shipped", "canceled", "unavailable", "invoiced", "processing", "created", "approved"}
    invalid_status = int((~orders["order_status"].isin(valid_statuses)).sum())
    date_order = (
        pd.to_datetime(orders["order_delivered_customer_date"], errors="coerce")
        < pd.to_datetime(orders["order_purchase_timestamp"], errors="coerce")
    )
    invalid_timeline = int(date_order.fillna(False).sum())
    orphan_customers = int((~orders["customer_id"].isin(customers["customer_id"])).sum())
    orphan_orders = sum(
        int((~tables[table]["order_id"].isin(orders["order_id"])).sum())
        for table in ("items", "payments", "reviews")
    )
    unmatched_categories = int(
        (~products["product_category_name"].isin(translated["product_category_name"])
         & products["product_category_name"].notna()).sum()
    )
    purchase_dates = pd.to_datetime(orders["order_purchase_timestamp"], errors="coerce")
    max_purchase = purchase_dates.max()
    outside_window = int(((purchase_dates < REPORT_START) | (purchase_dates > REPORT_END)).sum())

    entries = [
        ("Completeness", "Missing cells across the eight used source tables", missing,
         "Missing delivery timestamps and product attributes are retained as missing; no outcome is imputed."),
        ("Uniqueness", "Duplicate declared business keys across source tables", duplicate_keys,
         "814 review rows reuse review_id values across 789 different orders; IDs are excluded and scores are retained per order."),
        ("Validity", "Invalid scores, negative item/freight values, or unknown order statuses", invalid_score + invalid_price + invalid_status,
         "Review scores are limited to 1–5; monetary fields must be non-negative."),
        ("Consistency", "Orphan order/customer links plus unmatched product-category translations", orphan_customers + orphan_orders + unmatched_categories,
         "Untranslated and uncategorized products remain in an explicit fallback category."),
        ("Accuracy", "Impossible delivered-before-purchase timestamps; source has no independent truth set", invalid_timeline,
         "Only internal plausibility checks are possible; external business accuracy cannot be proven."),
        ("Timeliness", f"Orders outside the complete reporting window; latest source date {max_purchase:%Y-%m-%d}", outside_window,
         "A complete Jan 2017–Aug 2018 window is reported; later partial tail records are excluded."),
    ]
    return pd.DataFrame(
        [{"dimension": dim, "test": test, "issue_count": count, "assessment": note}
         for dim, test, count, note in entries]
    )


def clean_to_sqlite(
    raw_directory: str | Path = "data/raw",
    database_path: str | Path = "data/processed/olist.sqlite",
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame, pd.DataFrame]:
    """Clean, pseudonymize join keys, and load privacy-reduced tables into SQLite."""
    raw = load_source_tables(raw_directory)
    audit = quality_audit(raw)
    clean, log_entries = _clean_sources(raw)

    customers = pd.DataFrame({
        "customer_row_key": clean["customers"]["customer_id"].map(lambda value: _fingerprint(value, "customer-row")),
        "customer_key": clean["customers"]["customer_unique_id"].map(lambda value: _fingerprint(value, "customer")),
        "customer_state": clean["customers"]["customer_state"],
    })
    orders = clean["orders"][
        ["order_id", "customer_id", "order_status", "order_purchase_timestamp", "order_delivered_customer_date", "order_estimated_delivery_date"]
    ].copy()
    orders["order_id"] = orders["order_id"].map(lambda value: _fingerprint(value, "order"))
    orders["customer_id"] = orders["customer_id"].map(lambda value: _fingerprint(value, "customer-row"))
    items = clean["items"][ ["order_id", "order_item_id", "product_id", "seller_id", "price", "freight_value"] ].copy()
    for column, namespace in (("order_id", "order"), ("product_id", "product"), ("seller_id", "seller")):
        items[column] = items[column].map(lambda value, ns=namespace: _fingerprint(value, ns))
    payments = clean["payments"][ ["order_id", "payment_sequential", "payment_type", "payment_installments", "payment_value"] ].copy()
    payments["order_id"] = payments["order_id"].map(lambda value: _fingerprint(value, "order"))
    reviews = clean["reviews"][ ["order_id", "review_score", "review_creation_date", "review_answer_timestamp"] ].copy()
    reviews["order_id"] = reviews["order_id"].map(lambda value: _fingerprint(value, "order"))
    products = clean["products"][ ["product_id", "product_category_name"] ].copy()
    products["product_id"] = products["product_id"].map(lambda value: _fingerprint(value, "product"))
    sellers = clean["sellers"][ ["seller_id", "seller_state"] ].copy()
    sellers["seller_id"] = sellers["seller_id"].map(lambda value: _fingerprint(value, "seller"))
    normalized = {
        "customers": customers,
        "orders": orders,
        "items": items,
        "payments": payments,
        "reviews": reviews,
        "products": products,
        "sellers": sellers,
        "translations": clean["translations"][ ["product_category_name", "product_category_name_english"] ].copy(),
    }
    cleaning_log = pd.DataFrame(log_entries)
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
        for name, frame in normalized.items():
            frame.to_sql(name, connection, if_exists="replace", index=False)
        audit.to_sql("quality_audit", connection, if_exists="replace", index=False)
        sqlite_log = cleaning_log.copy()
        for column in ("invalid_dates_by_column", "invalid_numeric_by_column", "negative_values_nulled_by_column"):
            sqlite_log[column] = sqlite_log[column].map(json.dumps)
        sqlite_log.to_sql("cleaning_log", connection, if_exists="replace", index=False)
    return normalized, audit, cleaning_log


def _read_sql(connection: sqlite3.Connection, query: str, dates: list[str] | None = None) -> pd.DataFrame:
    return pd.read_sql_query(query, connection, parse_dates=dates or [])


def _analysis_frames(database_path: str | Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    with sqlite3.connect(database_path) as connection:
        orders = _read_sql(connection, "SELECT * FROM orders", [
            "order_purchase_timestamp", "order_delivered_customer_date", "order_estimated_delivery_date"
        ])
        customers = _read_sql(connection, "SELECT * FROM customers")
        items = _read_sql(connection, "SELECT * FROM items")
        products = _read_sql(connection, "SELECT * FROM products")
        translations = _read_sql(connection, "SELECT * FROM translations")
        reviews = _read_sql(connection, "SELECT order_id, review_score FROM reviews")
    orders = orders.merge(customers, left_on="customer_id", right_on="customer_row_key", how="left", validate="many_to_one")
    items = items.merge(products, on="product_id", how="left", validate="many_to_one")
    items = items.merge(translations, on="product_category_name", how="left", validate="many_to_one")
    items["category"] = items["product_category_name_english"].fillna(items["product_category_name"])
    items["category"] = items["category"].fillna("uncategorized").astype("string").str.replace("_", " ", regex=False)
    orders["customer_state"] = orders["customer_state"].fillna("Unknown").astype("string")
    delivered = orders.loc[orders["order_status"].eq("delivered")].copy()
    delivered = delivered.loc[
        delivered["order_purchase_timestamp"].between(REPORT_START, REPORT_END, inclusive="both")
    ].copy()
    delivered_items = items.merge(
        delivered[["order_id", "customer_key", "customer_state", "order_purchase_timestamp"]],
        on="order_id", how="inner", validate="many_to_one",
    )
    delivered["purchase_month"] = delivered["order_purchase_timestamp"].dt.to_period("M").astype(str)
    delivered["year"] = delivered["order_purchase_timestamp"].dt.year.astype(str)
    item_orders = delivered_items.groupby("order_id", as_index=False).agg(
        gmv=("price", "sum"), freight=("freight_value", "sum"), item_count=("order_item_id", "count")
    )
    delivered = delivered.merge(item_orders, on="order_id", how="inner", validate="one_to_one")
    reviews = reviews.dropna(subset=["review_score"])
    review_by_order = reviews.groupby("order_id", as_index=False).agg(review_score=("review_score", "mean"))
    delivered = delivered.merge(review_by_order, on="order_id", how="left", validate="one_to_one")
    delivered["on_time"] = delivered["order_delivered_customer_date"].le(delivered["order_estimated_delivery_date"])
    delivered_items["purchase_month"] = delivered_items["order_purchase_timestamp"].dt.to_period("M").astype(str)
    delivered_items["year"] = delivered_items["order_purchase_timestamp"].dt.year.astype(str)
    delivered_items = delivered_items.merge(
        delivered[["order_id", "on_time"]], on="order_id", how="left", validate="many_to_one"
    )
    return delivered, delivered_items, reviews, orders


def _score_quartiles(values: pd.Series, *, reverse: bool = False) -> pd.Series:
    ranks = values.rank(method="first")
    labels = [4, 3, 2, 1] if reverse else [1, 2, 3, 4]
    return pd.qcut(ranks, q=4, labels=labels).astype(int)


def classify_rfm_score(scores: pd.Series) -> pd.Series:
    """Apply the course's explicit RFM score bands and action labels."""
    return pd.cut(
        scores,
        bins=[2, 5, 8, 10, 12],
        labels=["At risk", "Needs attention", "Loyal", "Champions"],
        include_lowest=True,
    ).astype("string")


def segment_customers(delivered: pd.DataFrame) -> pd.DataFrame:
    """Calculate reproducible, rank-tie-safe 1–4 RFM scores and named segments."""
    snapshot = delivered["order_purchase_timestamp"].max().normalize() + pd.Timedelta(days=1)
    ordered = delivered.sort_values(["customer_key", "order_purchase_timestamp"], kind="stable")
    rfm = ordered.groupby("customer_key", as_index=False).agg(
        last_purchase=("order_purchase_timestamp", "max"),
        frequency=("order_id", "nunique"),
        monetary=("gmv", "sum"),
        customer_state=("customer_state", "last"),
    ).sort_values("customer_key", kind="stable").reset_index(drop=True)
    rfm["recency"] = (snapshot - rfm["last_purchase"]).dt.days
    for column, reverse in (("recency", True), ("frequency", False), ("monetary", False)):
        rfm[column[0].upper()] = _score_quartiles(rfm[column], reverse=reverse)
    rfm["score"] = rfm[["R", "F", "M"]].sum(axis=1)
    rfm["segment"] = classify_rfm_score(rfm["score"])
    return rfm


def _safe_share(numerator: float, denominator: float) -> float:
    return float(numerator / denominator) if denominator else 0.0


def _privacy_state_map(delivered: pd.DataFrame) -> dict[str, str]:
    customer_counts = delivered.groupby("customer_state")["customer_key"].nunique()
    return {
        str(state): (str(state) if count >= MIN_PUBLISHED_CUSTOMERS else "Other states")
        for state, count in customer_counts.items()
    }


def _monthly_records(delivered: pd.DataFrame, state_map: dict[str, str]) -> list[dict[str, Any]]:
    monthly_parts: list[pd.DataFrame] = []
    for _, period in delivered.groupby("purchase_month", sort=True):
        period = period.copy()
        customer_counts = period.groupby("customer_state")["customer_key"].nunique()
        period["state"] = period["customer_state"].map(
            lambda value: str(value) if customer_counts.get(value, 0) >= MIN_PUBLISHED_CUSTOMERS else "Other states"
        )
        monthly_parts.append(period)
    frame = pd.concat(monthly_parts, ignore_index=True)
    all_brazil = delivered.assign(state="All Brazil")
    frame = pd.concat([frame, all_brazil], ignore_index=True)
    grouped = frame.groupby(["state", "purchase_month"], as_index=False).agg(
        revenue=("gmv", "sum"), delivered_orders=("order_id", "nunique")
    )
    grouped = grouped.rename(columns={"purchase_month": "month"})
    grouped["average_order_value"] = grouped["revenue"] / grouped["delivered_orders"].replace(0, np.nan)
    return grouped.fillna(0).round({"revenue": 2, "average_order_value": 2}).to_dict(orient="records")


def _year_state_records(delivered: pd.DataFrame, state_map: dict[str, str]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    frame = delivered.copy()
    years = sorted(frame["year"].astype(str).unique().tolist())
    for year in ["All", *years]:
        period = frame if year == "All" else frame.loc[frame["year"].astype(str).eq(year)].copy()
        state_counts = period.groupby("customer_state")["customer_key"].nunique()
        period["state"] = period["customer_state"].map(
            lambda value: str(value) if state_counts.get(value, 0) >= MIN_PUBLISHED_CUSTOMERS else "Other states"
        )
        combined = pd.concat([period, period.assign(state="All Brazil")], ignore_index=True)
        for state, group in combined.groupby("state", sort=True):
            eligible_delivery = group.dropna(subset=["order_delivered_customer_date", "order_estimated_delivery_date"])
            reviewed = group["review_score"].dropna()
            customers = group.groupby("customer_key")["order_id"].nunique()
            rows.append({
                "year": year,
                "state": str(state),
                "revenue": round(float(group["gmv"].sum()), 2),
                "delivered_orders": int(group["order_id"].nunique()),
                "customers": int(group["customer_key"].nunique()),
                "repeat_customers": int(customers.gt(1).sum()),
                "repeat_rate": round(_safe_share(float(customers.gt(1).sum()), float(customers.size)), 4),
                "on_time_orders": int(eligible_delivery["on_time"].fillna(False).sum()),
                "delivery_eligible": int(len(eligible_delivery)),
                "average_review_score": round(float(reviewed.mean()), 3) if len(reviewed) else None,
                "review_count": int(len(reviewed)),
            })
    return rows


def _category_records(items: pd.DataFrame, state_map: dict[str, str]) -> list[dict[str, Any]]:
    frame = items.copy()
    records: list[dict[str, Any]] = []
    years = sorted(frame["year"].astype(str).unique().tolist())
    for year in ["All", *years]:
        period = frame if year == "All" else frame.loc[frame["year"].astype(str).eq(year)].copy()
        state_counts = period.groupby("customer_state")["customer_key"].nunique()
        period["state"] = period["customer_state"].map(
            lambda value: str(value) if state_counts.get(value, 0) >= MIN_PUBLISHED_CUSTOMERS else "Other states"
        )
        national = period.assign(state="All Brazil")
        combined = pd.concat([period, national], ignore_index=True)
        group_counts = combined.groupby(["state", "category"])["customer_key"].nunique()
        combined["public_category"] = combined.apply(
            lambda row: row["category"] if group_counts.get((row["state"], row["category"]), 0) >= MIN_PUBLISHED_CUSTOMERS else "Other categories",
            axis=1,
        )
        grouped = combined.groupby(["state", "public_category"], as_index=False).agg(
            revenue=("price", "sum"), item_count=("order_item_id", "count"),
            orders=("order_id", "nunique"),
        ).rename(columns={"public_category": "category"})
        grouped["year"] = year
        records.extend(grouped.round({"revenue": 2}).to_dict(orient="records"))
    return records


def _segment_records(rfm: pd.DataFrame, state_map: dict[str, str]) -> list[dict[str, Any]]:
    frame = rfm.copy()
    frame["state"] = frame["customer_state"].map(state_map).fillna("Other states")
    national = frame.assign(state="All Brazil")
    combined = pd.concat([frame, national], ignore_index=True)
    grouped = combined.groupby(["state", "segment"], observed=True, as_index=False).agg(
        customers=("customer_key", "nunique"),
        revenue=("monetary", "sum"),
        average_spend=("monetary", "mean"),
    )
    grouped["segment"] = grouped.apply(
        lambda row: row["segment"] if row["customers"] >= MIN_PUBLISHED_CUSTOMERS else "Other segments",
        axis=1,
    )
    grouped = grouped.groupby(["state", "segment"], as_index=False).agg(
        customers=("customers", "sum"), revenue=("revenue", "sum"), average_spend=("average_spend", "mean")
    )
    grouped["average_spend"] = grouped["revenue"] / grouped["customers"].replace(0, np.nan)
    return grouped.round({"revenue": 2, "average_spend": 2}).to_dict(orient="records")


def build_analysis(database_path: str | Path = "data/processed/olist.sqlite") -> dict[str, Any]:
    """Build aggregate-only metrics for notebooks, reports, and the dashboard."""
    delivered, items, reviews, all_orders = _analysis_frames(database_path)
    state_map = _privacy_state_map(delivered)
    rfm = segment_customers(delivered)
    monthly = _monthly_records(delivered, state_map)
    year_state = _year_state_records(delivered, state_map)
    categories = _category_records(items, state_map)
    segments = _segment_records(rfm, state_map)

    by_state = delivered.copy()
    by_state["state"] = by_state["customer_state"].map(state_map).fillna("Other states")
    national = by_state.assign(state="All Brazil")
    state_groups = pd.concat([by_state, national], ignore_index=True).groupby("state", as_index=False).agg(
        revenue=("gmv", "sum"),
        delivered_orders=("order_id", "nunique"),
        customers=("customer_key", "nunique"),
    ).sort_values("revenue", ascending=False, kind="stable")
    state_summary = state_groups.round({"revenue": 2}).to_dict(orient="records")

    core_total = float(delivered["gmv"].sum())
    order_total = int(delivered["order_id"].nunique())
    customer_orders = delivered.groupby("customer_key")["order_id"].nunique()
    eligible = delivered.dropna(subset=["order_delivered_customer_date", "order_estimated_delivery_date"])
    reviewed = delivered["review_score"].dropna()
    by_month_total = delivered.assign(month=delivered["order_purchase_timestamp"].dt.to_period("M"))
    monthly_total = by_month_total.groupby("month")["gmv"].sum().sort_index()
    jan_aug_2017 = float(monthly_total.loc["2017-01":"2017-08"].sum())
    jan_aug_2018 = float(monthly_total.loc["2018-01":"2018-08"].sum())
    july_2018 = float(monthly_total.get(pd.Period("2018-07", freq="M"), 0.0))
    august_2018 = float(monthly_total.get(pd.Period("2018-08", freq="M"), 0.0))
    category_national = pd.DataFrame([row for row in categories if row["state"] == "All Brazil"])
    top_category = category_national.sort_values("revenue", ascending=False, kind="stable").iloc[0].to_dict()
    state_national = state_groups.loc[state_groups["state"].ne("All Brazil")]
    top_state = state_national.sort_values("revenue", ascending=False, kind="stable").iloc[0].to_dict()

    test_frame = delivered.dropna(subset=["on_time", "review_score"])
    on_time_scores = test_frame.loc[test_frame["on_time"], "review_score"].astype(float)
    late_scores = test_frame.loc[~test_frame["on_time"], "review_score"].astype(float)
    test = mannwhitneyu(on_time_scores, late_scores, alternative="two-sided", method="asymptotic")
    segments_summary = rfm.groupby("segment", observed=True).agg(
        customers=("customer_key", "nunique"),
        average_spend=("monetary", "mean"),
        total_spend=("monetary", "sum"),
    ).reindex(["At risk", "Needs attention", "Loyal", "Champions"]).fillna(0).reset_index()
    stats = {
        "test": "Two-sided Mann–Whitney U test; order-level review means; asymptotic p-value",
        "on_time_orders": int(len(on_time_scores)),
        "late_orders": int(len(late_scores)),
        "on_time_mean_score": round(float(on_time_scores.mean()), 3) if len(on_time_scores) else None,
        "late_mean_score": round(float(late_scores.mean()), 3) if len(late_scores) else None,
        "on_time_median_score": round(float(on_time_scores.median()), 3) if len(on_time_scores) else None,
        "late_median_score": round(float(late_scores.median()), 3) if len(late_scores) else None,
        "u_statistic": float(test.statistic),
        "p_value": float(test.pvalue),
        "interpretation": "Review scores differ strongly by delivery timeliness; this is an association, not evidence that delay alone caused the rating.",
    }
    overview = {
        "gmv": round(core_total, 2),
        "delivered_orders": order_total,
        "customers": int(delivered["customer_key"].nunique()),
        "average_order_value": round(_safe_share(core_total, order_total), 2),
        "repeat_customer_rate": round(_safe_share(float(customer_orders.gt(1).sum()), float(customer_orders.size)), 4),
        "on_time_rate": round(_safe_share(float(eligible["on_time"].fillna(False).sum()), float(len(eligible))), 4),
        "average_review_score": round(float(reviewed.mean()), 3) if len(reviewed) else None,
        "jan_aug_2017_gmv": round(jan_aug_2017, 2),
        "jan_aug_2018_gmv": round(jan_aug_2018, 2),
        "jan_aug_yoy_growth": round(_safe_share(jan_aug_2018 - jan_aug_2017, jan_aug_2017), 4),
        "july_2018_gmv": round(july_2018, 2),
        "august_2018_gmv": round(august_2018, 2),
        "august_mom_growth": round(_safe_share(august_2018 - july_2018, july_2018), 4),
        "top_category": str(top_category["category"]),
        "top_category_revenue": round(float(top_category["revenue"]), 2),
        "top_category_share": round(_safe_share(float(top_category["revenue"]), core_total), 4),
        "top_state": str(top_state["state"]),
        "top_state_revenue": round(float(top_state["revenue"]), 2),
        "top_state_share": round(_safe_share(float(top_state["revenue"]), core_total), 4),
        "snapshot_date": str(delivered["order_purchase_timestamp"].max().normalize() + pd.Timedelta(days=1)),
        "source_max_order_date": str(pd.to_datetime(all_orders["order_purchase_timestamp"]).max().date()),
        "scope_start": str(REPORT_START.date()),
        "scope_end": "2018-08-31",
        "complete_months": 20,
        "repeat_customer_count": int(customer_orders.gt(1).sum()),
        "rfm_customer_count": int(len(rfm)),
        "rfm_bin_note": "Quartiles use stable rank-first tie breaking for all dimensions; Recency is reversed so recent buyers score 4.",
        "delivery_test": stats,
    }
    return {
        "overview": overview,
        "monthly": monthly,
        "year_state": year_state,
        "state_summary": state_summary,
        "categories": categories,
        "segments": segments,
        "rfm_summary": segments_summary.round({"average_spend": 2, "total_spend": 2}).to_dict(orient="records"),
        "delivery_test": stats,
        "privacy_threshold_customers": MIN_PUBLISHED_CUSTOMERS,
    }


def write_dashboard_json(
    database_path: str | Path = "data/processed/olist.sqlite",
    output_path: str | Path = "src/data/olist-dashboard.json",
) -> dict[str, Any]:
    data = build_analysis(database_path)
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    return data
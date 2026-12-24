"""Reusable cleaning, calculation, and enrichment for NovaMart sales data."""

from __future__ import annotations

import logging
import re
from pathlib import Path

import pandas as pd


LOGGER = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_PATH = PROJECT_ROOT / "data" / "processed" / "transformed_sales.csv"


def standardize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with lowercase, underscore-separated column names."""
    result = df.copy()
    standardized = []
    for column in result.columns:
        name = re.sub(r"[^a-zA-Z0-9]+", "_", str(column).strip().lower()).strip("_")
        standardized.append(re.sub(r"_+", "_", name))
    if len(set(standardized)) != len(standardized):
        raise ValueError("Column standardisation would create duplicate column names")
    result.columns = standardized
    return result


def clean_text_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Trim text fields and normalize city/category spelling and whitespace.

    Identifier values are only stripped at their edges. Other descriptive text
    keeps its supplied capitalization; city and category use consistent title
    casing while retaining punctuation such as ampersands.
    """
    result = df.copy()
    for column in result.select_dtypes(include=["object", "string"]).columns:
        result[column] = result[column].map(
            lambda value: value.strip() if isinstance(value, str) else value
        )
        if column in {"city", "customer_city", "category"}:
            result[column] = result[column].map(
                lambda value: value.title() if isinstance(value, str) else value
            )
    return result


def convert_data_types(df: pd.DataFrame) -> pd.DataFrame:
    """Convert sales date and numeric fields without validating business rules.

    Invalid numeric/date strings become missing values, leaving data-quality
    decisions to the dedicated validation stage. Quantity uses nullable Int64
    when all parseable values are whole numbers; otherwise it remains numeric.
    """
    result = df.copy()
    if "order_date" in result.columns:
        result["order_date"] = pd.to_datetime(result["order_date"], errors="coerce")

    if "quantity" in result.columns:
        raw_quantity = result["quantity"]
        numeric_quantity = pd.to_numeric(raw_quantity, errors="coerce")
        valid = numeric_quantity.dropna()
        if valid.empty or (valid % 1 == 0).all():
            result["quantity"] = numeric_quantity.astype("Int64")
        else:
            result["quantity"] = numeric_quantity

    for column in ("unit_price", "discount"):
        if column in result.columns:
            result[column] = pd.to_numeric(result[column], errors="coerce").astype("float64")
    return result


def calculate_sales_amounts(df: pd.DataFrame) -> pd.DataFrame:
    """Add gross_amount and net_sales, rounded to two decimal places."""
    required = {"quantity", "unit_price", "discount"}
    missing = required.difference(df.columns)
    if missing:
        raise ValueError(f"Cannot calculate sales amounts; missing columns: {', '.join(sorted(missing))}")
    result = df.copy()
    quantity = pd.to_numeric(result["quantity"], errors="coerce")
    unit_price = pd.to_numeric(result["unit_price"], errors="coerce")
    discount = pd.to_numeric(result["discount"], errors="coerce")
    result["gross_amount"] = (quantity * unit_price).round(2)
    result["net_sales"] = (result["gross_amount"] - discount).round(2)
    return result


def _prepare_master(df: pd.DataFrame, key: str, name: str) -> pd.DataFrame:
    """Normalize a master frame and ensure its join key is unambiguous."""
    master = clean_text_columns(standardize_columns(df))
    if key not in master.columns:
        raise ValueError(f"{name} master data is missing join key {key!r}")
    if master[key].duplicated().any():
        raise ValueError(f"{name} master data contains duplicate {key!r} values")
    return master


def enrich_sales_data(
    sales: pd.DataFrame,
    customers: pd.DataFrame,
    products: pd.DataFrame,
    stores: pd.DataFrame,
) -> pd.DataFrame:
    """Left-join sales to unique master keys and retain explicit match flags."""
    result = clean_text_columns(standardize_columns(sales))
    for key in ("customer_id", "product_id", "store_id"):
        if key not in result.columns:
            raise ValueError(f"Sales data is missing join key {key!r}")

    customer_master = _prepare_master(customers, "customer_id", "customer")
    product_master = _prepare_master(products, "product_id", "product")
    store_master = _prepare_master(stores, "store_id", "store")
    joins = (
        (customer_master[["customer_id", "customer_name", "city"]].rename(columns={"city": "customer_city"}), "customer_id", "customer_matched"),
        (product_master[["product_id", "product_name", "category"]], "product_id", "product_matched"),
        (store_master[["store_id", "store_name", "region"]], "store_id", "store_matched"),
    )
    for master, key, match_column in joins:
        result = result.merge(master, on=key, how="left", validate="many_to_one", indicator="_merge_status")
        result[match_column] = result.pop("_merge_status").eq("both")
    return result


def transform_data(sources: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Clean, calculate, and enrich extracted source frames, then save output.

    The source dictionary follows ``extract_all_sources`` keys: customers,
    products, stores, and sales. The returned frame is also written to the
    configured project output path ``data/processed/transformed_sales.csv``.
    """
    required = {"sales", "customers", "products", "stores"}
    missing = required.difference(sources)
    if missing:
        raise KeyError(f"Missing source dataset(s): {', '.join(sorted(missing))}")

    sales = convert_data_types(clean_text_columns(standardize_columns(sources["sales"])))
    sales = calculate_sales_amounts(sales)
    transformed = enrich_sales_data(
        sales,
        sources["customers"],
        sources["products"],
        sources["stores"],
    )
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    transformed.to_csv(OUTPUT_PATH, index=False, date_format="%Y-%m-%d")
    unmatched = {
        column: int((~transformed[column]).sum())
        for column in ("customer_matched", "product_matched", "store_matched")
    }
    LOGGER.info("Transformed %d sales records; unmatched references: %s", len(transformed), unmatched)
    return transformed

"""NovaMart automated data validation and quarantine engine."""

from __future__ import annotations

import logging
import numpy as np
import pandas as pd

from src.transformation.transform import standardize_columns

LOGGER = logging.getLogger(__name__)


class ValidationError(ValueError):
    """Controlled source validation failure."""


REQUIRED_COLUMNS = {
    "sales": {
        "order_id", "order_date", "customer_id",
        "product_id", "store_id", "quantity",
        "unit_price", "discount"
    },
    "customers": {
        "customer_id", "customer_name", "email",
        "city", "registration_date"
    },
    "products": {
        "product_id", "product_name", "category",
        "standard_price", "active_flag"
    },
    "stores": {
        "store_id", "store_name", "city", "region"
    }
}

MASTER_KEYS = {
    "customers": "customer_id",
    "products": "product_id",
    "stores": "store_id"
}


def normalize_id(series):
    return series.astype("string").str.strip()


def missing_values(series):
    return (
        series.isna()
        | series.astype("string").str.strip().eq("").fillna(False)
    )


def validate_schema(sources):
    """Check required datasets, columns and master keys."""

    normalized = {}

    for name, required in REQUIRED_COLUMNS.items():

        if name not in sources:
            raise ValidationError(
                f"Missing source dataset: {name}"
            )

        if not isinstance(sources[name], pd.DataFrame):
            raise ValidationError(
                f"{name}: expected a DataFrame"
            )

        try:
            frame = standardize_columns(sources[name])
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        missing = required.difference(frame.columns)

        if missing:
            raise ValidationError(
                f"{name}: missing required columns: "
                f"{', '.join(sorted(missing))}"
            )

        if frame.empty:
            raise ValidationError(
                f"{name}: empty source dataset"
            )

        normalized[name] = frame.copy()

    for name, key in MASTER_KEYS.items():

        values = normalize_id(normalized[name][key])

        if missing_values(values).any():
            raise ValidationError(
                f"{name}: missing master key {key}"
            )

        if values.duplicated().any():
            raise ValidationError(
                f"{name}: duplicate master key {key}"
            )

    return normalized


def validate_data(sources, run_id=None, config=None):
    """Return valid sales, rejected sales and quality summary."""

    frames = validate_schema(sources)

    sales = frames["sales"].reset_index(drop=True)
    customers = frames["customers"]
    products = frames["products"]
    stores = frames["stores"]

    reasons = [[] for _ in range(len(sales))]
    rule_counts = {}

    def flag(mask, reason):
        mask = pd.Series(mask, index=sales.index)
        mask = mask.fillna(False).astype(bool)

        rule_counts[reason] = int(mask.sum())

        for position in np.flatnonzero(mask.to_numpy()):
            reasons[position].append(reason)

    # V01: Mandatory values
    missing_mask = pd.Series(False, index=sales.index)
    missing_cells = 0

    for column in sorted(REQUIRED_COLUMNS["sales"]):
        mask = missing_values(sales[column])
        missing_mask |= mask
        missing_cells += int(mask.sum())
        flag(mask, f"MISSING_{column.upper()}")

    # V02: Duplicate order IDs
    order_ids = normalize_id(sales["order_id"])

    duplicate_mask = (
        order_ids.duplicated(keep="first")
        & ~missing_values(order_ids)
    )

    flag(duplicate_mask, "DUPLICATE_ORDER_ID")

    # V03-V05: Referential integrity
    references = [
        ("customer_id", customers, "UNKNOWN_CUSTOMER"),
        ("product_id", products, "UNKNOWN_PRODUCT"),
        ("store_id", stores, "UNKNOWN_STORE")
    ]

    for column, master, reason in references:

        source_ids = normalize_id(sales[column])
        master_ids = normalize_id(master[column])

        flag(
            ~source_ids.isin(master_ids),
            reason
        )

    # V06: Positive whole-number quantity
    quantity = pd.to_numeric(
        sales["quantity"], errors="coerce"
    ).astype(float)

    flag(
        quantity.isna()
        | ~np.isfinite(quantity)
        | (quantity <= 0)
        | (quantity % 1 != 0),
        "INVALID_QUANTITY"
    )

    # V07: Positive unit price
    price = pd.to_numeric(
        sales["unit_price"], errors="coerce"
    ).astype(float)

    flag(
        price.isna()
        | ~np.isfinite(price)
        | (price <= 0),
        "INVALID_UNIT_PRICE"
    )

    # V08: Non-negative discount
    discount = pd.to_numeric(
        sales["discount"], errors="coerce"
    ).astype(float)

    flag(
        discount.isna()
        | ~np.isfinite(discount)
        | (discount < 0),
        "INVALID_DISCOUNT"
    )

    # V09: Discount cannot exceed gross amount
    gross = (quantity * price).round(2)

    flag(
        discount > gross,
        "DISCOUNT_EXCEEDS_GROSS"
    )

    # V10: Valid order date
    dates = pd.to_datetime(
        sales["order_date"],
        errors="coerce",
        format="mixed"
    )

    flag(dates.isna(), "INVALID_ORDER_DATE")

    # V11: Inactive or unrecognized product status
    product_ids = normalize_id(products["product_id"])

    active_status = (
        products["active_flag"]
        .astype("string")
        .str.strip()
        .str.lower()
    )

    active_values = {
        "1", "1.0", "true", "yes", "y", "active"
    }

    inactive_ids = product_ids[
        ~active_status.isin(active_values)
    ]

    flag(
        normalize_id(sales["product_id"]).isin(inactive_ids),
        "INACTIVE_OR_UNVERIFIED_PRODUCT"
    )

    # Separate accepted and rejected records
    rejected_mask = pd.Series(
        [bool(item) for item in reasons],
        index=sales.index
    )

    valid_df = sales.loc[~rejected_mask].copy()
    rejected_df = sales.loc[rejected_mask].copy()

    rejected_df["rejection_reason"] = [
        "; ".join(reasons[i])
        for i in rejected_df.index
    ]

    rejected_df["run_id"] = run_id

    valid_df = valid_df.reset_index(drop=True)
    rejected_df = rejected_df.reset_index(drop=True)

    source_count = len(sales)
    valid_count = len(valid_df)
    rejected_count = len(rejected_df)

    summary = {
        "run_id": run_id,
        "source_count": source_count,
        "valid_count": valid_count,
        "rejected_count": rejected_count,
        "duplicate_count": int(duplicate_mask.sum()),
        "missing_mandatory_count": int(missing_mask.sum()),
        "missing_mandatory_cells": missing_cells,
        "valid_percentage": round(
            valid_count / source_count * 100, 2
        ),
        "rejected_percentage": round(
            rejected_count / source_count * 100, 2
        ),
        "rule_counts": rule_counts,
        "count_reconciliation_passed": (
            source_count == valid_count + rejected_count
        )
    }

    LOGGER.info(
        "Validation completed: source=%d valid=%d rejected=%d",
        source_count, valid_count, rejected_count
    )

    return valid_df, rejected_df, summary

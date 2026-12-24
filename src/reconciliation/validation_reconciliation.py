"""Reconcile a single run's source, valid, and rejected sales DataFrames."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, Mapping

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RECONCILIATION_REPORT_PATH = (
    PROJECT_ROOT / "reports" / "reconciliation" / "validation_reconciliation.csv"
)
REQUIRED_SALES_COLUMNS = {"order_id", "quantity", "unit_price", "discount"}


def calculate_net_sales(df: pd.DataFrame) -> float | None:
    """Return net sales as quantity*unit_price-discount, rounded to cents.

    This follows the project transform definition: discount is a monetary
    amount per record. Invalid/missing amount fields return None; an empty
    DataFrame has a total of 0.00.
    """
    missing = REQUIRED_SALES_COLUMNS.difference(df.columns)
    if missing:
        raise ValueError(f"Sales data is missing amount columns: {', '.join(sorted(missing))}")
    quantity = pd.to_numeric(df["quantity"], errors="coerce")
    price = pd.to_numeric(df["unit_price"], errors="coerce")
    discount = pd.to_numeric(df["discount"], errors="coerce")
    gross = (quantity * price).round(2)
    net = (gross - discount).round(2)
    if net.isna().any():
        return None
    return round(float(net.sum()), 2)


def _id_counter(df: pd.DataFrame, dataset_name: str) -> Counter[str]:
    if "order_id" not in df.columns:
        raise ValueError(f"{dataset_name} sales data is missing 'order_id'")
    return Counter(df["order_id"].fillna("").astype(str))


def reconcile_validation(
    source_df: pd.DataFrame,
    valid_df: pd.DataFrame,
    rejected_df: pd.DataFrame,
    validation_summary: Mapping[str, Any],
) -> dict[str, Any]:
    """Calculate count, order-ID, amount, and summary reconciliation metrics.

    Order IDs are compared as multisets, retaining duplicate occurrences and
    treating missing IDs as empty strings, as in the original reconciliation
    script. ``reconciliation_status`` is ``PASSED`` only if every check passes.
    """
    source_count, valid_count, rejected_count = map(
        len, (source_df, valid_df, rejected_df)
    )
    count_difference = source_count - valid_count - rejected_count
    source_ids = _id_counter(source_df, "source")
    valid_ids = _id_counter(valid_df, "valid")
    rejected_ids = _id_counter(rejected_df, "rejected")
    accounted_ids = valid_ids + rejected_ids
    missing_orders = sum((source_ids - accounted_ids).values())
    unexpected_orders = sum((accounted_ids - source_ids).values())
    duplicate_valid_orders = int(valid_df.duplicated(subset=["order_id"]).sum())

    source_sales = calculate_net_sales(source_df)
    valid_sales = calculate_net_sales(valid_df)
    rejected_sales = calculate_net_sales(rejected_df)
    if None not in (source_sales, valid_sales, rejected_sales):
        revenue_difference = round(source_sales - valid_sales - rejected_sales, 2)
    else:
        revenue_difference = None

    summary_matches = (
        source_count == validation_summary.get("source_count")
        and valid_count == validation_summary.get("valid_count")
        and rejected_count == validation_summary.get("rejected_count")
    )
    passed = (
        count_difference == 0
        and missing_orders == 0
        and unexpected_orders == 0
        and duplicate_valid_orders == 0
        and revenue_difference == 0
        and summary_matches
    )
    return {
        "run_id": validation_summary.get("run_id"),
        "source_count": source_count,
        "valid_count": valid_count,
        "rejected_count": rejected_count,
        "count_difference": count_difference,
        "missing_orders": int(missing_orders),
        "unexpected_orders": int(unexpected_orders),
        "duplicate_valid_orders": duplicate_valid_orders,
        "source_net_sales": source_sales,
        "valid_net_sales": valid_sales,
        "rejected_net_sales": rejected_sales,
        "revenue_difference": revenue_difference,
        "sales_difference": revenue_difference,
        "validation_summary_matches": bool(summary_matches),
        "reconciliation_status": "PASSED" if passed else "REVIEW REQUIRED",
    }


def write_reconciliation_report(
    reconciliation: Mapping[str, Any],
    output_path: str | Path = RECONCILIATION_REPORT_PATH,
) -> str:
    """Write the legacy metric/value reconciliation report and return path."""
    metric_labels = (
        ("Run ID", "run_id"),
        ("Source Records", "source_count"),
        ("Valid Records", "valid_count"),
        ("Rejected Records", "rejected_count"),
        ("Record Count Difference", "count_difference"),
        ("Missing Orders", "missing_orders"),
        ("Unexpected Orders", "unexpected_orders"),
        ("Duplicate Valid Orders", "duplicate_valid_orders"),
        ("Source Net Sales", "source_net_sales"),
        ("Valid Net Sales", "valid_net_sales"),
        ("Rejected Net Sales", "rejected_net_sales"),
        ("Sales Difference", "revenue_difference"),
        ("Validation Summary Matches", "validation_summary_matches"),
        ("Reconciliation Status", "reconciliation_status"),
    )
    report = pd.DataFrame({
        "Metric": [label for label, _ in metric_labels],
        "Value": [reconciliation[key] for _, key in metric_labels],
    })
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    report.to_csv(path, index=False)
    return str(path)

"""Tests for in-memory quality scorecard and validation reconciliation."""

import pandas as pd

from src.quality.scorecard import build_quality_scorecard, generate_quality_reports
from src.reconciliation.validation_reconciliation import (
    calculate_net_sales,
    reconcile_validation,
    write_reconciliation_report,
)


def _summary(source=2, valid=1, rejected=1):
    return {
        "run_id": "RUN-QA-01",
        "source_count": source,
        "valid_count": valid,
        "rejected_count": rejected,
        "duplicate_count": 0,
        "missing_mandatory_count": 0,
        "missing_mandatory_cells": 0,
        "rule_counts": {"INVALID_QUANTITY": 1, "UNKNOWN_PRODUCT": 0},
    }


def _sales(order_ids, prices, discounts):
    return pd.DataFrame({
        "order_id": order_ids,
        "quantity": [1] * len(order_ids),
        "unit_price": prices,
        "discount": discounts,
    })


def test_scorecard_preserves_metrics_percentages_and_rule_breakdown(tmp_path):
    summary = _summary()

    scorecard, rules = build_quality_scorecard(summary)
    paths = generate_quality_reports(summary, tmp_path)

    values = dict(zip(scorecard["Metric"], scorecard["Value"]))
    assert values["Data Quality Percentage"] == 50.0
    assert values["Rejection Percentage"] == 50.0
    assert values["Count Reconciliation Status"] == "PASSED"
    assert rules.to_dict(orient="records") == [
        {"Validation Rule": "INVALID_QUANTITY", "Affected Records": 1},
        {"Validation Rule": "UNKNOWN_PRODUCT", "Affected Records": 0},
    ]
    assert pd.read_csv(paths["quality_scorecard"]).shape[0] == 10
    assert pd.read_csv(paths["quality_rule_breakdown"]).shape[0] == 2


def test_calculate_net_sales_uses_currency_discount_amount():
    records = _sales(["A", "B"], [100, 50], [10, 5])

    assert calculate_net_sales(records) == 135.0
    assert calculate_net_sales(records.iloc[:0]) == 0.0


def test_reconciliation_passes_with_occurrence_aware_order_ids_and_amounts(tmp_path):
    source = _sales(["A", "B"], [100, 50], [10, 5])
    valid = source.iloc[[0]].copy()
    rejected = source.iloc[[1]].copy()

    result = reconcile_validation(source, valid, rejected, _summary())
    report_path = write_reconciliation_report(result, tmp_path / "recon.csv")

    assert result["count_difference"] == 0
    assert result["missing_orders"] == 0
    assert result["unexpected_orders"] == 0
    assert result["revenue_difference"] == 0.0
    assert result["validation_summary_matches"]
    assert result["reconciliation_status"] == "PASSED"
    assert pd.read_csv(report_path).iloc[-1]["Value"] == "PASSED"


def test_reconciliation_reports_count_and_missing_order_mismatch():
    source = _sales(["A", "B"], [100, 50], [10, 5])
    valid = source.iloc[[0]].copy()
    rejected = source.iloc[:0].copy()

    result = reconcile_validation(source, valid, rejected, _summary(source=2, valid=1, rejected=0))

    assert result["count_difference"] == 1
    assert result["missing_orders"] == 1
    assert result["reconciliation_status"] == "REVIEW REQUIRED"


def test_reconciliation_flags_duplicate_valid_order_id_occurrences():
    source = _sales(["A", "A"], [100, 100], [0, 0])
    valid = source.copy()
    rejected = source.iloc[:0].copy()

    result = reconcile_validation(source, valid, rejected, _summary(source=2, valid=2, rejected=0))

    assert result["count_difference"] == 0
    assert result["duplicate_valid_orders"] == 1
    assert result["missing_orders"] == 0
    assert result["unexpected_orders"] == 0
    assert result["reconciliation_status"] == "REVIEW REQUIRED"


def test_reconciliation_flags_net_sales_amount_mismatch():
    source = _sales(["A", "B"], [100, 50], [10, 5])
    valid = source.iloc[[0]].copy()
    rejected = source.iloc[[1]].copy()
    rejected["discount"] = 10

    result = reconcile_validation(source, valid, rejected, _summary())

    assert result["revenue_difference"] == 5.0
    assert result["sales_difference"] == result["revenue_difference"]
    assert result["reconciliation_status"] == "REVIEW REQUIRED"


def test_reconciliation_detects_unexpected_duplicate_order_occurrences():
    source = _sales(["A"], [100], [0])
    valid = _sales(["A", "B"], [100, 20], [0, 0])
    rejected = source.iloc[:0].copy()

    result = reconcile_validation(source, valid, rejected, _summary(source=1, valid=2, rejected=0))

    assert result["count_difference"] == -1
    assert result["unexpected_orders"] == 1
    assert result["reconciliation_status"] == "REVIEW REQUIRED"

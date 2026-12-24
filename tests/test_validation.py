"""Automated QA tests for NovaMart validation."""

import pandas as pd
import pytest

from src.validation.validate import (
    validate_data,
    ValidationError
)


@pytest.fixture
def sources():

    return {
        "sales": pd.DataFrame([{
            "order_id": "ORD001",
            "order_date": "2025-01-15",
            "customer_id": "C001",
            "product_id": "P001",
            "store_id": "S001",
            "quantity": 2,
            "unit_price": 100.0,
            "discount": 10.0
        }]),

        "customers": pd.DataFrame([{
            "customer_id": "C001",
            "customer_name": "Test Customer",
            "email": "test@example.com",
            "city": "Bengaluru",
            "registration_date": "2024-01-01"
        }]),

        "products": pd.DataFrame([{
            "product_id": "P001",
            "product_name": "Test Product",
            "category": "Electronics",
            "standard_price": 100.0,
            "active_flag": "Y"
        }]),

        "stores": pd.DataFrame([{
            "store_id": "S001",
            "store_name": "Test Store",
            "city": "Bengaluru",
            "region": "South"
        }])
    }


def test_valid_record(sources):

    valid, rejected, summary = validate_data(sources)

    assert len(valid) == 1
    assert rejected.empty
    assert summary["valid_count"] == 1


@pytest.mark.parametrize(
    "column,value,reason",
    [
        ("order_id", None, "MISSING_ORDER_ID"),
        ("order_id", "", "MISSING_ORDER_ID"),
        ("quantity", "three", "INVALID_QUANTITY"),
        ("quantity", 0, "INVALID_QUANTITY"),
        ("quantity", -2, "INVALID_QUANTITY"),
        ("quantity", 1.5, "INVALID_QUANTITY"),
        ("quantity", float("inf"), "INVALID_QUANTITY"),
        ("unit_price", 0, "INVALID_UNIT_PRICE"),
        ("unit_price", -100, "INVALID_UNIT_PRICE"),
        ("unit_price", "abc", "INVALID_UNIT_PRICE"),
        ("discount", -10, "INVALID_DISCOUNT"),
        ("discount", 201, "DISCOUNT_EXCEEDS_GROSS"),
        ("discount", None, "MISSING_DISCOUNT"),
        ("order_date", "invalid", "INVALID_ORDER_DATE"),
        ("order_date", "2025-02-30", "INVALID_ORDER_DATE"),
        ("customer_id", "UNKNOWN", "UNKNOWN_CUSTOMER"),
        ("product_id", "UNKNOWN", "UNKNOWN_PRODUCT"),
        ("store_id", "UNKNOWN", "UNKNOWN_STORE")
    ]
)
def test_invalid_sales_values(
    sources, column, value, reason
):

    sources["sales"][column] = value

    valid, rejected, summary = validate_data(sources)

    assert valid.empty
    assert len(rejected) == 1
    assert reason in rejected.iloc[0]["rejection_reason"]
    assert summary["rejected_count"] == 1


def test_duplicate_orders(sources):

    sources["sales"] = pd.concat(
        [sources["sales"], sources["sales"]],
        ignore_index=True
    )

    valid, rejected, summary = validate_data(sources)

    assert len(valid) == 1
    assert len(rejected) == 1
    assert summary["duplicate_count"] == 1
    assert "DUPLICATE_ORDER_ID" in (
        rejected.iloc[0]["rejection_reason"]
    )


def test_inactive_product(sources):

    sources["products"]["active_flag"] = "N"

    valid, rejected, summary = validate_data(sources)

    assert valid.empty
    assert len(rejected) == 1
    assert "INACTIVE_OR_UNVERIFIED_PRODUCT" in (
        rejected.iloc[0]["rejection_reason"]
    )


def test_missing_required_column(sources):

    sources["sales"] = sources["sales"].drop(
        columns=["discount"]
    )

    with pytest.raises(
        ValidationError, match="discount"
    ):
        validate_data(sources)


def test_empty_sales_file(sources):

    sources["sales"] = sources["sales"].iloc[0:0]

    with pytest.raises(
        ValidationError, match="empty"
    ):
        validate_data(sources)


def test_missing_dataset(sources):

    del sources["products"]

    with pytest.raises(
        ValidationError, match="products"
    ):
        validate_data(sources)


def test_duplicate_master_key(sources):

    sources["customers"] = pd.concat(
        [sources["customers"], sources["customers"]],
        ignore_index=True
    )

    with pytest.raises(
        ValidationError, match="duplicate master key"
    ):
        validate_data(sources)


def test_multiple_rejection_reasons(sources):

    sources["sales"]["quantity"] = -5
    sources["sales"]["product_id"] = "UNKNOWN"

    valid, rejected, summary = validate_data(sources)

    reason = rejected.iloc[0]["rejection_reason"]

    assert "INVALID_QUANTITY" in reason
    assert "UNKNOWN_PRODUCT" in reason
    assert summary["rejected_count"] == 1


def test_run_id_tracking(sources):

    sources["sales"]["quantity"] = -1

    valid, rejected, summary = validate_data(
        sources, run_id="QA_TEST_001"
    )

    assert rejected.iloc[0]["run_id"] == "QA_TEST_001"
    assert summary["run_id"] == "QA_TEST_001"


def test_count_reconciliation(sources):

    invalid = sources["sales"].copy()
    invalid["order_id"] = "ORD002"
    invalid["quantity"] = -1

    sources["sales"] = pd.concat(
        [sources["sales"], invalid],
        ignore_index=True
    )

    valid, rejected, summary = validate_data(sources)

    assert summary["source_count"] == 2
    assert summary["valid_count"] == 1
    assert summary["rejected_count"] == 1
    assert summary["count_reconciliation_passed"]


def test_source_not_modified(sources):

    original = sources["sales"].copy(deep=True)

    validate_data(sources)

    pd.testing.assert_frame_equal(
        original, sources["sales"]
    )


def test_discount_equal_to_gross(sources):

    sources["sales"]["discount"] = 200.0

    valid, rejected, summary = validate_data(sources)

    assert len(valid) == 1
    assert rejected.empty


def test_repeatable_validation(sources):

    valid1, rejected1, summary1 = validate_data(sources)
    valid2, rejected2, summary2 = validate_data(sources)

    pd.testing.assert_frame_equal(valid1, valid2)
    pd.testing.assert_frame_equal(rejected1, rejected2)

    assert summary1 == summary2

"""NovaMart incident simulation and recovery QA."""

import pandas as pd
import pytest
import numpy as np

from src.extraction.extract import extract_all_sources
from src.validation.validate import (
    validate_data,
    ValidationError
)
from src.transformation.transform import transform_data


@pytest.fixture
def sources():
    return {
        name: df.copy(deep=True)
        for name, df in extract_all_sources().items()
    }


def test_INC01_missing_discount_column(sources):

    sources["sales"] = sources["sales"].drop(
        columns=["discount"]
    )

    with pytest.raises(ValidationError, match="discount"):
        validate_data(sources)


def test_INC02_wrong_quantity_datatype(sources):

    sources["sales"]["quantity"] = (
        sources["sales"]["quantity"].astype(object)
    )

    sources["sales"].loc[0, "quantity"] = "three"

    valid, rejected, summary = validate_data(sources)

    assert rejected["rejection_reason"].str.contains(
        "INVALID_QUANTITY"
    ).any()


def test_INC03_duplicate_delivery(sources):

    valid_before, _, _ = validate_data(sources)

    assert not valid_before.empty

    sources["sales"] = pd.concat(
        [sources["sales"], valid_before.iloc[[0]]],
        ignore_index=True
    )

    valid, rejected, summary = validate_data(sources)

    assert summary["duplicate_count"] >= 1
    assert valid["order_id"].is_unique
    assert len(valid) == len(valid_before)


def test_INC04_broken_product_reference(sources):

    sources["sales"].loc[0, "product_id"] = "UNKNOWN999"

    valid, rejected, summary = validate_data(sources)

    assert rejected["rejection_reason"].str.contains(
        "UNKNOWN_PRODUCT"
    ).any()


def test_INC07_sales_total_verification(
    sources, monkeypatch, tmp_path
):

    import src.transformation.transform as module

    monkeypatch.setattr(
        module,
        "OUTPUT_PATH",
        tmp_path / "test_transformed.csv"
    )

    valid, rejected, summary = validate_data(sources)

    transformed = transform_data({
        **sources,
        "sales": valid
    })

    expected_gross = (
        transformed["quantity"] *
        transformed["unit_price"]
    ).round(2)

    expected_net = (
        expected_gross - transformed["discount"]
    ).round(2)

    assert np.allclose(
        transformed["gross_amount"],
        expected_gross
    )

    assert np.allclose(
        transformed["net_sales"],
        expected_net
    )

    assert (transformed["net_sales"] >= 0).all()

    # Simulate an incorrect calculated total.
    corrupted = transformed["net_sales"].copy()
    corrupted.iloc[0] += 100

    assert not np.allclose(corrupted, expected_net)


def test_INC08_invalid_date(sources):

    sources["sales"]["order_date"] = (
        sources["sales"]["order_date"].astype(object)
    )

    sources["sales"].loc[0, "order_date"] = "2025-02-30"

    valid, rejected, summary = validate_data(sources)

    assert rejected["rejection_reason"].str.contains(
        "INVALID_ORDER_DATE"
    ).any()


def test_INC09_empty_input(sources):

    sources["sales"] = sources["sales"].iloc[0:0]

    with pytest.raises(ValidationError, match="empty"):
        validate_data(sources)


def test_recovery_after_schema_correction(sources):

    original = sources["sales"].copy(deep=True)

    sources["sales"] = original.drop(
        columns=["discount"]
    )

    with pytest.raises(ValidationError):
        validate_data(sources)

    sources["sales"] = original

    valid, rejected, summary = validate_data(sources)

    assert summary["count_reconciliation_passed"]
    assert len(valid) > 0
    assert len(valid) + len(rejected) == len(original)


def test_repeat_batch_validation(sources):

    valid1, rejected1, summary1 = validate_data(sources)
    valid2, rejected2, summary2 = validate_data(sources)

    pd.testing.assert_frame_equal(valid1, valid2)
    pd.testing.assert_frame_equal(rejected1, rejected2)

    assert summary1 == summary2
    assert valid2["order_id"].is_unique


def test_validated_referential_integrity(sources):

    valid, rejected, summary = validate_data(sources)

    for key, master in [
        ("customer_id", "customers"),
        ("product_id", "products"),
        ("store_id", "stores")
    ]:

        assert valid[key].astype(str).str.strip().isin(
            sources[master][key].astype(str).str.strip()
        ).all()

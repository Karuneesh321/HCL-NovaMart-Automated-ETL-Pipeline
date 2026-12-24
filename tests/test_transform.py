"""Tests for reusable NovaMart sales transformation functions."""

import pandas as pd
import pytest

from src.transformation import transform as transformation
from src.transformation.transform import (
    calculate_sales_amounts,
    clean_text_columns,
    convert_data_types,
    enrich_sales_data,
    standardize_columns,
)


def test_standardize_columns_lowercases_and_replaces_separators():
    frame = pd.DataFrame([[1, 2, 3]], columns=[" Order Date ", "Unit Price($)", "Customer   ID"])

    result = standardize_columns(frame)

    assert result.columns.tolist() == ["order_date", "unit_price", "customer_id"]
    assert frame.columns.tolist() == [" Order Date ", "Unit Price($)", "Customer   ID"]


def test_clean_text_columns_trims_and_standardizes_city_and_category_only():
    frame = pd.DataFrame({
        "customer_id": [" c001 "],
        "customer_name": ["  ananya Rao  "],
        "city": ["  bengaluru  "],
        "category": [" home & kitchen "],
    })

    result = clean_text_columns(frame)

    assert result.iloc[0].to_dict() == {
        "customer_id": "c001",
        "customer_name": "ananya Rao",
        "city": "Bengaluru",
        "category": "Home & Kitchen",
    }


def test_convert_data_types_converts_dates_and_sales_numbers():
    frame = pd.DataFrame({
        "order_date": ["2025-03-09", "bad-date"],
        "quantity": ["2", "3"],
        "unit_price": ["10.25", "20"],
        "discount": ["1.25", "0"],
    })

    result = convert_data_types(frame)

    assert pd.api.types.is_datetime64_any_dtype(result["order_date"])
    assert pd.isna(result.loc[1, "order_date"])
    assert str(result["quantity"].dtype) == "Int64"
    assert pd.api.types.is_numeric_dtype(result["unit_price"])
    assert pd.api.types.is_numeric_dtype(result["discount"])
    assert result.loc[0, "unit_price"] == 10.25


def test_calculate_sales_amounts_rounds_to_two_decimals():
    frame = pd.DataFrame({"quantity": [3], "unit_price": [10.235], "discount": [2.115]})

    result = calculate_sales_amounts(frame)

    assert result.loc[0, "gross_amount"] == 30.70
    assert result.loc[0, "net_sales"] == 28.58


def master_data():
    sales = pd.DataFrame({
        "order_id": ["O1", "O2"],
        "customer_id": ["C1", "MISSING"],
        "product_id": ["P1", "P1"],
        "store_id": ["S1", "S1"],
        "quantity": [1, 2],
        "unit_price": [100, 50],
        "discount": [0, 5],
    })
    customers = pd.DataFrame({"customer_id": ["C1"], "customer_name": ["Asha Rao"], "city": ["Pune"]})
    products = pd.DataFrame({"product_id": ["P1"], "product_name": ["Basmati Rice"], "category": ["Grocery"]})
    stores = pd.DataFrame({"store_id": ["S1"], "store_name": ["Pune Central"], "city": ["Pune"], "region": ["West"]})
    return sales, customers, products, stores


def test_enrich_sales_data_joins_masters_and_preserves_unmatched_keys():
    sales, customers, products, stores = master_data()

    result = enrich_sales_data(sales, customers, products, stores)

    assert len(result) == len(sales)
    assert result.loc[0, "customer_name"] == "Asha Rao"
    assert result.loc[0, "customer_city"] == "Pune"
    assert result.loc[0, "product_name"] == "Basmati Rice"
    assert result.loc[0, "category"] == "Grocery"
    assert result.loc[0, "store_name"] == "Pune Central"
    assert result.loc[0, "region"] == "West"
    assert result.loc[1, "customer_id"] == "MISSING"
    assert not result.loc[1, "customer_matched"]
    assert result["product_matched"].all() and result["store_matched"].all()


def test_enrich_sales_data_rejects_duplicate_master_keys():
    sales, customers, products, stores = master_data()
    customers = pd.concat([customers, customers], ignore_index=True)

    with pytest.raises(ValueError, match="duplicate 'customer_id'"):
        enrich_sales_data(sales, customers, products, stores)


def test_transform_data_runs_workflow_and_writes_all_sales(monkeypatch, tmp_path):
    sales, customers, products, stores = master_data()
    monkeypatch.setattr(transformation, "OUTPUT_PATH", tmp_path / "transformed_sales.csv")

    result = transformation.transform_data({
        "sales": sales,
        "customers": customers,
        "products": products,
        "stores": stores,
    })

    assert len(result) == 2
    assert result["gross_amount"].tolist() == [100.0, 100.0]
    assert result["net_sales"].tolist() == [100.0, 95.0]


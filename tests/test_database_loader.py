
import pandas as pd
import pytest
from sqlalchemy import text
from src.loading.load import load_sales_data

@pytest.fixture
def db_engine():
    from src.database.connection import get_db_connection

    engine = get_db_connection()

    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS sales_loader_test"))
        connection.execute(text("""
            CREATE TABLE sales_loader_test (
                order_id VARCHAR(30) PRIMARY KEY,
                order_date DATETIME,
                customer_id VARCHAR(30),
                product_id VARCHAR(30),
                quantity INT,
                unit_price DECIMAL(12,2),
                discount DECIMAL(12,2),
                store_id VARCHAR(30),
                gross_amount DECIMAL(14,2),
                net_sales DECIMAL(14,2),
                customer_name VARCHAR(150),
                customer_city VARCHAR(100),
                customer_matched BOOLEAN,
                product_name VARCHAR(150),
                category VARCHAR(100),
                product_matched BOOLEAN,
                store_name VARCHAR(150),
                region VARCHAR(50),
                store_matched BOOLEAN,
                CONSTRAINT chk_sales_quantity CHECK (quantity >= 0)
            ) ENGINE=InnoDB
        """))

    yield engine

    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS sales_loader_test"))

    engine.dispose()


def make_sales_data(order_ids):
    rows = []
    for order_id in order_ids:
        rows.append({
            "order_id": order_id,
            "order_date": "2025-02-02",
            "customer_id": "C001",
            "product_id": "P001",
            "quantity": 2,
            "unit_price": 100.00,
            "discount": 10.00,
            "store_id": "S001",
            "gross_amount": 200.00,
            "net_sales": 190.00,
            "customer_name": "Test Customer",
            "customer_city": "Bengaluru",
            "customer_matched": True,
            "product_name": "Test Product",
            "category": "Electronics",
            "product_matched": True,
            "store_name": "Test Store",
            "region": "South",
            "store_matched": True
        })
    return pd.DataFrame(rows)


def get_order_count(engine):
    with engine.connect() as connection:
        return connection.execute(
            text("SELECT COUNT(*) FROM sales_loader_test")
        ).scalar_one()


def test_db05_same_batch_rerun(db_engine):
    dataframe = make_sales_data(["DB05_001", "DB05_002"])

    first_count = load_sales_data(dataframe, db_engine, "sales_loader_test")
    second_count = load_sales_data(dataframe, db_engine, "sales_loader_test")

    assert first_count == 2
    assert second_count == 2
    assert get_order_count(db_engine) == 2


def test_db07_incremental_loading(db_engine):
    first_batch = make_sales_data(["DB07_001", "DB07_002"])
    load_sales_data(first_batch, db_engine, "sales_loader_test")

    incremental_batch = make_sales_data(["DB07_002", "DB07_003"])
    incremental_batch.loc[
        incremental_batch["order_id"] == "DB07_002", "quantity"
    ] = 5

    loaded_count = load_sales_data(
        incremental_batch, db_engine, "sales_loader_test"
    )

    assert loaded_count == 2
    assert get_order_count(db_engine) == 3

    with db_engine.connect() as connection:
        quantity = connection.execute(text("""
            SELECT quantity FROM sales_loader_test
            WHERE order_id = 'DB07_002'
        """)).scalar_one()

    assert quantity == 5


def test_insert_failure_rolls_back_batch(db_engine):
    order_ids = [f"ROLLBACK_{i:04d}" for i in range(1001)]
    dataframe = make_sales_data(order_ids)

    # The final row violates the database CHECK constraint.
    dataframe.loc[dataframe.index[-1], "quantity"] = -1

    with pytest.raises(Exception):
        load_sales_data(dataframe, db_engine, "sales_loader_test")

    # Earlier inserted rows must also be rolled back.
    assert get_order_count(db_engine) == 0


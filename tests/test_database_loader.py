
import os

import pandas as pd
import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.engine import URL

from src.loading.load import load_sales_data


@pytest.fixture
def db_engine():
    if os.getenv("NOVAMART_RUN_MYSQL_TESTS") != "1":
        pytest.skip(
            "Set NOVAMART_RUN_MYSQL_TESTS=1 to opt in to isolated MySQL tests."
        )

    database = os.getenv("NOVAMART_TEST_DB_NAME")

    if not database:
        pytest.skip(
            "Set NOVAMART_TEST_DB_NAME=novamart_etl_test_db to run MySQL tests."
        )

    if database != "novamart_etl_test_db":
        pytest.fail(
            "NOVAMART_TEST_DB_NAME must equal novamart_etl_test_db exactly."
        )

    user = os.getenv("DB_USER")
    password = os.getenv("DB_PASSWORD")
    host = os.getenv("DB_HOST")

    if not user or password is None or not host:
        pytest.skip(
            "Set DB_USER, DB_PASSWORD, and DB_HOST for isolated MySQL tests."
        )

    port = int(os.getenv("DB_PORT", "3306"))

    engine = create_engine(
        URL.create(
            "mysql+pymysql",
            username=user,
            password=password,
            host=host,
            port=port,
            database=database,
        ),
        pool_pre_ping=True,
    )

    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS sales_loader_test"))

        connection.execute(
            text("""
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
            """)
        )

    try:
        yield engine
    finally:
        with engine.begin() as connection:
            connection.execute(
                text("DROP TABLE IF EXISTS sales_loader_test")
            )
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
            "store_matched": True,
        })

    return pd.DataFrame(rows)


def get_order_count(engine):
    with engine.connect() as connection:
        return connection.execute(
            text("SELECT COUNT(*) FROM sales_loader_test")
        ).scalar_one()


def test_db05_same_batch_rerun(db_engine):
    dataframe = make_sales_data(["DB05_001", "DB05_002"])

    first_count = load_sales_data(
        dataframe, db_engine, "sales_loader_test"
    )

    second_count = load_sales_data(
        dataframe, db_engine, "sales_loader_test"
    )

    assert first_count == 2
    assert second_count == 2
    assert get_order_count(db_engine) == 2


def test_db07_incremental_loading(db_engine):
    first_batch = make_sales_data(["DB07_001", "DB07_002"])

    load_sales_data(
        first_batch, db_engine, "sales_loader_test"
    )

    incremental_batch = make_sales_data(["DB07_002", "DB07_003"])

    incremental_batch.loc[
        incremental_batch["order_id"] == "DB07_002",
        "quantity",
    ] = 5

    loaded_count = load_sales_data(
        incremental_batch, db_engine, "sales_loader_test"
    )

    assert loaded_count == 2
    assert get_order_count(db_engine) == 3

    with db_engine.connect() as connection:
        quantity = connection.execute(
            text("""
                SELECT quantity
                FROM sales_loader_test
                WHERE order_id = 'DB07_002'
            """)
        ).scalar_one()

    assert quantity == 5


def test_insert_failure_rolls_back_batch(db_engine):
    order_ids = [f"ROLLBACK_{i:04d}" for i in range(1001)]
    dataframe = make_sales_data(order_ids)

    # The first 1000-row batch succeeds, then the second batch fails.
    dataframe.loc[dataframe.index[-1], "quantity"] = -1

    attempted_batches = []
    successful_batches = []

    def record_batch_attempt(
        connection, cursor, statement, parameters, context, executemany
    ):
        if (
            "sales_loader_test" in statement.lower()
            and statement.lstrip().lower().startswith("insert")
        ):
            attempted_batches.append(
                len(parameters) if executemany else 1
            )

    def record_successful_batch(
        connection, cursor, statement, parameters, context, executemany
    ):
        if (
            "sales_loader_test" in statement.lower()
            and statement.lstrip().lower().startswith("insert")
        ):
            successful_batches.append(
                len(parameters) if executemany else 1
            )

    event.listen(
        db_engine, "before_cursor_execute", record_batch_attempt
    )

    event.listen(
        db_engine, "after_cursor_execute", record_successful_batch
    )

    try:
        with pytest.raises(OperationalError) as error:
            load_sales_data(
                dataframe, db_engine, "sales_loader_test"
            )
    finally:
        event.remove(
            db_engine, "before_cursor_execute", record_batch_attempt
        )

        event.remove(
            db_engine, "after_cursor_execute", record_successful_batch
        )

    assert attempted_batches == [1000, 1]
    assert successful_batches == [1000]
    assert error.value.orig.args[0] == 3819

    # Earlier inserted rows must also be rolled back.
    assert get_order_count(db_engine) == 0


"""Load transformed NovaMart sales data into MySQL safely."""

import logging
import re

import pandas as pd
from sqlalchemy import MetaData, Table
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.engine import Engine

LOGGER = logging.getLogger(__name__)

REQUIRED_COLUMNS = [
    "order_id", "order_date", "customer_id", "product_id",
    "quantity", "unit_price", "discount", "store_id",
    "gross_amount", "net_sales", "customer_name", "customer_city",
    "customer_matched", "product_name", "category", "product_matched",
    "store_name", "region", "store_matched"
]


def load_sales_data(
    dataframe: pd.DataFrame,
    engine: Engine,
    table_name: str = "sales"
) -> int:
    """Insert new orders and update existing orders atomically."""

    if dataframe.empty:
        LOGGER.warning("No sales records available for loading.")
        return 0

    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table_name):
        raise ValueError("Invalid table name.")

    missing_columns = set(REQUIRED_COLUMNS) - set(dataframe.columns)
    if missing_columns:
        raise ValueError(
            f"Missing required columns: {sorted(missing_columns)}"
        )

    sales_data = dataframe[REQUIRED_COLUMNS].copy()

    if sales_data["order_id"].isna().any():
        raise ValueError("order_id cannot contain NULL values.")

    if sales_data["order_id"].duplicated().any():
        raise ValueError("Duplicate order_id values found in input data.")

    records = sales_data.to_dict(orient="records")

    try:
        with engine.begin() as connection:
            metadata = MetaData()
            sales_table = Table(
                table_name,
                metadata,
                autoload_with=connection
            )

            # Keep the statement parameterized and pass each chunk separately.
            # MySQL's dialect-specific ON DUPLICATE KEY UPDATE is supported by
            # MySQL and MariaDB and works with SQLAlchemy executemany batches.
            insert_statement = mysql_insert(sales_table)

            update_values = {
                column: insert_statement.inserted[column]
                for column in REQUIRED_COLUMNS
                if column != "order_id"
            }

            upsert_statement = insert_statement.on_duplicate_key_update(
                **update_values
            )

            for start in range(0, len(records), 1000):
                connection.execute(upsert_statement, records[start:start + 1000])

        LOGGER.info(
            "Successfully loaded or updated %d sales records.",
            len(records)
        )
        return len(records)

    except Exception:
        LOGGER.exception("Failed to load sales data into MySQL.")
        raise


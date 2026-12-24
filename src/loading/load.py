
"""Load transformed NovaMart sales data into MySQL."""

import logging

import pandas as pd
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
    """Insert transformed sales records into the MySQL sales table."""

    if dataframe.empty:
        LOGGER.warning("No sales records available for loading.")
        return 0

    missing_columns = set(REQUIRED_COLUMNS) - set(dataframe.columns)

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {sorted(missing_columns)}"
        )

    sales_data = dataframe[REQUIRED_COLUMNS].copy()

    try:
        with engine.begin() as connection:
            sales_data.to_sql(
                name=table_name,
                con=connection,
                if_exists="append",
                index=False,
                chunksize=1000,
                method="multi"
            )

        loaded_count = len(sales_data)
        LOGGER.info("Successfully loaded %d sales records.", loaded_count)
        return loaded_count

    except Exception:
        LOGGER.exception("Failed to load sales data into MySQL.")
        raise


"""Load transformed NovaMart sales data into MySQL."""

import logging
import re

import pandas as pd
from sqlalchemy import text, bindparam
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
    """Load sales data safely, replacing existing matching order IDs."""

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

    order_ids = sales_data["order_id"].tolist()

    try:
        with engine.begin() as connection:
            delete_query = text(
                f"DELETE FROM `{table_name}` WHERE order_id IN :order_ids"
            ).bindparams(bindparam("order_ids", expanding=True))

            connection.execute(
                delete_query,
                {"order_ids": order_ids}
            )

            sales_data.to_sql(
                name=table_name,
                con=connection,
                if_exists="append",
                index=False,
                chunksize=1000,
                method="multi"
            )

        loaded_count = len(sales_data)
        LOGGER.info(
            "Successfully loaded or replaced %d sales records.",
            loaded_count
        )
        return loaded_count

    except Exception:
        LOGGER.exception("Failed to load sales data into MySQL.")
        raise

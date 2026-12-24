
"""Load transformed NovaMart sales data into MySQL."""

import logging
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

    if dataframe.empty:
        LOGGER.warning("No sales records available.")
        return 0

    missing = set(REQUIRED_COLUMNS) - set(dataframe.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")

    sales_data = dataframe[REQUIRED_COLUMNS].copy()
    sales_data = sales_data.drop_duplicates(
        subset=["order_id"], keep="last"
    )

    order_ids = sales_data["order_id"].tolist()

    try:
        with engine.begin() as connection:
            delete_query = text(
                f"DELETE FROM `{table_name}` WHERE order_id IN :order_ids"
            ).bindparams(bindparam("order_ids", expanding=True))

            connection.execute(
                delete_query, {"order_ids": order_ids}
            )

            sales_data.to_sql(
                name=table_name,
                con=connection,
                if_exists="append",
                index=False,
                chunksize=1000,
                method="multi"
            )

        LOGGER.info("Loaded %d sales records.", len(sales_data))
        return len(sales_data)

    except Exception:
        LOGGER.exception("Failed to load sales data.")
        raise

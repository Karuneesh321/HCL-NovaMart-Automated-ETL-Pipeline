"""Read-only verification of transformed sales loaded to MySQL."""

from __future__ import annotations

import os
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pandas as pd
from sqlalchemy import bindparam, text

from src.database.connection import get_db_connection
from src.loading.load import REQUIRED_COLUMNS


TARGET_DATABASE = "novamart_etl_test_db"
TRANSFORMED_FILE = (
    Path(__file__).resolve().parent / "data" / "processed" / "transformed_sales.csv"
)
MONEY_COLUMNS = {"unit_price", "discount", "gross_amount", "net_sales"}
BOOLEAN_COLUMNS = {"customer_matched", "product_matched", "store_matched"}


def canonical(column: str, value):
    if pd.isna(value):
        return None
    if column == "order_date":
        return pd.Timestamp(value).date().isoformat()
    if column in MONEY_COLUMNS:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    if column == "quantity":
        return int(value)
    if column in BOOLEAN_COLUMNS:
        if isinstance(value, str):
            return value.strip().lower() in {"true", "1", "yes", "y"}
        return bool(value)
    return str(value)


def main() -> int:
    if os.environ.get("DB_NAME") != TARGET_DATABASE:
        print("ABORT: DB_NAME must be novamart_etl_test_db.")
        return 2
    if not TRANSFORMED_FILE.is_file():
        print("ABORT: transformed_sales.csv is missing in the isolated project.")
        return 2
    if len(REQUIRED_COLUMNS) != 19:
        print("ABORT: loader contract is not the expected 19 columns.")
        return 2

    transformed = pd.read_csv(TRANSFORMED_FILE)
    missing = sorted(set(REQUIRED_COLUMNS) - set(transformed.columns))
    if missing:
        print("ABORT: transformed CSV is missing required columns: " + ",".join(missing))
        return 2
    transformed = transformed[REQUIRED_COLUMNS]
    expected_ids = transformed["order_id"].astype(str).tolist()
    duplicate_input_ids = int(transformed["order_id"].duplicated().sum())

    engine = None
    try:
        engine = get_db_connection()
        with engine.connect() as connection:
            active_database = connection.execute(text("SELECT DATABASE()")).scalar_one()
            if active_database != TARGET_DATABASE:
                print("ABORT: active connection is not novamart_etl_test_db.")
                return 2
            actual_columns = connection.execute(
                text("""
                    SELECT COLUMN_NAME
                    FROM information_schema.columns
                    WHERE table_schema = :database_name
                      AND table_name = 'sales'
                    ORDER BY ORDINAL_POSITION
                """),
                {"database_name": TARGET_DATABASE},
            ).scalars().all()
            total_rows = connection.execute(text("SELECT COUNT(*) FROM sales")).scalar_one()

            if expected_ids:
                statement = text(
                    "SELECT " + ", ".join(REQUIRED_COLUMNS) +
                    " FROM sales WHERE order_id IN :order_ids"
                ).bindparams(bindparam("order_ids", expanding=True))
                database_rows = connection.execute(
                    statement, {"order_ids": expected_ids}
                ).mappings().all()
            else:
                database_rows = []

        actual_by_id = {str(row["order_id"]): row for row in database_rows}
        expected_id_set = set(expected_ids)
        actual_id_set = set(actual_by_id)
        missing_ids = expected_id_set - actual_id_set
        mismatch_columns = set()
        value_mismatch_rows = 0

        for _, expected_row in transformed.iterrows():
            order_id = str(expected_row["order_id"])
            actual_row = actual_by_id.get(order_id)
            if actual_row is None:
                continue
            row_mismatched = False
            for column in REQUIRED_COLUMNS:
                try:
                    expected_value = canonical(column, expected_row[column])
                    actual_value = canonical(column, actual_row[column])
                except (ValueError, TypeError, InvalidOperation, OverflowError):
                    expected_value = object()
                    actual_value = object()
                if expected_value != actual_value:
                    mismatch_columns.add(column)
                    row_mismatched = True
            if row_mismatched:
                value_mismatch_rows += 1

        table_schema_matches = list(actual_columns) == list(REQUIRED_COLUMNS)
        row_count_matches = int(total_rows) == len(transformed)
        records_match = (
            table_schema_matches
            and duplicate_input_ids == 0
            and not missing_ids
            and not mismatch_columns
        )

        print(f"database={TARGET_DATABASE}")
        print(f"sales_table_rows={int(total_rows)}")
        print(f"transformed_rows={len(transformed)}")
        print(f"matched_transformed_order_ids={len(actual_id_set)}")
        print(f"missing_transformed_order_ids={len(missing_ids)}")
        print(f"rows_outside_transformed_output={max(0, int(total_rows) - len(actual_id_set))}")
        print(f"duplicate_transformed_order_ids={duplicate_input_ids}")
        print(f"value_mismatch_rows={value_mismatch_rows}")
        print(f"mismatch_columns={','.join(sorted(mismatch_columns)) or 'none'}")
        print(f"table_schema_matches_loader={table_schema_matches}")
        print(f"row_count_matches_transformed={row_count_matches}")
        print(f"transformed_records_match={records_match}")
        return 0 if records_match and row_count_matches else 1
    except Exception as exc:
        print(f"LOAD VERIFICATION FAILED ({type(exc).__name__}).")
        return 1
    finally:
        if engine is not None:
            try:
                engine.dispose()
            except Exception as exc:
                print(f"ENGINE DISPOSE WARNING ({type(exc).__name__}).")


if __name__ == "__main__":
    sys.exit(main())

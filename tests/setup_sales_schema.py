"""Create only the missing sales table in novamart_etl_test_db."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from sqlalchemy import text

from src.database.connection import get_db_connection
from src.loading.load import REQUIRED_COLUMNS


TARGET_DATABASE = "novamart_etl_test_db"
SCHEMA_FILE = Path(__file__).resolve().parent / "sql" / "02_create_tables.sql"


def main() -> int:
    if os.environ.get("DB_NAME") != TARGET_DATABASE:
        print("ABORT: DB_NAME must be novamart_etl_test_db.")
        return 2

    sql_source = SCHEMA_FILE.read_text(encoding="utf-8")
    matches = re.findall(
        r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+sales\s*"
        r"\([\s\S]*?\)\s*ENGINE\s*=\s*InnoDB\s*;",
        sql_source,
        flags=re.IGNORECASE,
    )
    if len(matches) != 1:
        print("ABORT: expected exactly one InnoDB sales CREATE statement in the SQL file.")
        return 2
    if len(REQUIRED_COLUMNS) != 19:
        print("ABORT: loader contract is not the expected 19 columns.")
        return 2

    engine = None
    try:
        engine = get_db_connection()
        with engine.connect() as connection:
            active_database = connection.execute(text("SELECT DATABASE()")).scalar_one()
            if active_database != TARGET_DATABASE:
                print("ABORT: active connection is not novamart_etl_test_db.")
                return 2
            exists = connection.execute(
                text("""
                    SELECT COUNT(*)
                    FROM information_schema.tables
                    WHERE table_schema = :database_name
                      AND table_name = 'sales'
                """),
                {"database_name": TARGET_DATABASE},
            ).scalar_one()

        created = not bool(exists)
        if created:
            # Only the extracted CREATE TABLE statement is executed. The source
            # file's CREATE DATABASE and USE statements are never run.
            with engine.begin() as connection:
                connection.execute(text(matches[0]))

        with engine.connect() as connection:
            active_database = connection.execute(text("SELECT DATABASE()")).scalar_one()
            columns = connection.execute(
                text("""
                    SELECT COLUMN_NAME
                    FROM information_schema.columns
                    WHERE table_schema = :database_name
                      AND table_name = 'sales'
                    ORDER BY ORDINAL_POSITION
                """),
                {"database_name": TARGET_DATABASE},
            ).scalars().all()

        if active_database != TARGET_DATABASE:
            print("FAIL: active database changed unexpectedly.")
            return 1
        matches_loader = list(columns) == list(REQUIRED_COLUMNS)
        print(f"database={TARGET_DATABASE}")
        print(f"sales_table={'created' if created else 'already existed'}")
        print(f"column_count={len(columns)}")
        print(f"matches_loader_19_columns={matches_loader}")
        if not matches_loader:
            print(f"expected_columns={','.join(REQUIRED_COLUMNS)}")
            print(f"actual_columns={','.join(columns)}")
            return 1
        return 0
    except Exception as exc:
        print(f"SCHEMA SETUP FAILED ({type(exc).__name__}).")
        return 1
    finally:
        if engine is not None:
            try:
                engine.dispose()
            except Exception as exc:
                print(f"ENGINE DISPOSE WARNING ({type(exc).__name__}).")


if __name__ == "__main__":
    sys.exit(main())

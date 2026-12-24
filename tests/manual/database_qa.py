from pathlib import Path
from getpass import getpass
from decimal import Decimal

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from src.loading.load import load_sales_data

password = getpass("MySQL root password: ")

engine = create_engine(
    URL.create(
        "mysql+pymysql",
        username="root",
        password=password,
        host="127.0.0.1",
        port=3306,
        database="NovaMart_QA_Test_DB"
    ),
    pool_pre_ping=True
)

source = Path(
    "../NovaMart-Integration-QA/"
    "data/processed/transformed_sales.csv"
)

sales = pd.read_csv(source)
sales["order_date"] = pd.to_datetime(
    sales["order_date"]
).dt.date

results = []

def record(test_id, scenario, passed, details):
    result = {
        "test_id": test_id,
        "scenario": scenario,
        "status": "PASS" if passed else "FAIL",
        "details": str(details)
    }
    results.append(result)
    print(
        f"{test_id} | {result['status']} | "
        f"{scenario} | {details}"
    )

def count_records():
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT COUNT(*) FROM sales")
        ).scalar_one()

def total_revenue():
    with engine.connect() as conn:
        return conn.execute(
            text(
                "SELECT COALESCE(SUM(net_sales), 0) "
                "FROM sales"
            )
        ).scalar_one()

try:

    print("\n========== DATABASE QA ==========")

    with engine.connect() as conn:
        database = conn.execute(
            text("SELECT DATABASE()")
        ).scalar_one()

    assert database.lower() == "novamart_qa_test_db"

    record(
        "DB-01", "Database connection",
        True, database
    )

    assert count_records() == 0, (
        "QA database must be empty before testing."
    )

    with engine.connect() as conn:
        columns = conn.execute(text("""
            SELECT COLUMN_NAME
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
            AND TABLE_NAME = 'sales'
        """)).scalars().all()

    record(
        "DB-02", "Schema compatibility",
        set(columns) == set(sales.columns),
        f"DB={len(columns)}, DataFrame={len(sales.columns)}"
    )

    loaded = load_sales_data(sales, engine)

    baseline = count_records()
    baseline_revenue = total_revenue()

    record(
        "DB-03", "Initial batch loading",
        loaded == len(sales) == baseline,
        f"Loaded={loaded}, Database={baseline}"
    )

    expected_revenue = sum(
        Decimal(str(value)).quantize(Decimal("0.01"))
        for value in sales["net_sales"]
    )

    record(
        "DB-04", "Revenue reconciliation",
        baseline_revenue == expected_revenue,
        f"Expected={expected_revenue}, "
        f"Actual={baseline_revenue}"
    )

    try:
        load_sales_data(sales, engine)

        record(
            "DB-05", "Safe same-batch rerun",
            count_records() == baseline,
            f"Records={count_records()}"
        )

    except Exception as exc:
        record(
            "DB-05", "Safe same-batch rerun",
            False, type(exc).__name__
        )

    record(
        "DB-06", "Duplicate storage prevention",
        count_records() == baseline,
        f"Records={count_records()}"
    )

    new_record = sales.iloc[[0]].copy()
    new_record["order_id"] = "QA-NEW-001"

    mixed = pd.concat(
        [new_record, sales.iloc[[0]]],
        ignore_index=True
    )

    try:
        load_sales_data(mixed, engine)

        record(
            "DB-07", "Incremental mixed batch",
            count_records() == baseline + 1,
            f"Records={count_records()}"
        )

    except Exception as exc:
        record(
            "DB-07", "Incremental mixed batch",
            False, type(exc).__name__
        )

    with engine.connect() as conn:
        new_count = conn.execute(text("""
            SELECT COUNT(*) FROM sales
            WHERE order_id = 'QA-NEW-001'
        """)).scalar_one()

    # Force a failure in a later chunk after valid
    # records have been submitted in the first chunk.

    before_rollback = count_records()

    rollback_rows = pd.concat(
        [sales.iloc[[0]]] * 1000,
        ignore_index=True
    )

    rollback_rows["order_id"] = [
        f"QA-RB-{i:05d}" for i in range(1000)
    ]

    rollback_batch = pd.concat(
        [rollback_rows, sales.iloc[[0]]],
        ignore_index=True
    )

    failed = False

    try:
        load_sales_data(rollback_batch, engine)
    except Exception:
        failed = True

    with engine.connect() as conn:
        rollback_count = conn.execute(text("""
            SELECT COUNT(*) FROM sales
            WHERE order_id LIKE 'QA-RB-%'
        """)).scalar_one()

    record(
        "DB-08", "Multi-chunk transaction rollback",
        failed and rollback_count == 0
        and count_records() == before_rollback,
        f"Failed={failed}, "
        f"Residual records={rollback_count}"
    )

    print("\n========== FINAL DATABASE QA ==========")

    report = pd.DataFrame(results)

    report.to_csv(
        "reports/testing/database_qa_results.csv",
        index=False
    )

    print(report.to_string(index=False))

    print("\nPassed:", (report.status == "PASS").sum())
    print("Failed:", (report.status == "FAIL").sum())

finally:
    engine.dispose()

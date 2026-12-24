import os
import csv
import importlib
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from sqlalchemy import event, text

pipeline = importlib.import_module("src.main")
from src.database.connection import get_db_connection

assert os.getenv("DB_NAME") == "novamart_final_qa_db", \
    "Only the isolated QA database is permitted."

raw = Path("data/raw/sales_orders.csv")
original = raw.read_bytes()
results = []
attempted = []
completed = []

def record(test, passed, details):
    status = "PASS" if passed else "FAIL"
    results.append([test, status, details])
    print(f"{test}: {status} | {details}")

def snapshot():
    engine = get_db_connection()
    try:
        with engine.connect() as conn:
            row = conn.execute(text("""
                SELECT COUNT(*), COUNT(DISTINCT order_id),
                       SUM(net_sales)
                FROM sales
            """)).one()
            return tuple(row)
    finally:
        engine.dispose()

baseline = snapshot()
assert baseline[0] == baseline[1] == 453
assert str(baseline[2]) == "3110766.94"

processed = pd.read_csv(
    "data/processed/transformed_sales.csv"
)
source = pd.read_csv(raw)

sample = source[
    source["order_id"] == processed.iloc[0]["order_id"]
].iloc[0]

batch = pd.DataFrame([sample.to_dict()] * 1200)
batch["order_id"] = [
    f"QA-PART-{i:05d}" for i in range(1200)
]

def before_execute(conn, cursor, statement,
                   parameters, context, executemany):
    if statement.lstrip().upper().startswith("INSERT"):
        attempted.append(len(parameters) if executemany else 1)
        if len(attempted) == 2:
            raise RuntimeError("QA injected second-chunk failure")

def after_execute(conn, cursor, statement,
                  parameters, context, executemany):
    if statement.lstrip().upper().startswith("INSERT"):
        completed.append(len(parameters) if executemany else 1)

def failing_engine():
    engine = get_db_connection()
    event.listen(engine, "before_cursor_execute", before_execute)
    event.listen(engine, "after_cursor_execute", after_execute)
    return engine

try:
    batch.to_csv(raw, index=False)

    with patch.object(
        pipeline, "get_db_connection",
        side_effect=failing_engine
    ):
        failed = pipeline.main()

    record("INC06-A First chunk executed",
           completed == [1000], str(completed))

    record("INC06-B Second chunk failure",
           attempted == [1000, 200]
           and failed.get("status") == "failed",
           str(attempted))

    record("INC06-C Transaction rollback",
           snapshot() == baseline,
           str(snapshot()))

    record("INC06-D Failure audit",
           failed.get("status") == "failed"
           and failed.get("audit_log_status") == "available",
           str(failed.get("run_id")))

finally:
    raw.write_bytes(original)

recovered = pipeline.main()

record("INC06-E Pipeline recovery",
       recovered.get("status") == "success",
       str(recovered.get("run_id")))

record("INC06-F Final database integrity",
       snapshot() == baseline, str(snapshot()))

record("INC06-G Source restoration",
       raw.read_bytes() == original,
       "Original CSV restored")

report = Path("reports/testing/partial_load_recovery.csv")

with report.open("w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["test", "status", "details"])
    writer.writerows(results)

print("\n===== FINAL PARTIAL LOAD QA =====")
for row in results:
    print(" | ".join(row))

print("Passed:", sum(r[1] == "PASS" for r in results))
print("Total:", len(results))
print("Report:", report)

if any(r[1] != "PASS" for r in results):
    raise SystemExit(1)

from getpass import getpass
from pathlib import Path
import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError

password = getpass("MySQL root password: ")

def make_engine(port):
    return create_engine(
        URL.create(
            "mysql+pymysql",
            username="root",
            password=password,
            host="127.0.0.1",
            port=port,
            database="NovaMart_QA_Test_DB"
        ),
        connect_args={"connect_timeout": 3}
    )

results = []

print("========== INC-05 DATABASE FAILURE ==========")

engine = make_engine(63306)

try:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))

    results.append({
        "test_id": "INC-05-A",
        "scenario": "Unavailable database endpoint",
        "status": "FAIL",
        "details": "Unexpected connection success"
    })

except OperationalError as exc:
    results.append({
        "test_id": "INC-05-A",
        "scenario": "Unavailable database endpoint",
        "status": "PASS",
        "details": type(exc).__name__
    })

finally:
    engine.dispose()

print("========== DATABASE RECOVERY ==========")

engine = make_engine(3306)

try:
    with engine.connect() as conn:
        count = conn.execute(
            text("SELECT COUNT(*) FROM sales")
        ).scalar_one()

    results.append({
        "test_id": "INC-05-B",
        "scenario": "Restore database connectivity",
        "status": "PASS" if count == 453 else "FAIL",
        "details": f"Preserved records={count}"
    })

finally:
    engine.dispose()

report = pd.DataFrame(results)

Path("reports/testing").mkdir(
    parents=True, exist_ok=True
)

report.to_csv(
    "reports/testing/database_connection_recovery.csv",
    index=False
)

print(report.to_string(index=False))

from pathlib import Path
from getpass import getpass
from collections import Counter
from decimal import Decimal
import pandas as pd
import mysql.connector

ROOT = Path(__file__).resolve().parent.parent

# Read transformed data
df = pd.read_csv(
    ROOT / "data/processed/transformed_sales.csv",
    dtype={"order_id": str, "net_sales": str}
)

expected_count = len(df)
expected_sales = sum(
    Decimal(value) for value in df["net_sales"]
)

# Connect to MySQL
connection = mysql.connector.connect(
    host="localhost",
    user="root",
    password=getpass("Enter MySQL password: "),
    database="novamart_etl_db"
)

cursor = connection.cursor()

try:
    cursor.execute(
        "SELECT order_id, net_sales FROM sales"
    )
    rows = cursor.fetchall()
finally:
    cursor.close()
    connection.close()

# Calculate database metrics
loaded_count = len(rows)
loaded_sales = sum(
    (row[1] for row in rows),
    Decimal("0.00")
)

expected_ids = Counter(df["order_id"])
loaded_ids = Counter(row[0] for row in rows)

missing_orders = sum(
    (expected_ids - loaded_ids).values()
)

unexpected_orders = sum(
    (loaded_ids - expected_ids).values()
)

duplicates = loaded_count - len(loaded_ids)

count_difference = expected_count - loaded_count
sales_difference = expected_sales - loaded_sales

expected_amounts = {
    row.order_id: Decimal(row.net_sales)
    for row in df.itertuples()
}

mismatched_sales = sum(
    amount != expected_amounts[order_id]
    for order_id, amount in rows
    if order_id in expected_amounts
)

status = "PASSED" if (
    count_difference == 0
    and sales_difference == 0
    and duplicates == 0
    and missing_orders == 0
    and unexpected_orders == 0
    and mismatched_sales == 0
) else "FAILED"

# Generate reconciliation report
report = pd.DataFrame({
    "Metric": [
        "Expected Records",
        "Loaded Records",
        "Record Count Difference",
        "Expected Net Sales",
        "Loaded Net Sales",
        "Revenue Difference",
        "Duplicate Orders",
        "Missing Orders",
        "Unexpected Orders",
        "Order Revenue Mismatches",
        "Reconciliation Status"
    ],
    "Value": [
        expected_count,
        loaded_count,
        count_difference,
        expected_sales,
        loaded_sales,
        sales_difference,
        duplicates,
        missing_orders,
        unexpected_orders,
        mismatched_sales,
        status
    ]
})

output_dir = ROOT / "reports/reconciliation"
output_dir.mkdir(parents=True, exist_ok=True)

report.to_csv(
    output_dir / "post_load_reconciliation.csv",
    index=False
)

print("\n===== POST-LOAD RECONCILIATION =====\n")
print(report.to_string(index=False))
print("\nReport generated successfully!")
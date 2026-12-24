from pathlib import Path
from collections import Counter
import pandas as pd
import json

ROOT = Path(__file__).resolve().parent.parent

# Read datasets
source = pd.read_csv(
    ROOT / "data/raw/sales_orders.csv",
    dtype={"order_id": str}
)

valid = pd.read_csv(
    ROOT / "reports/validation/validated_sales.csv",
    dtype={"order_id": str}
)

rejected = pd.read_csv(
    ROOT / "data/rejected/rejected_sales.csv",
    dtype={"order_id": str}
)

with open(
    ROOT / "reports/validation/validation_summary.json",
    encoding="utf-8"
) as file:
    summary = json.load(file)

# Record counts
source_count = len(source)
valid_count = len(valid)
rejected_count = len(rejected)

count_difference = source_count - (
    valid_count + rejected_count
)

# Compare order IDs, including repeated occurrences
source_ids = Counter(source["order_id"].fillna(""))
valid_ids = Counter(valid["order_id"].fillna(""))
rejected_ids = Counter(rejected["order_id"].fillna(""))

accounted_ids = valid_ids + rejected_ids

missing_orders = sum(
    (source_ids - accounted_ids).values()
)

unexpected_orders = sum(
    (accounted_ids - source_ids).values()
)

duplicate_orders = valid.duplicated(
    subset=["order_id"]
).sum()

# Calculate accepted and rejected sales amounts
def calculate_sales(df):
    quantity = pd.to_numeric(df["quantity"], errors="coerce")
    price = pd.to_numeric(df["unit_price"], errors="coerce")
    discount = pd.to_numeric(df["discount"], errors="coerce")

    amounts = quantity * price - discount
    if amounts.isna().any():
        return None

    return round(amounts.sum(), 2)


source_sales = calculate_sales(source)
valid_sales = calculate_sales(valid)
rejected_sales = calculate_sales(rejected)

if None not in (source_sales, valid_sales, rejected_sales):
    sales_difference = round(
        source_sales - valid_sales - rejected_sales, 2
    )
else:
    sales_difference = None

# Verify validation summary against actual files
summary_matches = (
    source_count == summary["source_count"]
    and valid_count == summary["valid_count"]
    and rejected_count == summary["rejected_count"]
)

# Determine reconciliation status
status = "PASSED" if (
    count_difference == 0
    and missing_orders == 0
    and unexpected_orders == 0
    and duplicate_orders == 0
    and sales_difference == 0
    and summary_matches
) else "REVIEW REQUIRED"

# Generate reconciliation report
report = pd.DataFrame({
    "Metric": [
        "Run ID",
        "Source Records",
        "Valid Records",
        "Rejected Records",
        "Record Count Difference",
        "Missing Orders",
        "Unexpected Orders",
        "Duplicate Valid Orders",
        "Source Net Sales",
        "Valid Net Sales",
        "Rejected Net Sales",
        "Sales Difference",
        "Validation Summary Matches",
        "Reconciliation Status"
    ],
    "Value": [
        summary["run_id"],
        source_count,
        valid_count,
        rejected_count,
        count_difference,
        missing_orders,
        unexpected_orders,
        duplicate_orders,
        source_sales,
        valid_sales,
        rejected_sales,
        sales_difference,
        summary_matches,
        status
    ]
})

# Save report
output_dir = ROOT / "reports/reconciliation"
output_dir.mkdir(parents=True, exist_ok=True)

report.to_csv(
    output_dir / "validation_reconciliation.csv",
    index=False
)

print("\n===== VALIDATION RECONCILIATION =====\n")
print(report.to_string(index=False))
print("\nReconciliation report generated successfully!")
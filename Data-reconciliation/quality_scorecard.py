from pathlib import Path
import pandas as pd
import json

ROOT = Path(__file__).resolve().parent.parent

# Read validation summary
summary_path = ROOT / "reports/validation/validation_summary.json"

with open(summary_path, "r", encoding="utf-8") as file:
    summary = json.load(file)

# Extract validation metrics
total = summary["source_count"]
valid = summary["valid_count"]
rejected = summary["rejected_count"]
duplicates = summary["duplicate_count"]
missing = summary["missing_mandatory_count"]
missing_cells = summary["missing_mandatory_cells"]

quality = round((valid / total) * 100, 2) if total else 0
rejection_rate = round((rejected / total) * 100, 2) if total else 0

# Check count reconciliation
status = "PASSED" if total == valid + rejected else "FAILED"

# Generate quality scorecard
scorecard = pd.DataFrame({
    "Metric": [
        "Run ID",
        "Total Source Records",
        "Valid Records",
        "Rejected Records",
        "Duplicate Records",
        "Rows With Missing Mandatory Values",
        "Missing Mandatory Cells",
        "Data Quality Percentage",
        "Rejection Percentage",
        "Count Reconciliation Status"
    ],
    "Value": [
        summary["run_id"],
        total,
        valid,
        rejected,
        duplicates,
        missing,
        missing_cells,
        quality,
        rejection_rate,
        status
    ]
})

# Generate validation rule breakdown
rule_report = pd.DataFrame(
    summary["rule_counts"].items(),
    columns=["Validation Rule", "Affected Records"]
)

# Create output directory
output_dir = ROOT / "reports/quality_scorecard"
output_dir.mkdir(parents=True, exist_ok=True)

# Save reports
scorecard.to_csv(
    output_dir / "quality_scorecard.csv",
    index=False
)

rule_report.to_csv(
    output_dir / "quality_rule_breakdown.csv",
    index=False
)

# Display results
print("\n===== DATA QUALITY SCORECARD =====\n")
print(scorecard.to_string(index=False))

print("\n===== VALIDATION RULE BREAKDOWN =====\n")
print(rule_report.to_string(index=False))

print("\nQuality reports generated successfully!")
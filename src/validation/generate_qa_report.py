"""Generate QA reports from actual pytest execution results."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

REPORT_DIR = Path("reports/testing")

reports = [
    ("Validation Unit Testing", "validation_test_results.xml"),
    ("Incident Simulation", "incident_test_results.xml"),
    ("Full Regression Testing", "full_regression_results.xml")
]

summary = []
details = []

for category, filename in reports:

    path = REPORT_DIR / filename

    if not path.exists():
        print(f"Missing report: {filename}")
        continue

    root = ET.parse(path).getroot()

    cases = root.findall(".//testcase")

    passed = failed = errors = skipped = 0

    for case in cases:

        if case.find("failure") is not None:
            status = "FAIL"
            failed += 1

        elif case.find("error") is not None:
            status = "ERROR"
            errors += 1

        elif case.find("skipped") is not None:
            status = "SKIPPED"
            skipped += 1

        else:
            status = "PASS"
            passed += 1

        details.append({
            "category": category,
            "test_module": case.get("classname"),
            "test_name": case.get("name"),
            "execution_seconds": case.get("time"),
            "status": status
        })

    total = len(cases)

    summary.append({
        "test_category": category,
        "total_tests": total,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "skipped": skipped,
        "pass_percentage": round(
            passed / total * 100, 2
        ) if total else 0,
        "status": (
            "PASS" if total and passed == total
            else "REVIEW"
        )
    })

summary_df = pd.DataFrame(summary)
details_df = pd.DataFrame(details)

summary_df.to_csv(
    REPORT_DIR / "qa_testing_summary.csv",
    index=False
)

details_df.to_csv(
    REPORT_DIR / "detailed_test_results.csv",
    index=False
)

print("=" * 85)
print("NOVAMART - AUTOMATED QA TESTING SUMMARY")
print("=" * 85)
print(summary_df.to_string(index=False))
print("\nQA reports generated successfully.")

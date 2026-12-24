"""Execute NovaMart validation and generate QA reports."""

import json
import uuid
from pathlib import Path

import pandas as pd

from src.extraction.extract import extract_all_sources
from src.main import load_config
from src.validation.validate import validate_data


def main():

    run_id = uuid.uuid4().hex
    config = load_config()
    sources = extract_all_sources()

    valid, rejected, summary = validate_data(
        sources,
        run_id=run_id,
        config=config
    )

    report_dir = Path("reports/validation")
    report_dir.mkdir(parents=True, exist_ok=True)

    reject_dir = Path("data/rejected")
    reject_dir.mkdir(parents=True, exist_ok=True)

    valid.to_csv(
        report_dir / "validated_sales.csv",
        index=False
    )

    rejected.to_csv(
        reject_dir / "rejected_sales.csv",
        index=False
    )

    flat_summary = {
        key: value
        for key, value in summary.items()
        if key != "rule_counts"
    }

    pd.DataFrame([flat_summary]).to_csv(
        report_dir / "validation_summary.csv",
        index=False
    )

    rule_report = pd.DataFrame([
        {
            "validation_rule": rule,
            "affected_records": count
        }
        for rule, count in summary["rule_counts"].items()
    ])

    rule_report.to_csv(
        report_dir / "validation_rule_results.csv",
        index=False
    )

    with open(
        report_dir / "validation_summary.json", "w"
    ) as file:
        json.dump(summary, file, indent=4)

    print("\n" + "=" * 65)
    print("NOVAMART - AUTOMATED DATA VALIDATION REPORT")
    print("=" * 65)

    for key, value in flat_summary.items():
        print(f"{key:35}: {value}")

    print("\nVALIDATION RULE RESULTS")
    print(rule_report.to_string(index=False))

    print("\nREJECTED RECORDS BY REASON")

    if rejected.empty:
        print("No rejected records.")
    else:
        print(
            rejected["rejection_reason"]
            .value_counts()
            .to_string()
        )

    print("\nReports generated successfully.")
    print("=" * 65)


if __name__ == "__main__":
    main()

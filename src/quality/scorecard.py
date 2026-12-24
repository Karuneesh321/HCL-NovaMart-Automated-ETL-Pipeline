"""Build data quality scorecards from the current validation summary."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
QUALITY_REPORT_DIR = PROJECT_ROOT / "reports" / "quality_scorecard"


def build_quality_scorecard(
    validation_summary: Mapping[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build scorecard and rule-level breakdown from one validation result.

    The returned frames preserve the metrics and labels from Khushi's report.
    No report files are read, so a caller cannot accidentally use stale data.
    """
    required = {
        "run_id", "source_count", "valid_count", "rejected_count",
        "duplicate_count", "missing_mandatory_count",
        "missing_mandatory_cells", "rule_counts",
    }
    missing = required.difference(validation_summary)
    if missing:
        raise ValueError(f"Validation summary is missing fields: {', '.join(sorted(missing))}")

    total = int(validation_summary["source_count"])
    valid = int(validation_summary["valid_count"])
    rejected = int(validation_summary["rejected_count"])
    status = "PASSED" if total == valid + rejected else "FAILED"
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
            "Count Reconciliation Status",
        ],
        "Value": [
            validation_summary["run_id"],
            total,
            valid,
            rejected,
            int(validation_summary["duplicate_count"]),
            int(validation_summary["missing_mandatory_count"]),
            int(validation_summary["missing_mandatory_cells"]),
            round(valid / total * 100, 2) if total else 0,
            round(rejected / total * 100, 2) if total else 0,
            status,
        ],
    })
    rule_counts = validation_summary["rule_counts"]
    if not isinstance(rule_counts, Mapping):
        raise ValueError("Validation summary 'rule_counts' must be a mapping")
    rule_report = pd.DataFrame(
        [(rule, int(count)) for rule, count in rule_counts.items()],
        columns=["Validation Rule", "Affected Records"],
    )
    return scorecard, rule_report


def generate_quality_reports(
    validation_summary: Mapping[str, Any],
    output_dir: str | Path = QUALITY_REPORT_DIR,
) -> dict[str, str]:
    """Write scorecard and validation-rule CSVs and return their paths."""
    scorecard, rule_report = build_quality_scorecard(validation_summary)
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    scorecard_path = directory / "quality_scorecard.csv"
    rule_path = directory / "quality_rule_breakdown.csv"
    scorecard.to_csv(scorecard_path, index=False)
    rule_report.to_csv(rule_path, index=False)
    return {"quality_scorecard": str(scorecard_path), "quality_rule_breakdown": str(rule_path)}

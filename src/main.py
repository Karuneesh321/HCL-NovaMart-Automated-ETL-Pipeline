"""Orchestrate NovaMart extraction, profiling, validation, and transformation."""

from __future__ import annotations

import json
import logging
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.extraction.extract import extract_all_sources, generate_source_profile
from src.quality.scorecard import generate_quality_reports
from src.reconciliation.validation_reconciliation import (
    reconcile_validation,
    write_reconciliation_report,
)
from src.transformation.transform import OUTPUT_PATH, transform_data
from src.validation.validate import ValidationError, validate_data


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "config.json"
EXAMPLE_CONFIG = PROJECT_ROOT / "config" / "config.example.json"
LOGGER = logging.getLogger("novamart.pipeline")
REQUIRED_SOURCE_PATHS = ("sales", "customers", "products", "stores")


class ReconciliationFailure(RuntimeError):
    """Raised when current-run validation output does not reconcile."""


class _JsonLogFormatter(logging.Formatter):
    """Format each pipeline log event as one JSON object per line."""

    EXTRA_FIELDS = ("event", "run_id", "status", "duration_seconds", "details")

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in self.EXTRA_FIELDS:
            if hasattr(record, field):
                payload[field] = getattr(record, field)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def _configure_logging() -> None:
    """Install structured console logging when the host has no handler yet."""
    root = logging.getLogger()
    root.setLevel(min(root.level or logging.WARNING, logging.INFO))
    if not root.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(_JsonLogFormatter())
        root.addHandler(handler)


def load_config(config_path: str | Path | None = None) -> dict[str, Any]:
    """Load project JSON config, preferring config.json to the example file."""
    if config_path is None:
        path = DEFAULT_CONFIG if DEFAULT_CONFIG.exists() else EXAMPLE_CONFIG
    else:
        path = Path(config_path)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
    try:
        with path.open("r", encoding="utf-8") as file:
            config = json.load(file)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Pipeline configuration not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid pipeline configuration {path}: {exc}") from exc

    paths = config.get("paths")
    if not isinstance(paths, dict):
        raise ValueError(f"Pipeline configuration must contain a 'paths' object: {path}")
    missing = [key for key in REQUIRED_SOURCE_PATHS if not paths.get(key)]
    if missing:
        raise ValueError(f"Pipeline configuration is missing paths: {', '.join(missing)}")
    return config


def _resolve_project_path(value: str | Path) -> Path:
    """Resolve configured relative paths against the repository root."""
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def main(config_path: str | Path | None = None) -> dict[str, Any]:
    """Run extraction, profiling, validation, and transformation once.

    Structural validation errors stop the run before transformation. Record
    rejects are saved under a run-specific name. The result includes validation
    counts and summary; database loading remains a pending integration.
    """
    _configure_logging()
    run_id = uuid.uuid4().hex
    started_at = datetime.now(timezone.utc)
    source_counts: dict[str, int] = {}
    source_sales_count: int | None = None
    valid_sales_count: int | None = None
    rejected_sales_count: int | None = None
    validation_summary: dict[str, Any] | None = None
    validation_status = "not_run"
    rejected_output_path: str | None = None
    quality_report_paths: dict[str, str] = {}
    reconciliation_report_path: str | None = None
    count_difference: int | None = None
    revenue_difference: float | None = None
    reconciliation_status: str | None = None
    transformed_count: int | None = None
    status = "success"
    error: str | None = None
    output_path = str(OUTPUT_PATH)

    LOGGER.info(
        "Pipeline run started",
        extra={"event": "pipeline_started", "run_id": run_id, "status": "running"},
    )
    try:
        config = load_config(config_path)
        sources = extract_all_sources(config_path)
        source_counts = {name: int(len(frame)) for name, frame in sources.items()}
        source_sales_count = int(len(sources["sales"]))
        LOGGER.info(
            "Source extraction completed",
            extra={"event": "extraction_completed", "run_id": run_id,
                   "details": source_counts},
        )

        profile = generate_source_profile(config_path, sources=sources)
        LOGGER.info(
            "Source profiling completed",
            extra={"event": "profiling_completed", "run_id": run_id,
                   "details": {"datasets": len(profile)}},
        )

        validation_status = "running"
        valid_df, rejected_df, validation_summary = validate_data(
            sources, run_id=run_id, config=config
        )
        validation_status = "completed"
        valid_sales_count = int(len(valid_df))
        rejected_sales_count = int(len(rejected_df))

        rejected_dir = _resolve_project_path(
            config["paths"].get("rejected", "data/rejected")
        )
        rejected_dir.mkdir(parents=True, exist_ok=True)
        rejected_path = rejected_dir / f"rejected_sales_{run_id}.csv"
        rejected_df.to_csv(rejected_path, index=False)
        rejected_output_path = str(rejected_path)

        count_reconciliation_passed = (
            source_sales_count == valid_sales_count + rejected_sales_count
        )
        validation_details = {
            "validation_summary": validation_summary,
            "source_count": source_sales_count,
            "valid_count": valid_sales_count,
            "rejected_count": rejected_sales_count,
            "rejected_output_path": rejected_output_path,
            "count_reconciliation_passed": count_reconciliation_passed,
        }
        LOGGER.info(
            "Validation completed",
            extra={"event": "validation_completed", "run_id": run_id,
                   "details": validation_details},
        )
        if not count_reconciliation_passed:
            raise RuntimeError(
                "Validation count reconciliation failed: "
                f"source={source_sales_count}, valid={valid_sales_count}, "
                f"rejected={rejected_sales_count}"
            )

        quality_report_paths = generate_quality_reports(validation_summary)
        reconciliation = reconcile_validation(
            sources["sales"], valid_df, rejected_df, validation_summary
        )
        count_difference = int(reconciliation["count_difference"])
        revenue_difference = reconciliation["revenue_difference"]
        reconciliation_status = str(reconciliation["reconciliation_status"])
        reconciliation_report_path = write_reconciliation_report(reconciliation)
        reconciliation_details = {
            "run_id": run_id,
            "count_difference": count_difference,
            "revenue_difference": revenue_difference,
            "reconciliation_status": reconciliation_status,
            "quality_report_paths": quality_report_paths,
            "reconciliation_report_path": reconciliation_report_path,
            "missing_orders": reconciliation["missing_orders"],
            "unexpected_orders": reconciliation["unexpected_orders"],
            "duplicate_valid_orders": reconciliation["duplicate_valid_orders"],
        }
        LOGGER.info(
            "Quality scorecard and reconciliation reports generated",
            extra={"event": "quality_reconciliation_completed", "run_id": run_id,
                   "status": reconciliation_status, "details": reconciliation_details},
        )
        if reconciliation_status != "PASSED":
            raise ReconciliationFailure(
                "Validation reconciliation did not pass: "
                f"count_difference={count_difference}, "
                f"revenue_difference={revenue_difference}, "
                f"status={reconciliation_status}"
            )

        validated_sources = {**sources, "sales": valid_df}
        transformed = transform_data(validated_sources)
        transformed_count = int(len(transformed))
        LOGGER.info(
            "Transformation completed",
            extra={"event": "transformation_completed", "run_id": run_id,
                   "details": {"records": transformed_count,
                               "output_path": output_path}},
        )
    except ValidationError as exc:
        status = "failed"
        validation_status = "failed"
        error = f"ValidationError: {exc}"
        LOGGER.error(
            "Pipeline stopped by structural validation failure",
            extra={"event": "validation_failed", "run_id": run_id,
                   "status": status, "details": {"error": error}},
        )
    except ReconciliationFailure as exc:
        status = "failed"
        error = f"ReconciliationFailure: {exc}"
        LOGGER.error(
            "Pipeline stopped because validation reconciliation failed",
            extra={"event": "reconciliation_failed", "run_id": run_id,
                   "status": "REVIEW REQUIRED",
                   "details": {"error": error,
                               "count_difference": count_difference,
                               "revenue_difference": revenue_difference,
                               "reconciliation_report_path": reconciliation_report_path}},
        )
    except Exception as exc:  # orchestration boundary: return inspectable failure state
        status = "failed"
        if validation_status == "running":
            validation_status = "failed"
        error = f"{type(exc).__name__}: {exc}"
        LOGGER.exception(
            "Pipeline run failed",
            extra={"event": "pipeline_failed", "run_id": run_id, "status": status},
        )

    ended_at = datetime.now(timezone.utc)
    duration_seconds = round((ended_at - started_at).total_seconds(), 3)
    result: dict[str, Any] = {
        "run_id": run_id,
        "status": status,
        "started_at": started_at.isoformat(),
        "ended_at": ended_at.isoformat(),
        "duration_seconds": duration_seconds,
        "source_record_counts": source_counts,
        "source_count": source_sales_count,
        "valid_count": valid_sales_count,
        "rejected_count": rejected_sales_count,
        "validation_summary": validation_summary,
        "rejected_output_path": rejected_output_path,
        "count_difference": count_difference,
        "revenue_difference": revenue_difference,
        "reconciliation_status": reconciliation_status,
        "quality_report_paths": quality_report_paths,
        "reconciliation_report_path": reconciliation_report_path,
        "transformed_record_count": transformed_count,
        "output_path": output_path if transformed_count is not None else None,
        "integrations": {
            "validation": validation_status,
            "database_loading": "pending_interface",
        },
        "error": error,
    }
    LOGGER.info(
        "Pipeline run finished",
        extra={"event": "pipeline_finished", "run_id": run_id, "status": status,
               "duration_seconds": duration_seconds,
               "details": {
                   "source_record_counts": source_counts,
                   "source_count": source_sales_count,
                   "valid_count": valid_sales_count,
                   "rejected_count": rejected_sales_count,
                   "validation_summary": validation_summary,
                   "rejected_output_path": rejected_output_path,
                   "count_difference": count_difference,
                   "revenue_difference": revenue_difference,
                   "reconciliation_status": reconciliation_status,
                   "quality_report_paths": quality_report_paths,
                   "reconciliation_report_path": reconciliation_report_path,
                   "transformed_record_count": transformed_count,
               }},
    )
    print(
        f"Pipeline {status}: run_id={run_id}, duration={duration_seconds:.3f}s, "
        f"sources={source_counts}, source_sales={source_sales_count}, "
        f"valid={valid_sales_count}, rejected={rejected_sales_count}, "
        f"reconciliation={reconciliation_status}, transformed={transformed_count}"
    )
    return result


if __name__ == "__main__":
    result = main()
    raise SystemExit(0 if result["status"] == "success" else 1)

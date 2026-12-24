"""Orchestrate NovaMart extraction, profiling, validation, quality and transform."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.database.connection import get_db_connection
from src.extraction.extract import extract_all_sources, generate_source_profile
from src.monitoring.logger import (
    RunLogSession,
    configure_run_logging,
    log_stage,
    safe_exception_fields,
)
from src.loading.load import load_sales_data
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
DEFAULT_RUN_LOG_DIR = PROJECT_ROOT / "reports" / "run_logs"
LOGGER = logging.getLogger("novamart.pipeline")
REQUIRED_SOURCE_PATHS = ("sales", "customers", "products", "stores")


class ReconciliationFailure(RuntimeError):
    """Raised when current-run validation output does not reconcile."""


class DatabaseLoadingFailure(RuntimeError):
    """Raised when database loading or engine cleanup fails."""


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


def _configured_run_log_dir(config_path: str | Path | None) -> Path:
    """Read only the optional log path, falling back if config cannot be read.

    This small preflight allows configuration-load failures themselves to be
    audited. The complete config is still loaded and validated in the normal
    configuration stage; no config values are written to logs.
    """
    candidate = DEFAULT_CONFIG if config_path is None and DEFAULT_CONFIG.exists() else EXAMPLE_CONFIG
    if config_path is not None:
        candidate = Path(config_path)
        if not candidate.is_absolute():
            candidate = PROJECT_ROOT / candidate
    try:
        with candidate.open("r", encoding="utf-8") as file:
            raw_config = json.load(file)
        configured = raw_config.get("paths", {}).get("run_logs")
        if configured is None:
            return DEFAULT_RUN_LOG_DIR
        if not isinstance(configured, str) or not configured.strip():
            return DEFAULT_RUN_LOG_DIR
        return _resolve_project_path(configured)
    except (OSError, ValueError, AttributeError, TypeError):
        return DEFAULT_RUN_LOG_DIR


def _new_run_logging(run_id: str, log_dir: Path) -> RunLogSession:
    """Return a logging session; keep a final guard around monitoring setup."""
    try:
        return configure_run_logging(run_id, log_dir)
    except Exception as exc:
        # The monitoring API is best-effort by contract. This guard keeps the
        # ETL callable even if a host-level logging object itself malfunctions.
        session = RunLogSession(run_id, None)
        session.audit_log_status = "degraded"
        session.audit_log_path = None
        session.audit_log_error = f"Run logger setup failed ({type(exc).__name__})."
        return session


def main(config_path: str | Path | None = None) -> dict[str, Any]:
    """Run one ETL batch and return pipeline plus audit logging outcomes."""
    run_id = uuid.uuid4().hex
    started_at = datetime.now(timezone.utc)
    audit = _new_run_logging(run_id, _configured_run_log_dir(config_path))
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
    database_loading_status = "not_run"
    database_loaded_count: int | None = None
    database_loading_error: str | None = None
    status = "success"
    error: str | None = None
    failure: BaseException | None = None
    output_path = str(OUTPUT_PATH)

    LOGGER.info(
        "Pipeline run started",
        extra={"event": "pipeline_started", "run_id": run_id,
               "status": "running", "started_at": started_at.isoformat()},
    )
    try:
        with log_stage(LOGGER, run_id, "configuration"):
            config = load_config(config_path)

        with log_stage(LOGGER, run_id, "extraction"):
            sources = extract_all_sources(config_path)
            source_counts = {name: int(len(frame)) for name, frame in sources.items()}
            source_sales_count = int(len(sources["sales"]))
        LOGGER.info(
            "Source extraction counts recorded",
            extra={"event": "source_counts", "run_id": run_id,
                   "details": source_counts},
        )

        with log_stage(LOGGER, run_id, "profiling"):
            profile = generate_source_profile(config_path, sources=sources)
        LOGGER.info(
            "Source profile generated",
            extra={"event": "profile_summary", "run_id": run_id,
                   "details": {"datasets": len(profile)}},
        )

        validation_status = "running"
        with log_stage(LOGGER, run_id, "validation"):
            valid_df, rejected_df, validation_summary = validate_data(
                sources, run_id=run_id, config=config
            )
            valid_sales_count = int(len(valid_df))
            rejected_sales_count = int(len(rejected_df))
        validation_status = "completed"
        with log_stage(LOGGER, run_id, "rejection_persistence"):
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
        LOGGER.info(
            "Validation counts recorded",
            extra={"event": "validation_summary", "run_id": run_id,
                   "details": {
                       "source_count": source_sales_count,
                       "valid_count": valid_sales_count,
                       "rejected_count": rejected_sales_count,
                       "count_reconciliation_passed": count_reconciliation_passed,
                       "rejected_output_path": rejected_output_path,
                       "validation_summary": validation_summary,
                   }},
        )
        if not count_reconciliation_passed:
            raise RuntimeError(
                "Validation count reconciliation failed: "
                f"source={source_sales_count}, valid={valid_sales_count}, "
                f"rejected={rejected_sales_count}"
            )

        with log_stage(LOGGER, run_id, "quality_scorecard"):
            quality_report_paths = generate_quality_reports(validation_summary)

        with log_stage(LOGGER, run_id, "reconciliation"):
            reconciliation = reconcile_validation(
                sources["sales"], valid_df, rejected_df, validation_summary
            )
            count_difference = int(reconciliation["count_difference"])
            revenue_difference = reconciliation["revenue_difference"]
            reconciliation_status = str(reconciliation["reconciliation_status"])
            reconciliation_report_path = write_reconciliation_report(reconciliation)
            if reconciliation_status != "PASSED":
                raise ReconciliationFailure(
                    "Validation reconciliation did not pass: "
                    f"count_difference={count_difference}, "
                    f"revenue_difference={revenue_difference}, "
                    f"status={reconciliation_status}"
                )
        LOGGER.info(
            "Quality and reconciliation reports generated",
            extra={"event": "quality_reconciliation_summary", "run_id": run_id,
                   "status": reconciliation_status,
                   "details": {
                       "count_difference": count_difference,
                       "revenue_difference": revenue_difference,
                       "reconciliation_status": reconciliation_status,
                       "quality_report_paths": quality_report_paths,
                       "reconciliation_report_path": reconciliation_report_path,
                   }},
        )

        validated_sources = {**sources, "sales": valid_df}
        with log_stage(LOGGER, run_id, "transformation"):
            transformed = transform_data(validated_sources)
            transformed_count = int(len(transformed))

        database_loading_status = "running"
        engine = None
        try:
            with log_stage(LOGGER, run_id, "database_loading"):
                engine = get_db_connection()
                try:
                    database_loaded_count = load_sales_data(transformed, engine)
                finally:
                    if engine is not None:
                        engine.dispose()
            database_loading_status = "completed"
            LOGGER.info(
                "Database loading completed",
                extra={
                    "event": "database_loading_summary",
                    "run_id": run_id,
                    "status": "success",
                    "database_loading_status": database_loading_status,
                    "loaded_row_count": database_loaded_count,
                },
            )
        except Exception as exc:
            database_loading_status = "failed"
            database_loading_error = type(exc).__name__
            LOGGER.error(
                "Database loading failed",
                extra={
                    "event": "database_loading_summary",
                    "run_id": run_id,
                    "status": "failed",
                    "database_loading_status": database_loading_status,
                    "loaded_row_count": database_loaded_count,
                    **safe_exception_fields(exc),
                },
            )
            raise DatabaseLoadingFailure(
                f"Database loading failed ({database_loading_error})."
            ) from exc
    except Exception as exc:
        status = "failed"
        failure = exc
        error = f"{type(exc).__name__}: {exc}"
        if validation_status == "running":
            validation_status = "failed"
        LOGGER.error(
            "Pipeline run failed",
            extra={"event": "pipeline_failed", "run_id": run_id,
                   "status": status, **safe_exception_fields(exc)},
        )

    ended_at = datetime.now(timezone.utc)
    duration_seconds = round((ended_at - started_at).total_seconds(), 3)
    audit_details = safe_exception_fields(failure) if failure is not None else {}
    LOGGER.info(
        "Pipeline run finished",
        extra={"event": "pipeline_finished", "run_id": run_id,
               "status": status,
               "started_at": started_at.isoformat(),
               "ended_at": ended_at.isoformat(),
               "duration_seconds": duration_seconds,
               "audit_log_status": audit.audit_log_status,
               "audit_log_path": str(audit.log_path) if audit.log_path else None,
               "database_loading_status": database_loading_status,
               "loaded_row_count": database_loaded_count,
               "details": {
                   "source_record_counts": source_counts,
                   "source_count": source_sales_count,
                   "valid_count": valid_sales_count,
                   "rejected_count": rejected_sales_count,
                   "transformed_record_count": transformed_count,
                   "reconciliation_status": reconciliation_status,
                   "reconciliation_report_path": reconciliation_report_path,
                   **audit_details,
               }},
    )
    audit.close()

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
        "database_loading_status": database_loading_status,
        "database_loaded_count": database_loaded_count,
        "database_loading_error": database_loading_error,
        "output_path": output_path if transformed_count is not None else None,
        "integrations": {
            "validation": validation_status,
            "database_loading": database_loading_status,
        },
        "audit_log_status": audit.audit_log_status,
        "audit_log_path": str(audit.log_path) if audit.log_path else None,
        "audit_log_error": audit.audit_log_error,
        "error": error,
    }
    print(
        f"Pipeline {status}: run_id={run_id}, duration={duration_seconds:.3f}s, "
        f"sources={source_counts}, source_sales={source_sales_count}, "
        f"valid={valid_sales_count}, rejected={rejected_sales_count}, "
        f"reconciliation={reconciliation_status}, transformed={transformed_count}, "
        f"database_loading={database_loading_status}, loaded={database_loaded_count}, "
        f"audit_log={audit.audit_log_status}"
    )
    return result


if __name__ == "__main__":
    result = main()
    raise SystemExit(0 if result["status"] == "success" else 1)

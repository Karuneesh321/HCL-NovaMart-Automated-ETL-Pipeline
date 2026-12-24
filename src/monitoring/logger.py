"""Run-scoped structured logging and best-effort JSONL audit persistence.

Author: Karunesh Pandey
Role: Python ETL Developer and Integration Lead
Created: 2026-12-24
Last updated: 2026-12-24

Description: Attach one isolated JSONL audit sink to the active ETL run while
preserving normal Python logging and safe console fallback behavior.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from contextlib import contextmanager
from contextvars import ContextVar, Token
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


_ACTIVE_RUN_ID: ContextVar[str | None] = ContextVar("novamart_active_run_id", default=None)
_SAFE_LOG_MESSAGE = (
    "Exception message suppressed to keep credentials and source record values out of audit logs."
)


class JsonEventFormatter(logging.Formatter):
    """Format records as JSON objects with an ISO-8601 UTC event timestamp."""

    FIELDS = (
        "run_id", "event", "stage", "status", "started_at", "ended_at",
        "duration_seconds", "error_type", "error_message", "details",
        "audit_log_status", "audit_log_path",
    )

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in self.FIELDS:
            if hasattr(record, field):
                payload[field] = getattr(record, field)
        if record.exc_info:
            payload["exception_type"] = record.exc_info[0].__name__
            # Do not serialize traceback text: exception messages can include
            # source values, configuration values, or credentials.
        return json.dumps(payload, ensure_ascii=False, default=str)


class SafeAuditJsonFormatter(logging.Formatter):
    """Serialize only bounded, allowlisted fields to persistent audit logs."""

    EVENTS = {
        "pipeline_started", "pipeline_failed", "pipeline_finished",
        "stage_started", "stage_completed", "stage_failed",
        "source_counts", "profile_summary", "validation_summary",
        "quality_reconciliation_summary", "database_loading_summary",
        "component_log",
    }
    STAGES = {
        "configuration", "extraction", "profiling", "validation",
        "rejection_persistence", "quality_scorecard", "reconciliation",
        "transformation", "database_loading",
    }
    STATUSES = {"running", "success", "failed", "PASSED", "REVIEW REQUIRED"}

    def format(self, record: logging.LogRecord) -> str:
        event = getattr(record, "event", "component_log")
        if not isinstance(event, str) or event not in self.EVENTS:
            event = "component_log"
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "event": event,
        }
        run_id = getattr(record, "run_id", None)
        if isinstance(run_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", run_id):
            payload["run_id"] = run_id
        stage = getattr(record, "stage", None)
        if isinstance(stage, str) and stage in self.STAGES:
            payload["stage"] = stage
        status = getattr(record, "status", None)
        if isinstance(status, str) and status in self.STATUSES:
            payload["status"] = status
        audit_status = getattr(record, "audit_log_status", None)
        if audit_status in {"available", "degraded"}:
            payload["audit_log_status"] = audit_status
        database_status = getattr(record, "database_loading_status", None)
        if isinstance(database_status, str) and database_status in {
            "not_run", "running", "completed", "failed"
        }:
            payload["database_loading_status"] = database_status
        loaded_count = getattr(record, "loaded_row_count", None)
        if isinstance(loaded_count, int) and not isinstance(loaded_count, bool) and loaded_count >= 0:
            payload["loaded_row_count"] = loaded_count
        for field in ("started_at", "ended_at"):
            value = getattr(record, field, None)
            if isinstance(value, str):
                try:
                    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                except ValueError:
                    continue
                payload[field] = parsed.isoformat()
        duration = getattr(record, "duration_seconds", None)
        if isinstance(duration, (int, float)) and not isinstance(duration, bool):
            payload["duration_seconds"] = duration
        error_type = getattr(record, "error_type", None)
        if isinstance(error_type, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]{0,127}", error_type):
            payload["error_type"] = error_type
        return json.dumps(payload, ensure_ascii=True, allow_nan=False)


class _RunContextFilter(logging.Filter):
    """Attach the active run ID to component log records and isolate runs."""

    def __init__(self, run_id: str) -> None:
        super().__init__()
        self.run_id = run_id

    def filter(self, record: logging.LogRecord) -> bool:
        if _ACTIVE_RUN_ID.get() != self.run_id:
            return False
        record_run_id = getattr(record, "run_id", None)
        if record_run_id is not None and record_run_id != self.run_id:
            return False
        record.run_id = self.run_id
        return True


class _RunJsonFileHandler(logging.FileHandler):
    """JSONL file handler that records write failures without raising to ETL."""

    def __init__(self, path: Path, session: RunLogSession) -> None:
        super().__init__(path, mode="x", encoding="utf-8", delay=False)
        self._session = session
        self._failed = False
        self.setFormatter(SafeAuditJsonFormatter())
        self.addFilter(_RunContextFilter(session.run_id))

    def emit(self, record: logging.LogRecord) -> None:
        if self._failed:
            return
        try:
            message = self.format(record)
            if self.stream is None:
                self.stream = self._open()
            self.stream.write(message + self.terminator)
            self.flush()
        except Exception as exc:  # audit I/O must not interrupt the ETL run
            self._failed = True
            self._session._mark_degraded(type(exc).__name__)
            try:
                if self.stream is not None:
                    self.stream.close()
            except Exception:
                pass
            self.stream = None


class RunLogSession:
    """Own one run's JSONL handler and context; close it at run completion."""

    def __init__(self, run_id: str, log_path: Path | None) -> None:
        self.run_id = run_id
        self.log_path = log_path
        self.audit_log_status = "available" if log_path is not None else "degraded"
        self.audit_log_error: str | None = None
        self._handler: _RunJsonFileHandler | None = None
        self._root = logging.getLogger()
        self._context_token: Token[str | None] = _ACTIVE_RUN_ID.set(run_id)
        self._closed = False

    def _mark_degraded(self, error_type: str) -> None:
        if self.audit_log_error is not None:
            return
        self.audit_log_status = "degraded"
        self.audit_log_error = f"Persistent audit logging failed ({error_type})."
        try:
            sys.stderr.write(
                f"NovaMart audit logging degraded for run {self.run_id}: "
                f"{self.audit_log_error}\n"
            )
            sys.stderr.flush()
        except Exception:
            pass

    def close(self) -> None:
        """Detach and close the file handler without propagating I/O failures."""
        if self._closed:
            return
        self._closed = True
        if self._handler is not None:
            try:
                self._root.removeHandler(self._handler)
            except Exception as exc:
                self._record_close_error(type(exc).__name__)
            try:
                self._handler.close()
            except Exception as exc:
                self._record_close_error(type(exc).__name__)
        try:
            _ACTIVE_RUN_ID.reset(self._context_token)
        except (RuntimeError, ValueError):
            # Context may already have been reset by a host wrapper.
            pass

    def _record_close_error(self, error_type: str) -> None:
        """Expose cleanup errors without contradicting already flushed records."""
        if self.audit_log_error is None:
            self.audit_log_error = f"Audit log cleanup failed ({error_type})."

    def __enter__(self) -> RunLogSession:
        return self

    def __exit__(self, exc_type: Any, exc_value: Any, traceback: Any) -> None:
        self.close()


def _ensure_console_handler(root: logging.Logger) -> None:
    """Retain the existing JSON console behavior if no host handler exists."""
    root.setLevel(min(root.level or logging.WARNING, logging.INFO))
    if root.handlers:
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonEventFormatter())
    root.addHandler(handler)


def configure_run_logging(run_id: str, log_dir: str | Path) -> RunLogSession:
    """Create a run-specific JSONL sink, falling back safely on setup failure.

    Args:
        run_id: Unique ID created by the orchestrator.
        log_dir: Directory for ``etl_<run_id>.jsonl``.

    Returns:
        A session whose ``audit_log_status``, ``audit_log_error`` and
        ``log_path`` fields describe persistent audit availability.
    """
    safe_run_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(run_id))
    if not safe_run_id:
        safe_run_id = "unknown"
    root = logging.getLogger()
    try:
        _ensure_console_handler(root)
    except Exception:
        # Continue to attempt the file sink; logging must not become a new ETL
        # failure merely because stdout handler configuration is unavailable.
        pass

    try:
        directory = Path(log_dir)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"etl_{safe_run_id}.jsonl"
        session = RunLogSession(safe_run_id, path)
        try:
            handler = _RunJsonFileHandler(path, session)
            session._handler = handler
            root.addHandler(handler)
            return session
        except Exception as exc:
            session._mark_degraded(type(exc).__name__)
            session.log_path = None
            session.close()
            # Return a fresh context for console events after closing the failed
            # initialization session. The returned session is intentionally
            # degraded and never owns a file handler.
            fallback = RunLogSession(safe_run_id, None)
            fallback._mark_degraded(type(exc).__name__)
            return fallback
    except Exception as exc:
        fallback = RunLogSession(safe_run_id, None)
        fallback._mark_degraded(type(exc).__name__)
        return fallback


def safe_exception_fields(exc: BaseException) -> dict[str, str]:
    """Return audit-safe error metadata without exception text or traceback."""
    return {"error_type": type(exc).__name__, "error_message": _SAFE_LOG_MESSAGE}


@contextmanager
def log_stage(logger: logging.Logger, run_id: str, stage: str) -> Iterator[None]:
    """Emit consistent run-correlated stage start, success, or failure events."""
    logger.info(
        "Pipeline stage started",
        extra={"event": "stage_started", "run_id": run_id,
               "stage": stage, "status": "running"},
    )
    try:
        yield
    except Exception as exc:
        logger.error(
            "Pipeline stage failed",
            extra={"event": "stage_failed", "run_id": run_id,
                   "stage": stage, "status": "failed",
                   **safe_exception_fields(exc)},
        )
        raise
    else:
        logger.info(
            "Pipeline stage completed",
            extra={"event": "stage_completed", "run_id": run_id,
                   "stage": stage, "status": "success"},
        )

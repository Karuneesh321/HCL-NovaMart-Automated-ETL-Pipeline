"""Unit tests for run-scoped JSONL audit logging."""

import json
import logging

import pytest

from src.monitoring import logger as monitoring_logger


def test_run_log_captures_component_and_stage_events_with_run_id(tmp_path):
    run_id = "run_001"
    session = monitoring_logger.configure_run_logging(run_id, tmp_path)
    pipeline_logger = logging.getLogger("novamart.pipeline")
    component_logger = logging.getLogger("src.extraction.extract")

    with monitoring_logger.log_stage(pipeline_logger, run_id, "extraction"):
        component_logger.info(
            "Extracted source=%s for customer=%s token=%s",
            r"C:\private\sales.csv", "Asha Example", "secret-value",
        )
    session.close()

    records = [json.loads(line) for line in session.log_path.read_text(encoding="utf-8").splitlines()]
    assert session.audit_log_status == "available"
    assert [record["event"] for record in records if record.get("stage")] == [
        "stage_started", "stage_completed"
    ]
    assert all(record["run_id"] == run_id for record in records)
    component = next(record for record in records if record["event"] == "component_log")
    assert component["run_id"] == run_id
    assert "message" not in component
    raw_log = session.log_path.read_text(encoding="utf-8")
    for sensitive in ("private", "Asha Example", "secret-value"):
        assert sensitive not in raw_log


def test_run_ids_create_distinct_non_overwriting_jsonl_paths(tmp_path):
    paths = []
    for run_id in ("run_a", "run_b"):
        session = monitoring_logger.configure_run_logging(run_id, tmp_path)
        logging.getLogger("novamart.pipeline").info(
            "Run marker", extra={"event": "marker", "run_id": run_id}
        )
        session.close()
        paths.append(session.log_path)

    assert paths[0] != paths[1]
    assert all(path.exists() for path in paths)
    assert all(path.suffix == ".jsonl" for path in paths)


def test_stage_failure_is_logged_without_exception_message_or_sensitive_values(tmp_path):
    run_id = "safe_error_run"
    session = monitoring_logger.configure_run_logging(run_id, tmp_path)
    pipeline_logger = logging.getLogger("novamart.pipeline")

    with pytest.raises(ValueError):
        with monitoring_logger.log_stage(pipeline_logger, run_id, "transformation"):
            raise ValueError("password=supersecret customer=Example Person")
    session.close()

    records = [json.loads(line) for line in session.log_path.read_text(encoding="utf-8").splitlines()]
    failure = next(record for record in records if record.get("event") == "stage_failed")
    raw_log = session.log_path.read_text(encoding="utf-8")
    assert failure["run_id"] == run_id
    assert failure["stage"] == "transformation"
    assert failure["error_type"] == "ValueError"
    assert "supersecret" not in raw_log
    assert "Example Person" not in raw_log
    assert "password" not in raw_log


def test_file_handler_setup_failure_falls_back_without_raising(monkeypatch, tmp_path, capsys):
    def fail_file_handler(*args, **kwargs):
        raise PermissionError("permission denied")

    monkeypatch.setattr(monitoring_logger, "_RunJsonFileHandler", fail_file_handler)
    session = monitoring_logger.configure_run_logging("fallback_run", tmp_path)
    logging.getLogger("novamart.pipeline").info(
        "Still running", extra={"event": "fallback_test", "run_id": "fallback_run"}
    )
    session.close()

    assert session.audit_log_status == "degraded"
    assert session.log_path is None
    assert "PermissionError" in session.audit_log_error
    assert "fallback_run" in capsys.readouterr().err


def test_close_failure_keeps_returned_audit_status_consistent(tmp_path, monkeypatch):
    session = monitoring_logger.configure_run_logging("close_failure_run", tmp_path)
    pipeline_logger = logging.getLogger("novamart.pipeline")
    pipeline_logger.info(
        "Pipeline finished",
        extra={
            "event": "pipeline_finished",
            "run_id": "close_failure_run",
            "status": "success",
            "audit_log_status": session.audit_log_status,
        },
    )

    original_close = monitoring_logger._RunJsonFileHandler.close

    def close_then_report_error(handler):
        original_close(handler)
        raise OSError("synthetic close warning")

    monkeypatch.setattr(
        monitoring_logger._RunJsonFileHandler, "close", close_then_report_error
    )
    session.close()

    records = [
        json.loads(line)
        for line in session.log_path.read_text(encoding="utf-8").splitlines()
    ]
    final_event = records[-1]
    assert session.audit_log_status == "available"
    assert "OSError" in session.audit_log_error
    assert final_event["status"] == "success"
    assert final_event["audit_log_status"] == session.audit_log_status

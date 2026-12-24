"""Tests for NovaMart pipeline orchestration and run reporting."""

import json
from pathlib import Path

import pandas as pd
import pytest

from src import main as pipeline
from src.monitoring import logger as monitoring_logger
from src.transformation import transform as transform_module
from src.validation.validate import ValidationError


class _FakeDatabaseEngine:
    def __init__(self):
        self.disposed = False

    def dispose(self):
        self.disposed = True


@pytest.fixture(autouse=True)
def mocked_database(monkeypatch):
    """Ensure orchestration tests never construct or contact a real database."""
    engine = _FakeDatabaseEngine()
    calls = []

    def fake_load(dataframe, received_engine, table_name="sales"):
        calls.append((dataframe, received_engine, table_name))
        return len(dataframe)

    monkeypatch.setattr(pipeline, "get_db_connection", lambda: engine)
    monkeypatch.setattr(pipeline, "load_sales_data", fake_load)
    return {"engine": engine, "calls": calls}


def _valid_config(tmp_path):
    data_path = tmp_path / "data"
    data_path.mkdir()
    paths = {}
    for name in ("sales", "customers", "products", "stores"):
        path = data_path / f"{name}.csv"
        path.write_text("id,value\n1,ok\n", encoding="utf-8")
        paths[name] = str(path)
    paths["rejected"] = str(tmp_path / "rejected")
    paths["run_logs"] = str(tmp_path / "run_logs")
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"paths": paths}), encoding="utf-8")
    return config_path, paths


def _mock_quality_stages(monkeypatch, tmp_path):
    monkeypatch.setattr(
        pipeline,
        "generate_quality_reports",
        lambda summary: {
            "quality_scorecard": str(tmp_path / "quality_scorecard.csv"),
            "quality_rule_breakdown": str(tmp_path / "quality_rule_breakdown.csv"),
        },
    )
    monkeypatch.setattr(
        pipeline,
        "reconcile_validation",
        lambda source, valid, rejected, summary: {
            "count_difference": len(source) - len(valid) - len(rejected),
            "revenue_difference": 0.0,
            "reconciliation_status": "PASSED",
            "missing_orders": 0,
            "unexpected_orders": 0,
            "duplicate_valid_orders": 0,
        },
    )
    monkeypatch.setattr(
        pipeline,
        "write_reconciliation_report",
        lambda reconciliation: str(tmp_path / "validation_reconciliation.csv"),
    )


def test_main_success_calls_existing_stages_and_returns_counts(
    monkeypatch, tmp_path, mocked_database
):
    config_path, _ = _valid_config(tmp_path)
    _mock_quality_stages(monkeypatch, tmp_path)
    sources = {name: pd.DataFrame({"value": [1, 2]}) for name in ("sales", "customers", "products", "stores")}
    calls = []
    monkeypatch.setattr(pipeline, "extract_all_sources", lambda path: sources)
    monkeypatch.setattr(pipeline, "generate_source_profile", lambda path, sources: calls.append("profile") or pd.DataFrame())
    monkeypatch.setattr(
        pipeline,
        "validate_data",
        lambda source, run_id, config: (source["sales"].copy(), pd.DataFrame(columns=["rejection_reason", "run_id"]),
                                        {"source_count": 2, "valid_count": 2, "rejected_count": 0,
                                         "count_reconciliation_passed": True}),
    )
    transformed_output = pd.DataFrame({"id": [1, 2, 3]})
    monkeypatch.setattr(
        pipeline,
        "transform_data",
        lambda frames: calls.append("transform") or transformed_output,
    )

    result = pipeline.main(config_path)

    assert result["status"] == "success"
    assert len(result["run_id"]) == 32
    assert result["ended_at"] >= result["started_at"]
    assert result["duration_seconds"] >= 0
    assert result["source_record_counts"] == {name: 2 for name in sources}
    assert result["source_count"] == 2
    assert result["valid_count"] == 2
    assert result["rejected_count"] == 0
    assert result["validation_summary"]["count_reconciliation_passed"]
    assert result["reconciliation_status"] == "PASSED"
    assert result["count_difference"] == 0
    assert result["revenue_difference"] == 0
    assert result["quality_report_paths"]["quality_scorecard"].endswith("quality_scorecard.csv")
    assert result["reconciliation_report_path"].endswith("validation_reconciliation.csv")
    assert result["rejected_output_path"].endswith(f"rejected_sales_{result['run_id']}.csv")
    assert result["transformed_record_count"] == 3
    assert result["error"] is None
    assert result["integrations"] == {"validation": "completed", "database_loading": "completed"}
    assert calls == ["profile", "transform"]
    assert result["audit_log_status"] == "available"
    assert result["database_loading_status"] == "completed"
    assert result["integrations"]["database_loading"] == "completed"
    assert result["database_loaded_count"] == 3
    assert mocked_database["calls"][0][0] is transformed_output
    assert mocked_database["calls"][0][1] is mocked_database["engine"]
    assert mocked_database["calls"][0][2] == "sales"
    assert mocked_database["engine"].disposed is True
    assert Path(result["audit_log_path"]).exists()
    events = [
        json.loads(line)
        for line in Path(result["audit_log_path"]).read_text(encoding="utf-8").splitlines()
    ]
    assert events[0]["event"] == "pipeline_started"
    assert all(event["run_id"] == result["run_id"] for event in events)
    assert {event.get("stage") for event in events if event["event"] == "stage_started"} >= {
        "configuration", "extraction", "profiling", "validation", "transformation"
    }
    assert events[-1]["event"] == "pipeline_finished"
    assert events[-1]["started_at"] == result["started_at"]
    assert events[-1]["ended_at"] == result["ended_at"]
    assert events[-1]["status"] == "success"
    assert any(
        event.get("stage") == "database_loading" and event["event"] == "stage_started"
        for event in events
    )
    database_summary = next(
        event for event in events if event.get("event") == "database_loading_summary"
    )
    assert database_summary["run_id"] == result["run_id"]
    assert database_summary["status"] == "success"
    assert database_summary["database_loading_status"] == "completed"
    assert database_summary["loaded_row_count"] == 3
    assert events[-1]["loaded_row_count"] == 3


def test_main_missing_source_returns_failed_status(tmp_path):
    config_path, paths = _valid_config(tmp_path)
    missing_path = tmp_path / "data" / "stores.csv"
    missing_path.unlink()
    paths["stores"] = str(missing_path)
    config_path.write_text(json.dumps({"paths": paths}), encoding="utf-8")

    result = pipeline.main(config_path)

    assert result["status"] == "failed"
    assert "stores" in result["error"]
    assert result["ended_at"] >= result["started_at"]
    assert result["transformed_record_count"] is None
    events = [
        json.loads(line)
        for line in Path(result["audit_log_path"]).read_text(encoding="utf-8").splitlines()
    ]
    assert any(
        event.get("stage") == "extraction" and event.get("event") == "stage_failed"
        for event in events
    )
    assert events[-1]["status"] == "failed"


def test_main_transformation_failure_is_reported(monkeypatch, tmp_path):
    config_path, _ = _valid_config(tmp_path)
    _mock_quality_stages(monkeypatch, tmp_path)
    sources = {name: pd.DataFrame({"value": [1]}) for name in ("sales", "customers", "products", "stores")}
    monkeypatch.setattr(pipeline, "extract_all_sources", lambda path: sources)
    monkeypatch.setattr(pipeline, "generate_source_profile", lambda path, sources: pd.DataFrame())
    monkeypatch.setattr(
        pipeline,
        "validate_data",
        lambda source, run_id, config: (source["sales"].copy(), pd.DataFrame(columns=["rejection_reason", "run_id"]),
                                        {"source_count": 1, "valid_count": 1, "rejected_count": 0,
                                         "count_reconciliation_passed": True}),
    )

    def fail_transform(_sources):
        raise ValueError("transform failure for test")

    monkeypatch.setattr(pipeline, "transform_data", fail_transform)

    result = pipeline.main(config_path)

    assert result["status"] == "failed"
    assert result["source_record_counts"]["sales"] == 1
    assert result["transformed_record_count"] is None
    assert "ValueError: transform failure for test" == result["error"]
    events = [
        json.loads(line)
        for line in Path(result["audit_log_path"]).read_text(encoding="utf-8").splitlines()
    ]
    assert any(
        event.get("stage") == "transformation" and event.get("event") == "stage_failed"
        for event in events
    )
    assert any(
        event.get("event") == "pipeline_finished" and event.get("status") == "failed"
        for event in events
    )


def test_main_missing_config_returns_failed_status(monkeypatch, tmp_path):
    monkeypatch.setattr(pipeline, "DEFAULT_RUN_LOG_DIR", tmp_path / "default_logs")
    result = pipeline.main(tmp_path / "missing.json")

    assert result["status"] == "failed"
    assert "configuration not found" in result["error"].lower()
    assert result["audit_log_status"] == "available"


def test_run_log_path_defaults_when_config_omits_optional_path(monkeypatch, tmp_path):
    config_path, paths = _valid_config(tmp_path)
    paths.pop("run_logs")
    config_path.write_text(json.dumps({"paths": paths}), encoding="utf-8")
    default_dir = tmp_path / "default_run_logs"
    monkeypatch.setattr(pipeline, "DEFAULT_RUN_LOG_DIR", default_dir)

    assert pipeline._configured_run_log_dir(config_path) == default_dir


def test_validation_rejections_are_saved_and_only_valid_sales_are_transformed(
    monkeypatch, tmp_path, mocked_database
):
    config_path, _ = _valid_config(tmp_path)
    _mock_quality_stages(monkeypatch, tmp_path)
    sales = pd.DataFrame({"order_id": ["O1", "O2", "O3"]})
    sources = {
        "sales": sales,
        "customers": pd.DataFrame({"customer_id": ["C1"]}),
        "products": pd.DataFrame({"product_id": ["P1"]}),
        "stores": pd.DataFrame({"store_id": ["S1"]}),
    }
    valid = sales.iloc[[0, 2]].copy()
    rejected = sales.iloc[[1]].copy()
    rejected["rejection_reason"] = "UNKNOWN_PRODUCT"
    captured = {}

    def fake_validate(received_sources, run_id, config):
        captured["sources"] = received_sources
        captured["run_id"] = run_id
        captured["config"] = config
        rejected_frame = rejected.copy()
        rejected_frame["run_id"] = run_id
        return valid.copy(), rejected_frame, {
            "run_id": run_id,
            "source_count": 3,
            "valid_count": 2,
            "rejected_count": 1,
            "count_reconciliation_passed": True,
        }

    transformed_sales = []

    def fake_transform(validated_sources):
        transformed_sales.append(validated_sources["sales"].copy())
        assert validated_sources["customers"] is sources["customers"]
        assert validated_sources["products"] is sources["products"]
        assert validated_sources["stores"] is sources["stores"]
        return validated_sources["sales"].copy()

    monkeypatch.setattr(pipeline, "extract_all_sources", lambda path: sources)
    monkeypatch.setattr(pipeline, "generate_source_profile", lambda path, sources: pd.DataFrame())
    monkeypatch.setattr(pipeline, "validate_data", fake_validate)
    monkeypatch.setattr(pipeline, "transform_data", fake_transform)

    result = pipeline.main(config_path)

    assert result["status"] == "success"
    assert result["source_count"] == 3
    assert result["valid_count"] == 2
    assert result["rejected_count"] == 1
    assert result["source_count"] == result["valid_count"] + result["rejected_count"]
    assert captured["sources"] is sources
    assert captured["run_id"] == result["run_id"]
    assert captured["config"]["paths"]["sales"] == str(tmp_path / "data" / "sales.csv")
    assert transformed_sales[0]["order_id"].tolist() == ["O1", "O3"]
    assert mocked_database["calls"][0][0]["order_id"].tolist() == ["O1", "O3"]
    assert result["database_loaded_count"] == 2
    rejected_file = pd.read_csv(result["rejected_output_path"])
    assert rejected_file["order_id"].tolist() == ["O2"]
    assert rejected_file.loc[0, "rejection_reason"] == "UNKNOWN_PRODUCT"
    assert rejected_file.loc[0, "run_id"] == result["run_id"]


def test_validation_error_stops_pipeline_before_transformation(monkeypatch, tmp_path):
    config_path, _ = _valid_config(tmp_path)
    sources = {name: pd.DataFrame({"value": [1]}) for name in ("sales", "customers", "products", "stores")}
    monkeypatch.setattr(pipeline, "extract_all_sources", lambda path: sources)
    monkeypatch.setattr(pipeline, "generate_source_profile", lambda path, sources: pd.DataFrame())
    monkeypatch.setattr(pipeline, "validate_data", lambda *args, **kwargs: (_ for _ in ()).throw(ValidationError("sales: missing required columns: discount")))
    transformed = []
    monkeypatch.setattr(pipeline, "transform_data", lambda frames: transformed.append(frames))

    result = pipeline.main(config_path)

    assert result["status"] == "failed"
    assert result["error"] == "ValidationError: sales: missing required columns: discount"
    assert result["validation_summary"] is None
    assert result["integrations"]["validation"] == "failed"
    assert transformed == []


def test_empty_valid_sales_are_passed_to_transformation(monkeypatch, tmp_path):
    config_path, _ = _valid_config(tmp_path)
    _mock_quality_stages(monkeypatch, tmp_path)
    sales = pd.DataFrame({
        "order_id": ["O1"], "order_date": ["2025-01-01"],
        "customer_id": ["C1"], "product_id": ["P1"],
        "store_id": ["S1"], "quantity": [1], "unit_price": [10], "discount": [0],
    })
    sources = {
        "sales": sales,
        "customers": pd.DataFrame({"customer_id": ["C1"], "customer_name": ["Asha"], "city": ["Pune"]}),
        "products": pd.DataFrame({"product_id": ["P1"], "product_name": ["Rice"], "category": ["Grocery"]}),
        "stores": pd.DataFrame({"store_id": ["S1"], "store_name": ["Pune Store"], "region": ["West"]}),
    }
    valid = sales.iloc[0:0].copy()
    rejected = sales.copy()
    rejected["rejection_reason"] = "INVALID_QUANTITY"
    monkeypatch.setattr(transform_module, "OUTPUT_PATH", tmp_path / "empty_transformed.csv")
    monkeypatch.setattr(pipeline, "extract_all_sources", lambda path: sources)
    monkeypatch.setattr(pipeline, "generate_source_profile", lambda path, sources: pd.DataFrame())
    monkeypatch.setattr(
        pipeline,
        "validate_data",
        lambda source, run_id, config: (
            valid.copy(),
            rejected.assign(run_id=run_id),
            {"source_count": 1, "valid_count": 0, "rejected_count": 1,
             "count_reconciliation_passed": True},
        ),
    )
    result = pipeline.main(config_path)

    assert result["status"] == "success"
    assert result["valid_count"] == 0
    assert result["transformed_record_count"] == 0
    transformed = pd.read_csv(tmp_path / "empty_transformed.csv")
    assert transformed.empty


def test_validation_count_mismatch_stops_transformation(monkeypatch, tmp_path):
    config_path, _ = _valid_config(tmp_path)
    sources = {name: pd.DataFrame({"value": [1, 2]}) for name in ("sales", "customers", "products", "stores")}
    monkeypatch.setattr(pipeline, "extract_all_sources", lambda path: sources)
    monkeypatch.setattr(pipeline, "generate_source_profile", lambda path, sources: pd.DataFrame())
    monkeypatch.setattr(
        pipeline,
        "validate_data",
        lambda source, run_id, config: (source["sales"].iloc[:1], pd.DataFrame(columns=["rejection_reason", "run_id"]),
                                        {"count_reconciliation_passed": False}),
    )
    transformed = []
    monkeypatch.setattr(pipeline, "transform_data", lambda frames: transformed.append(frames))

    result = pipeline.main(config_path)

    assert result["status"] == "failed"
    assert "count reconciliation failed" in result["error"].lower()
    assert transformed == []


def test_failed_reconciliation_is_not_passed_and_stops_transformation(monkeypatch, tmp_path):
    config_path, _ = _valid_config(tmp_path)
    sources = {name: pd.DataFrame({"value": [1]}) for name in ("sales", "customers", "products", "stores")}
    monkeypatch.setattr(pipeline, "extract_all_sources", lambda path: sources)
    monkeypatch.setattr(pipeline, "generate_source_profile", lambda path, sources: pd.DataFrame())
    monkeypatch.setattr(
        pipeline,
        "validate_data",
        lambda source, run_id, config: (
            source["sales"].copy(),
            pd.DataFrame(columns=["rejection_reason", "run_id"]),
            {"run_id": run_id, "source_count": 1, "valid_count": 1, "rejected_count": 0,
             "duplicate_count": 0, "missing_mandatory_count": 0, "missing_mandatory_cells": 0,
             "rule_counts": {}},
        ),
    )
    monkeypatch.setattr(pipeline, "generate_quality_reports", lambda summary: {"quality_scorecard": "score.csv", "quality_rule_breakdown": "rules.csv"})
    monkeypatch.setattr(
        pipeline,
        "reconcile_validation",
        lambda *args: {"count_difference": 0, "revenue_difference": 15.25,
                       "reconciliation_status": "REVIEW REQUIRED", "missing_orders": 1,
                       "unexpected_orders": 0, "duplicate_valid_orders": 0},
    )
    monkeypatch.setattr(pipeline, "write_reconciliation_report", lambda reconciliation: "reconciliation.csv")
    transformed = []
    monkeypatch.setattr(pipeline, "transform_data", lambda frames: transformed.append(frames))

    result = pipeline.main(config_path)

    assert result["status"] == "failed"
    assert result["reconciliation_status"] == "REVIEW REQUIRED"
    assert result["revenue_difference"] == 15.25
    assert result["reconciliation_report_path"] == "reconciliation.csv"
    assert "ReconciliationFailure" in result["error"]
    assert transformed == []


def test_failed_run_then_successful_recovery_has_distinct_audit_files(
    monkeypatch, tmp_path, mocked_database
):
    config_path, _ = _valid_config(tmp_path)
    _mock_quality_stages(monkeypatch, tmp_path)
    sources = {name: pd.DataFrame({"value": [1]}) for name in ("sales", "customers", "products", "stores")}
    monkeypatch.setattr(pipeline, "extract_all_sources", lambda path: sources)
    monkeypatch.setattr(pipeline, "generate_source_profile", lambda path, sources: pd.DataFrame())
    monkeypatch.setattr(
        pipeline,
        "validate_data",
        lambda source, run_id, config: (
            source["sales"].copy(),
            pd.DataFrame(columns=["rejection_reason", "run_id"]),
            {"source_count": 1, "valid_count": 1, "rejected_count": 0,
             "count_reconciliation_passed": True},
        ),
    )
    transform_calls = []

    def fail_once_then_recover(_sources):
        transform_calls.append(True)
        if len(transform_calls) == 1:
            raise RuntimeError("first attempt failed")
        return pd.DataFrame({"order_id": ["O1"]})

    monkeypatch.setattr(pipeline, "transform_data", fail_once_then_recover)

    failed = pipeline.main(config_path)
    recovered = pipeline.main(config_path)

    assert failed["status"] == "failed"
    assert recovered["status"] == "success"
    assert failed["database_loading_status"] == "not_run"
    assert recovered["database_loading_status"] == "completed"
    assert len(mocked_database["calls"]) == 1
    assert failed["run_id"] != recovered["run_id"]
    assert failed["audit_log_path"] != recovered["audit_log_path"]
    assert Path(failed["audit_log_path"]).exists()
    assert Path(recovered["audit_log_path"]).exists()
    failed_events = [
        json.loads(line)
        for line in Path(failed["audit_log_path"]).read_text(encoding="utf-8").splitlines()
    ]
    recovered_events = [
        json.loads(line)
        for line in Path(recovered["audit_log_path"]).read_text(encoding="utf-8").splitlines()
    ]
    assert failed_events[-1]["status"] == "failed"
    assert recovered_events[-1]["status"] == "success"
    assert all(event["run_id"] == failed["run_id"] for event in failed_events)
    assert all(event["run_id"] == recovered["run_id"] for event in recovered_events)


def test_logging_fallback_does_not_fail_pipeline(monkeypatch, tmp_path):
    config_path, paths = _valid_config(tmp_path)
    _mock_quality_stages(monkeypatch, tmp_path)
    blocked_path = Path(paths["run_logs"])
    blocked_path.write_text("not a directory", encoding="utf-8")
    sources = {name: pd.DataFrame({"value": [1]}) for name in ("sales", "customers", "products", "stores")}
    monkeypatch.setattr(pipeline, "extract_all_sources", lambda path: sources)
    monkeypatch.setattr(pipeline, "generate_source_profile", lambda path, sources: pd.DataFrame())
    monkeypatch.setattr(
        pipeline,
        "validate_data",
        lambda source, run_id, config: (
            source["sales"].copy(),
            pd.DataFrame(columns=["rejection_reason", "run_id"]),
            {"source_count": 1, "valid_count": 1, "rejected_count": 0,
             "count_reconciliation_passed": True},
        ),
    )
    monkeypatch.setattr(pipeline, "transform_data", lambda _sources: pd.DataFrame({"order_id": ["O1"]}))

    result = pipeline.main(config_path)

    assert result["status"] == "success"
    assert result["audit_log_status"] == "degraded"
    assert result["audit_log_path"] is None
    assert "FileExistsError" in result["audit_log_error"]


def test_open_jsonl_write_failure_degrades_audit_without_failing_pipeline(
    monkeypatch, tmp_path
):
    config_path, _ = _valid_config(tmp_path)
    _mock_quality_stages(monkeypatch, tmp_path)
    sources = {
        name: pd.DataFrame({"value": [1]})
        for name in ("sales", "customers", "products", "stores")
    }
    monkeypatch.setattr(pipeline, "extract_all_sources", lambda path: sources)
    monkeypatch.setattr(
        pipeline, "generate_source_profile", lambda path, sources: pd.DataFrame()
    )
    monkeypatch.setattr(
        pipeline,
        "validate_data",
        lambda source, run_id, config: (
            source["sales"].copy(),
            pd.DataFrame(columns=["rejection_reason", "run_id"]),
            {
                "source_count": 1,
                "valid_count": 1,
                "rejected_count": 0,
                "count_reconciliation_passed": True,
            },
        ),
    )
    monkeypatch.setattr(
        pipeline, "transform_data", lambda _sources: pd.DataFrame({"order_id": ["O1"]})
    )

    original_emit = monitoring_logger._RunJsonFileHandler.emit

    class FailingStream:
        def write(self, _message):
            raise OSError("synthetic disk write failure")

        def flush(self):
            pass

        def close(self):
            pass

    def fail_after_open(handler, record):
        if not handler._failed:
            assert handler.stream is not None
            handler.stream.close()
            handler.stream = FailingStream()
        original_emit(handler, record)

    monkeypatch.setattr(
        monitoring_logger._RunJsonFileHandler, "emit", fail_after_open
    )

    result = pipeline.main(config_path)

    assert result["status"] == "success"
    assert result["audit_log_status"] == "degraded"
    assert Path(result["audit_log_path"]).exists()
    assert "OSError" in result["audit_log_error"]
    assert result["transformed_record_count"] == 1


def _setup_pipeline_until_transformation(monkeypatch, tmp_path, transformed):
    config_path, _ = _valid_config(tmp_path)
    _mock_quality_stages(monkeypatch, tmp_path)
    sources = {
        name: pd.DataFrame({"value": [1]})
        for name in ("sales", "customers", "products", "stores")
    }
    monkeypatch.setattr(pipeline, "extract_all_sources", lambda path: sources)
    monkeypatch.setattr(
        pipeline, "generate_source_profile", lambda path, sources: pd.DataFrame()
    )
    monkeypatch.setattr(
        pipeline,
        "validate_data",
        lambda source, run_id, config: (
            source["sales"].copy(),
            pd.DataFrame(columns=["rejection_reason", "run_id"]),
            {
                "source_count": 1,
                "valid_count": 1,
                "rejected_count": 0,
                "count_reconciliation_passed": True,
            },
        ),
    )
    monkeypatch.setattr(pipeline, "transform_data", lambda _sources: transformed)
    return config_path


def test_database_loader_failure_marks_pipeline_failed_and_logs_safe_outcome(
    monkeypatch, tmp_path, mocked_database
):
    transformed = pd.DataFrame({"order_id": ["VALIDATED_1"]})
    config_path = _setup_pipeline_until_transformation(
        monkeypatch, tmp_path, transformed
    )

    def fail_load(dataframe, engine, table_name="sales"):
        assert dataframe is transformed
        assert engine is mocked_database["engine"]
        raise RuntimeError("password=do-not-log")

    monkeypatch.setattr(pipeline, "load_sales_data", fail_load)

    result = pipeline.main(config_path)

    assert result["status"] == "failed"
    assert result["database_loading_status"] == "failed"
    assert result["integrations"]["database_loading"] == "failed"
    assert result["database_loaded_count"] is None
    assert result["database_loading_error"] == "RuntimeError"
    assert result["error"] == "DatabaseLoadingFailure: Database loading failed (RuntimeError)."
    assert mocked_database["engine"].disposed is True

    audit_text = Path(result["audit_log_path"]).read_text(encoding="utf-8")
    audit_events = [json.loads(line) for line in audit_text.splitlines()]
    assert "do-not-log" not in audit_text
    assert any(
        event.get("event") == "stage_failed"
        and event.get("stage") == "database_loading"
        for event in audit_events
    )
    failure_summary = next(
        event for event in audit_events
        if event.get("event") == "database_loading_summary"
    )
    assert failure_summary["database_loading_status"] == "failed"
    assert failure_summary["status"] == "failed"


def test_database_connection_failure_does_not_call_loader(
    monkeypatch, tmp_path, mocked_database
):
    transformed = pd.DataFrame({"order_id": ["VALIDATED_1"]})
    config_path = _setup_pipeline_until_transformation(
        monkeypatch, tmp_path, transformed
    )

    def fail_connection():
        raise RuntimeError("credentials must not be exposed")

    monkeypatch.setattr(pipeline, "get_db_connection", fail_connection)

    result = pipeline.main(config_path)

    assert result["status"] == "failed"
    assert result["database_loading_status"] == "failed"
    assert result["database_loading_error"] == "RuntimeError"
    assert mocked_database["calls"] == []
    assert mocked_database["engine"].disposed is False
    audit_text = Path(result["audit_log_path"]).read_text(encoding="utf-8")
    assert "credentials must not be exposed" not in audit_text

"""Tests for NovaMart pipeline orchestration and run reporting."""

import json

import pandas as pd

from src import main as pipeline
from src.transformation import transform as transform_module
from src.validation.validate import ValidationError


def _valid_config(tmp_path):
    data_path = tmp_path / "data"
    data_path.mkdir()
    paths = {}
    for name in ("sales", "customers", "products", "stores"):
        path = data_path / f"{name}.csv"
        path.write_text("id,value\n1,ok\n", encoding="utf-8")
        paths[name] = str(path)
    paths["rejected"] = str(tmp_path / "rejected")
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


def test_main_success_calls_existing_stages_and_returns_counts(monkeypatch, tmp_path):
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
    monkeypatch.setattr(pipeline, "transform_data", lambda frames: calls.append("transform") or pd.DataFrame({"id": [1, 2, 3]}))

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
    assert result["integrations"] == {"validation": "completed", "database_loading": "pending_interface"}
    assert calls == ["profile", "transform"]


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


def test_main_missing_config_returns_failed_status(tmp_path):
    result = pipeline.main(tmp_path / "missing.json")

    assert result["status"] == "failed"
    assert "configuration not found" in result["error"].lower()


def test_validation_rejections_are_saved_and_only_valid_sales_are_transformed(monkeypatch, tmp_path):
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

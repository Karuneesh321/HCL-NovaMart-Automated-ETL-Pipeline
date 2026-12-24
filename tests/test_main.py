"""Tests for NovaMart pipeline orchestration and run reporting."""

import json

import pandas as pd

from src import main as pipeline


def _valid_config(tmp_path):
    data_path = tmp_path / "data"
    data_path.mkdir()
    paths = {}
    for name in ("sales", "customers", "products", "stores"):
        path = data_path / f"{name}.csv"
        path.write_text("id,value\n1,ok\n", encoding="utf-8")
        paths[name] = str(path)
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({"paths": paths}), encoding="utf-8")
    return config_path, paths


def test_main_success_calls_existing_stages_and_returns_counts(monkeypatch, tmp_path):
    config_path, _ = _valid_config(tmp_path)
    sources = {name: pd.DataFrame({"value": [1, 2]}) for name in ("sales", "customers", "products", "stores")}
    calls = []
    monkeypatch.setattr(pipeline, "extract_all_sources", lambda path: sources)
    monkeypatch.setattr(pipeline, "generate_source_profile", lambda path, sources: calls.append("profile") or pd.DataFrame())
    monkeypatch.setattr(pipeline, "transform_data", lambda frames: calls.append("transform") or pd.DataFrame({"id": [1, 2, 3]}))

    result = pipeline.main(config_path)

    assert result["status"] == "success"
    assert len(result["run_id"]) == 32
    assert result["ended_at"] >= result["started_at"]
    assert result["duration_seconds"] >= 0
    assert result["source_record_counts"] == {name: 2 for name in sources}
    assert result["transformed_record_count"] == 3
    assert result["error"] is None
    assert result["integrations"] == {"validation": "pending_interface", "database_loading": "pending_interface"}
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
    sources = {name: pd.DataFrame({"value": [1]}) for name in ("sales", "customers", "products", "stores")}
    monkeypatch.setattr(pipeline, "extract_all_sources", lambda path: sources)
    monkeypatch.setattr(pipeline, "generate_source_profile", lambda path, sources: pd.DataFrame())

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

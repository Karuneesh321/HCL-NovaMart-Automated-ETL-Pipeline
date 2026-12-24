"""Unit tests for source extraction and structural profiling."""

import json

import pandas as pd
import pytest

from src.extraction.extract import (
    PROJECT_ROOT,
    extract_all_sources,
    extract_data,
    generate_source_profile,
    profile_dataframe,
)


def test_extract_data_reads_csv(tmp_path):
    source = tmp_path / "source.csv"
    source.write_text("id,value\n1,one\n2,two\n", encoding="utf-8")

    result = extract_data(source)

    assert result.to_dict(orient="records") == [
        {"id": 1, "value": "one"},
        {"id": 2, "value": "two"},
    ]


def test_extract_data_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError, match="Source file not found"):
        extract_data(tmp_path / "missing.csv")


@pytest.mark.parametrize("content", ["", "\n", "\"unfinished\n"])
def test_extract_data_empty_or_unreadable_csv_raises(tmp_path, content):
    source = tmp_path / "bad.csv"
    source.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError):
        extract_data(source)


def test_extract_all_sources_uses_config_and_logs_each_result(tmp_path, caplog):
    caplog.set_level("INFO")
    names = ("customers", "products", "stores", "sales")
    paths = {}
    for name in names:
        path = tmp_path / f"{name}.csv"
        path.write_text("id,value\n1,ok\n", encoding="utf-8")
        paths[name] = str(path)
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"paths": paths}), encoding="utf-8")

    result = extract_all_sources(config)

    assert tuple(result) == names
    assert all(len(frame) == 1 for frame in result.values())
    assert caplog.text.count("Extraction succeeded") == 4


def test_profile_dataframe_reports_metrics_and_sample():
    frame = pd.DataFrame({"id": [1, 1, 3], "value": ["a", None, "c"]})

    profile = profile_dataframe(frame, "example", "id")

    assert profile["row_count"] == 3
    assert profile["column_count"] == 2
    assert profile["column_names"] == ["id", "value"]
    assert profile["data_types"] == {column: str(dtype) for column, dtype in frame.dtypes.items()}
    assert profile["null_counts"] == {"id": 0, "value": 1}
    assert profile["duplicate_row_count"] == 0
    assert profile["duplicate_primary_key_count"] == 1
    assert len(profile["sample_records"]) == 3


def test_generate_source_profile_writes_consolidated_report():
    report = generate_source_profile()

    report_path = PROJECT_ROOT / "reports" / "profiling" / "source_profile.csv"
    saved = pd.read_csv(report_path)
    assert report["dataset_name"].tolist() == ["customers", "products", "stores", "sales"]
    assert saved["row_count"].tolist() == [100, 50, 10, 500]
    assert json.loads(saved.iloc[0]["sample_records"])

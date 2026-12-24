"""Read NovaMart source CSVs and create a consolidated source profile."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import pandas as pd


LOGGER = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "config.json"
EXAMPLE_CONFIG = PROJECT_ROOT / "config" / "config.example.json"
SOURCE_KEYS = ("customers", "products", "stores", "sales")
PRIMARY_KEYS = {
    "customers": "customer_id",
    "products": "product_id",
    "stores": "store_id",
    "sales": "order_id",
}


def extract_data(file_path: str | Path) -> pd.DataFrame:
    """Read a non-empty CSV into a DataFrame, with clear errors on bad input.

    Args:
        file_path: Path to a CSV file.

    Raises:
        FileNotFoundError: The requested path does not exist.
        ValueError: The file is empty or cannot be parsed as a CSV.
        PermissionError: The file exists but cannot be read.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Source file not found: {path}")
    if not path.is_file():
        raise ValueError(f"Source path is not a file: {path}")

    try:
        frame = pd.read_csv(path)
    except pd.errors.EmptyDataError as exc:
        raise ValueError(f"Source CSV is empty or has no header: {path}") from exc
    except PermissionError:
        raise
    except (pd.errors.ParserError, UnicodeDecodeError, OSError) as exc:
        raise ValueError(f"Unable to read source CSV {path}: {exc}") from exc

    if frame.empty and len(frame.columns) == 0:
        raise ValueError(f"Source CSV has no columns: {path}")
    return frame


def _load_config(config_path: str | Path | None = None) -> dict[str, Any]:
    """Load project configuration, preferring config.json over its template."""
    if config_path is None:
        path = DEFAULT_CONFIG if DEFAULT_CONFIG.exists() else EXAMPLE_CONFIG
    else:
        path = Path(config_path)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
    try:
        with path.open("r", encoding="utf-8") as config_file:
            config = json.load(config_file)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Project configuration not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in project configuration {path}: {exc}") from exc

    paths = config.get("paths")
    if not isinstance(paths, dict):
        raise ValueError(f"Configuration must contain a 'paths' object: {path}")
    missing = [key for key in SOURCE_KEYS if not paths.get(key)]
    if missing:
        raise ValueError(f"Configuration is missing source path(s): {', '.join(missing)}")
    return config


def extract_all_sources(config_path: str | Path | None = None) -> dict[str, pd.DataFrame]:
    """Extract customers, products, stores, and sales configured for NovaMart.

    Relative paths in the configuration are resolved from the project root.
    Each source result is logged. If any source fails, a RuntimeError listing
    all failures is raised instead of returning a misleading partial result.
    """
    config = _load_config(config_path)
    extracted: dict[str, pd.DataFrame] = {}
    failures: list[str] = []
    for name in SOURCE_KEYS:
        path = Path(config["paths"][name])
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        try:
            extracted[name] = extract_data(path)
            LOGGER.info("Extraction succeeded for %s (%d rows) from %s", name, len(extracted[name]), path)
        except (OSError, ValueError) as exc:
            failures.append(f"{name}: {exc}")
            LOGGER.error("Extraction failed for %s from %s: %s", name, path, exc)

    if failures:
        raise RuntimeError("One or more source extractions failed: " + "; ".join(failures))
    return extracted


def profile_dataframe(
    df: pd.DataFrame, dataset_name: str, primary_key: str
) -> dict[str, Any]:
    """Return structural and completeness metrics plus up to five sample rows."""
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df must be a pandas DataFrame")
    if primary_key not in df.columns:
        raise ValueError(f"Primary key column {primary_key!r} not found in {dataset_name}")
    sample_records = json.loads(df.head(5).to_json(orient="records", date_format="iso"))
    return {
        "dataset_name": dataset_name,
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "column_names": list(df.columns),
        "data_types": {column: str(dtype) for column, dtype in df.dtypes.items()},
        "null_counts": {column: int(count) for column, count in df.isna().sum().items()},
        "duplicate_row_count": int(df.duplicated().sum()),
        "primary_key": primary_key,
        "duplicate_primary_key_count": int(df[primary_key].duplicated().sum()),
        "sample_records": sample_records,
    }


def generate_source_profile(
    config_path: str | Path | None = None,
    sources: dict[str, pd.DataFrame] | None = None,
) -> pd.DataFrame:
    """Extract and profile all configured sources, writing a CSV report.

    Complex profile fields (column names, dtypes, null counts, and sample
    records) are stored as JSON strings in the consolidated CSV.
    """
    if sources is None:
        sources = extract_all_sources(config_path)
    profiles = [profile_dataframe(sources[name], name, PRIMARY_KEYS[name]) for name in SOURCE_KEYS]
    report = pd.DataFrame(profiles)
    report_path = PROJECT_ROOT / "reports" / "profiling" / "source_profile.csv"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    csv_report = report.copy()
    for column in ("column_names", "data_types", "null_counts", "sample_records"):
        csv_report[column] = csv_report[column].map(
            lambda value: json.dumps(value, ensure_ascii=False)
        )
    csv_report.to_csv(report_path, index=False)

    LOGGER.info("Source profile written to %s", report_path)
    print(f"Source profiling report: {report_path}")
    print("dataset    rows  columns  duplicate rows  duplicate primary keys")
    for profile in profiles:
        print(
            f"{profile['dataset_name']:<10} {profile['row_count']:>4}  "
            f"{profile['column_count']:>7}  {profile['duplicate_row_count']:>14}  "
            f"{profile['duplicate_primary_key_count']:>23}"
        )
    return report

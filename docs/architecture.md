# NovaMart ETL Pipeline Architecture

## Implemented workflow

`src/main.py` is the orchestration entry point. Calling `main()` (or running
`python -m src.main`) loads `config/config.json` when present and otherwise
uses `config/config.example.json`. It creates a UUID run ID, records UTC start
and end timestamps, logs structured JSON events, and returns a result
dictionary with status, duration, record counts, output path, and error details.

The current pipeline stages are:

1. **Extract** — `src.extraction.extract.extract_all_sources()` reads the
   configured customers, products, stores, and sales CSV files. Relative paths
   are resolved from the project root. Any source error fails the pipeline.
2. **Profile** — `generate_source_profile(..., sources=...)` profiles the same
   extracted frames and writes `reports/profiling/source_profile.csv`. Passing
   the existing frames avoids a second source read.
3. **Transform** — `src.transformation.transform.transform_data(sources)`
   cleans, converts, calculates gross and net sales, and left-joins the master
   data. It preserves unmatched records with per-master match flags and writes
   `data/processed/transformed_sales.csv`.
4. **Report** — orchestration reports source row counts, transformed row count,
   run status, UTC timestamps, and elapsed seconds. Failures are returned with
   an error description and logged with exception details.

The implemented stages do not call validation or load records into MySQL.
`src/validation/validate.py`, `src/loading/load.py`, and
`src/database/connection.py` currently expose no functions or integration
contracts. The orchestration result marks validation and database loading as
`pending_interface`; those steps must be connected after their owners provide
the callable interfaces, expected inputs, and failure behavior. No validation
or database load is claimed to have occurred.

## Configuration

The example config maps `sales`, `customers`, `products`, and `stores` to their
raw CSV paths and `processed` to the output directory. Relative source paths
are project-root-relative. The current transformation function writes to the
project default `data/processed/transformed_sales.csv`.

## Data flow

```text
data/raw/*.csv
      |
      v
extract_all_sources() ---> generate_source_profile(sources)
      |                            |
      +----------------------------+--> reports/profiling/source_profile.csv
      |
      v
transform_data(sources) ------> data/processed/transformed_sales.csv
      |
      +--> run result (counts, status, run ID, timing)
```

Validation and MySQL loading are future integration points between
transformation and final run success, pending teammate-owned interfaces.

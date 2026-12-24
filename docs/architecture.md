# NovaMart ETL Pipeline Architecture

## Implemented workflow

`src/main.py` is the orchestration entry point. Calling `main()` (or running
`python -m src.main`) loads `config/config.json` when present and otherwise
uses `config/config.example.json`. Each run receives a UUID, UTC start and end
timestamps, elapsed duration, structured JSON log events, and a result
dictionary with counts, status, and output paths.

The pipeline stages run in this order:

1. **Extract** — `src.extraction.extract.extract_all_sources()` reads the
   configured customers, products, stores, and sales CSV files. Relative paths
   are resolved from the project root. Any source error fails the run.
2. **Profile** — `generate_source_profile(..., sources=...)` profiles the
   extracted frames and writes `reports/profiling/source_profile.csv`. It uses
   the same source frames so extraction is not repeated.
3. **Validate** — `src.validation.validate.validate_data(sources, run_id,
   config)` returns valid sales, rejected sales, and a validation summary.
   Structural `ValidationError` failures stop the pipeline before transform.
   Record-level rejects are saved to
   `data/rejected/rejected_sales_<run_id>.csv`, retaining `run_id` and
   `rejection_reason`. Source, valid, and rejected counts are logged and
   reconciled before transformation.
4. **Transform** — orchestration passes `{**sources, "sales": valid_df}` to
   `src.transformation.transform.transform_data()`. Customer, product, and
   store frames are preserved. Even when no sales rows pass validation, the
   empty valid sales frame is passed through the transform stage.
   Transformed output is written to `data/processed/transformed_sales.csv`.
5. **Report** — the final run result reports source counts, validation summary,
   valid/rejected counts, rejected output path, transformed count, status,
   timings, and errors.

Validation business rules live in `src/validation/validate.py`; orchestration
does not duplicate them. The validation interface is described in
`docs/validation_interface.md`.

## Database integration

Database loading remains pending. `src/loading/load.py` and
`src/database/connection.py` do not currently expose a confirmed integration
contract for the orchestrator. The pipeline does not claim a MySQL load has
occurred.

## Configuration

The example config maps the four source datasets to raw CSV paths and provides
`processed` and `rejected` directories. Relative paths are resolved from the
project root. Transformation currently writes to the project default
`data/processed/transformed_sales.csv`.

## Data flow

```text
data/raw/*.csv
      |
      v
extract_all_sources() ---> generate_source_profile(sources)
      |                            |
      |                            +--> reports/profiling/source_profile.csv
      v
validate_data(sources, run_id, config)
      |                      |
      |                      +--> data/rejected/rejected_sales_<run_id>.csv
      v
transform_data({**sources, "sales": valid_df})
      |
      +--> data/processed/transformed_sales.csv
      +--> run result and structured logs
```

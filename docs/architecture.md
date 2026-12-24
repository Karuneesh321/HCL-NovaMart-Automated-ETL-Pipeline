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
4. **Quality scorecard** — `src.quality.scorecard.build_quality_scorecard()`
   uses the current validation summary to retain the existing quality,
   rejection, missing-value, duplicate, count-status, and rule-level metrics.
   Reports are written to `reports/quality_scorecard/quality_scorecard.csv`
   and `reports/quality_scorecard/quality_rule_breakdown.csv`.
5. **Reconciliation** — `src.reconciliation.validation_reconciliation.reconcile_validation()`
   compares the same run's source, valid, and rejected sales frames. It
   reconciles order ID occurrences, missing/unexpected orders, valid duplicate
   IDs, validation summary counts, and net sales. Net sales follow the project
   definition `quantity * unit_price - discount`, with discount treated as a
   monetary amount and amounts rounded to two decimal places. The report is
   written to `reports/reconciliation/validation_reconciliation.csv`.
   Reconciliation status is `PASSED` only when all checks pass; otherwise the
   pipeline stops before transformation and reports `REVIEW REQUIRED`.
6. **Transform** — orchestration passes `{**sources, "sales": valid_df}` to
   `src.transformation.transform.transform_data()`. Customer, product, and
   store frames are preserved. Even when no sales rows pass validation, the
   empty valid sales frame is passed through the transform stage.
   Transformed output is written to `data/processed/transformed_sales.csv`.
7. **Report** — the final run result includes source/valid/rejected counts,
   validation summary, count and revenue differences, reconciliation status,
   report paths, transformed count, status, timings, and errors.

## Run logging and failure audit

`src.monitoring.logger.configure_run_logging(run_id, log_dir)` installs a
run-scoped JSONL audit sink at `reports/run_logs/etl_<run_id>.jsonl` by default.
The optional `paths.run_logs` setting in the example config can override the
directory. A context filter adds the active run ID to existing component log
records without changing extraction, validation, transformation or
reconciliation behavior.

The orchestrator records pipeline start and finish plus start, completion and
failure events for configuration, extraction, profiling, validation, reject
persistence, quality reporting, reconciliation and transformation. Final
records include UTC timestamps, duration, status and safe exception metadata.
Exception text and traceback content are omitted from persistent audit events
to avoid recording source values or credentials; the returned run result keeps
the existing error detail for the caller.

Audit directory/file errors degrade `audit_log_status` and populate
`audit_log_error` in the run result. They do not fail ETL by themselves. The
pipeline continues with available console logging; if file writing fails
mid-run, already written JSONL records remain and the final record may be
unavailable. `INC-10` coverage is maintained in
`reports/testing/incident_coverage.csv` when the monitoring tests verify its
requirements.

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
build_quality_scorecard(validation_summary)
      |                      |
      |                      +--> reports/quality_scorecard/*.csv
reconcile_validation(source, valid, rejected, validation_summary)
      |                      |
      |                      +--> reports/reconciliation/validation_reconciliation.csv
      v
transform_data({**sources, "sales": valid_df})
      |
      +--> data/processed/transformed_sales.csv
      +--> run result and structured logs
```

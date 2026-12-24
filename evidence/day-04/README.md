# Day 04 Evidence Workspace

This folder is available for new screenshots captured by the contributor. Existing images are currently in the parent `evidence/` folder; their capture ownership and capture dates have not been established. Do not label those images as personal proof or move/overwrite them.

## Verified database-enabled run

- Run ID: `a6d66f2f0fcb44098c03c8652cc0fddb`.
- 500 source sales; 453 valid/transformed; 47 rejected with `INACTIVE_OR_UNVERIFIED_PRODUCT`.
- Reconciliation: `PASSED`.
- `novamart_etl_test_db.sales`: 453 loaded; independent verification 453/453 matched, no missing IDs, no value-mismatch rows and no duplicate transformed IDs.
- Schema: 19 columns, matching the loader contract.
- Committed audit: [etl_a6d66f2f0fcb44098c03c8652cc0fddb.jsonl](../../reports/run_logs/etl_a6d66f2f0fcb44098c03c8652cc0fddb.jsonl).
- Read-only verification script: `tests/verify_sales_load.py`.

The audit and verification script are repository artifacts. The separate stdout from the independent verification is not committed, so do not describe an unrecorded screenshot as already captured.

## Capture sequence

Use PowerShell from the project root. Capture with **Win+Shift+S** and save only newly captured images to this folder. Record the actual date and command. The ETL command performs a database write; use an isolated copy and the intended test database. Do not run schema setup just to capture evidence.

1. **Audit log:** run `Get-Content reports
un_logs\etl_a6d66f2f0fcb44098c03c8652cc0fddb.jsonl`; save as `08-mysql-run-audit.png`. Capture the relevant start, reconciliation, database-loading summary and pipeline-finished lines.
2. **Independent verification:** from an isolated project copy with the correct test DB environment configured, run `.\.venv\Scripts\python.exe tests\verify_sales_load.py`; save output as `09-mysql-load-verification.png` only if the script exits successfully and shows matching counts/schema with zero mismatches. This is read-only.
3. **Future fresh end-to-end run (optional):** from the isolated copy, run `.\.venv\Scripts\python.exe -m src.main`; save as `01-etl-execution.png` only after success. It loads data, creates a new run ID/log and may update fixed report/output paths. Do not rerun merely to make a screenshot if that database write is not intended.
4. **Tests:** run `.\.venv\Scripts\python.exe -m pytest -q` in the isolated copy; save the final result as `05-pytest-results.png`. Record whether database-dependent tests were skipped.
5. **Git authorship:** run `git log -7 --date=iso-strict --pretty=format:"%h | %an | %ad | %s"`; save as `06-git-history.png`.

For scorecard and reconciliation screenshots, use the commands in `../README.md` and verify each report's run ID first. A later execution may overwrite fixed-name reports; preserve existing evidence and use an isolated copy when necessary.

## Evidence register

| Filename | Description | Personally captured date | Command | Related run/commit |
|---|---|---|---|---|
| _No verified personal screenshot is recorded in this folder yet_ | | | | |

The `72 passed` image in the parent `evidence/` directory remains an existing local image of unknown capture ownership/date. It is distinct from Deekshith's separately reported 93-test QA result and is not registered here as personal proof.

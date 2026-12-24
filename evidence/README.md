# NovaMart Evidence Index

This index distinguishes local screenshot files, team QA evidence and committed pipeline artifacts. A file's presence in the workspace does not establish who captured it or when it was captured.

## Verified MySQL execution artifact

The successful database-enabled run is identified by run ID `a6d66f2f0fcb44098c03c8652cc0fddb`.

- Committed run-scoped audit: [etl_a6d66f2f0fcb44098c03c8652cc0fddb.jsonl](../reports/run_logs/etl_a6d66f2f0fcb44098c03c8652cc0fddb.jsonl).
- Pipeline result: 500 source sales, 453 valid/transformed, 47 rejected; reconciliation `PASSED`.
- Database target: `novamart_etl_test_db.sales`; 453 rows loaded.
- Independent verification result: 453/453 matched; 0 missing IDs, 0 value-mismatch rows, 0 duplicate transformed IDs; the 19-column table schema matched the loader.
- Rejection reason: `INACTIVE_OR_UNVERIFIED_PRODUCT`.
- Verification scripts: `tests/setup_sales_schema.py` and `tests/verify_sales_load.py`.

The audit is committed. The detailed independent verification output is not committed separately, so retain that distinction when citing these results.

## Screenshot files already present in `evidence/`

The following image files were inspected in the workspace. They are not tracked by Git in the reviewed working tree. Their capture owner and capture date are not established; filesystem timestamps are not treated as capture dates. Descriptions below are limited to visible subjects and outputs.

| Existing filename | Visible subject / run shown | Provenance status |
|---|---|---|
| `01-git-contribution.png` | Branch and Git history | Capture owner/date unknown |
| `02-ETL execution.png` | Earlier ETL output, run ID `b2b3f8e70a2f4cde9008e76bf5ca270b`; 500 source, 453 valid, 47 rejected, 453 transformed | Capture owner/date unknown; not the MySQL run |
| `03-validation-results.png.png` | Validation output, run ID `534458a5b4ad4724a83076038f73ac04`; 500/453/47 and 90.6% quality | Capture owner/date unknown; not the MySQL run |
| `04-quality-scorecard.png.png` | Quality scorecard output for an earlier run (`b2b3...` visible) | Capture owner/date unknown |
| `05-reconciliation-results.png.png` | Reconciliation output for an earlier run (`b2b3...` visible), status `PASSED` | Capture owner/date unknown |
| `06-automated-testing.png.png` | Pytest terminal showing `72 passed in 4.63s` | Capture owner/date unknown; distinct from Deekshith's reported 93-test QA result |
| `07-commit-history.png.png` | Git history and commit authors | Capture owner/date unknown |

These files are not described as screenshots personally captured by Karunesh. No image in this list shows the successful MySQL run ID `a6d66f2f0fcb44098c03c8652cc0fddb`.

## Team QA evidence and test-count distinction

`reports/testing/qa_testing_summary.csv` and associated reports are existing team QA artifacts. They show a 60-test full regression result and separate validation/incident result sets (31 and 10). Deekshith's 93-test QA result is separately reported; current tracked artifacts do not substantiate one combined 93-test invocation. The 72-pass screenshot above is an earlier distinct result and is not attributed as Karunesh's personally captured evidence.

## Capture checklist for future personal evidence

Run commands from the repository root in PowerShell. Capture with **Win+Shift+S** only after the corresponding output is visible. Save newly captured images under `evidence/day-04/`; record actual capture date, command and run ID. These commands can create new reports/logs or update fixed report outputs, so use an isolated project copy if preserving current artifacts matters.

| Evidence | Suggested filename | Command | Capture point |
|---|---|---|---|
| Existing successful run audit | `day-04/08-mysql-run-audit.png` | `Get-Content reports
un_logs\etl_a6d66f2f0fcb44098c03c8652cc0fddb.jsonl` | Capture the lines showing run ID, reconciliation passed, database loading success and 453 loaded rows. |
| Independent database verification | `day-04/09-mysql-load-verification.png` | `.\.venv\Scripts\python.exe tests\verify_sales_load.py` from the isolated project root with the intended DB environment configured | Capture only after the script reports the database, matching counts, schema and zero mismatch values. Do not run setup again for this evidence. |
| ETL execution | `day-04/01-etl-execution.png` | `.\.venv\Scripts\python.exe -m src.main` from an isolated project copy with explicit intended DB configuration | After the pipeline returns success; record its new run ID and audit path. This executes a database load. |
| Validation output | `day-04/02-validation-results.png` | Same isolated ETL command above | Capture validation counts from that same run; do not launch a second run just for this screenshot. |
| Scorecard | `day-04/03-quality-scorecard.png` | `Get-Content reports\quality_scorecard\quality_scorecard.csv; Get-Content reports\quality_scorecard\quality_rule_breakdown.csv` | After identifying the report's run ID. |
| Reconciliation | `day-04/04-reconciliation.png` | `Get-Content reports
econciliationalidation_reconciliation.csv` | After confirming the report belongs to the run being documented. |
| Pytest | `day-04/05-pytest-results.png` | `.\.venv\Scripts\python.exe -m pytest -q` | After the test process finishes; label the exact command/result. |
| Git history | `day-04/06-git-history.png` | `git log -7 --date=iso-strict --pretty=format:"%h | %an | %ad | %s"` | Capture verified authors and timestamps. |

These commands assume the isolated project copy has its own `.venv` and are run from that copy's root; use its configured Python interpreter path if the environment is stored elsewhere. Do not run the ETL command against a database unless its target and write impact are intended.

## Personal capture register

No screenshot is currently indexed here as a verified personal capture. Add entries only after personally capturing the image and recording the actual date.

| Filename | Description | Captured date | Command | Run/commit ID |
|---|---|---|---|---|
| _Add after capture; no verified personal capture currently recorded_ | | | | |

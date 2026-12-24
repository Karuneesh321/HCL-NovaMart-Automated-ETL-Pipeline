# NovaMart Database QA Report

## Developer Details

- Name: Deekshith R Gowda
- Role: Data Validation, QA and Testing
- Date: 24 December 2026
- Tested branch: feature/database-engineering
- Reported implementation commit: 0e0b6fa

## Testing Environment

- Isolated Git worktree: NovaMart-Database-QA
- Isolated database: NovaMart_QA_Test_DB
- Database engine: MySQL InnoDB
- Python database interface: SQLAlchemy and PyMySQL

## Database Test Results

| Test | Scenario | Result |
|---|---|---|
| DB-01 | Database connection | PASS |
| DB-02 | Schema compatibility | PASS |
| DB-03 | Initial batch loading | PASS |
| DB-04 | Revenue reconciliation | PASS |
| DB-05 | Safe same-batch rerun | FAIL |
| DB-06 | Duplicate storage prevention | PASS |
| DB-07 | Incremental mixed batch | FAIL |
| DB-08 | Multi-chunk transaction rollback | PASS |

## Test Summary

- Total tests: 8
- Passed: 6
- Failed: 2
- Pass rate: 75%

## Database Reconciliation

- Transformed records: 453
- Loaded records: 453
- Expected revenue: INR 3110766.94
- Actual revenue: INR 3110766.94
- Revenue difference: INR 0.00
- Rollback residual records: 0

## Identified Defects

1. Hardcoded database selection in schema script.
2. Append-only loading causes same-batch rerun failure.
3. Mixed existing and new order IDs cause loading failure.
4. Required additional database tables are absent.
5. SQL reporting file is empty.

## Transaction Recovery

A batch exceeding the loader chunk size was used to
simulate a failure after the first chunk was inserted.

The transaction failed and all inserted test records
were rolled back successfully.

## Pending Verification

- Regression testing after loader corrections.
- Actual ETL pipeline database outage and recovery.
- Complete pipeline partial-load recovery.
- Persistent audit logging.
- Final database-backed end-to-end regression.

## Limitations

The database loader was independently tested using
an isolated SQLAlchemy connection rather than the
production connection configuration.

Component-level transaction rollback was verified.
Complete ETL orchestration recovery remains pending.

## Conclusion

Initial loading, revenue reconciliation and transaction
rollback are verified. Safe rerun and incremental
loading defects must be resolved before final acceptance.

## Corrected Loader Regression Results

- DB-05 Safe same-batch rerun: PASS
- DB-07 Incremental mixed batch: PASS
- DB-10 Incremental batch rerun: PASS
- DB-09 Baseline restoration: PASS
- Original records: 453
- Incremental records: 454
- Repeated incremental records: 454
- Restored records: 453
- Restored revenue: INR 3110766.94

DB-QA-02 and DB-QA-03 are closed following
successful independent MySQL regression testing.

Complete pipeline recovery and persistent audit
logging verification remain pending.

## Final Database Loader Regression

Tested commit: 0ffa42d

- DB-05 Safe same-batch rerun: PASS
- DB-07 Incremental loading: PASS
- DB-08 Multi-chunk transaction rollback: PASS
- Total tests: 3
- Passed: 3
- Failed: 0
- Skipped: 0
- Execution time: 0.87 seconds

Corrected database loader regression is complete.
Full pipeline recovery remains pending integration.

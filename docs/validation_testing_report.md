# NovaMart - Validation and QA Testing Report

## Individual Contribution

- Developer: Deekshith R Gowda
- Role: Data Validation, QA and Testing
- Branch: feature/validation-qa
- Date: 24 December 2026

## Objective

Verify data quality, business rules, referential integrity,
quarantine handling and ETL reliability.

## Testing Environment

- Python 3.14.8
- Pandas 3.1.2
- NumPy 2.5.5
- pytest 9.2.0
- macOS
- Visual Studio Code

## Dataset Validation Results

| Metric | Result |
|---|---:|
| Source sales records | 500 |
| Valid records | 453 |
| Rejected records | 47 |
| Valid percentage | 90.6% |
| Rejected percentage | 9.4% |
| Duplicate orders | 0 |
| Missing mandatory records | 0 |
| Inactive product transactions | 47 |
| Count reconciliation | PASS |

All rejected records were associated with inactive products.

## Automated Testing Results

| Test Category | Total | Passed | Failed |
|---|---:|---:|---:|
| Existing ETL tests | 19 | 19 | 0 |
| Validation unit tests | 31 | 31 | 0 |
| Incident and recovery tests | 10 | 10 | 0 |
| Full regression suite | 60 | 60 | 0 |

Overall pass rate: 100%
Full regression execution time: 0.91 seconds.
Individual automated test contribution: 41 tests.

## Incident Testing

- INC-01: Missing column detection - PASS
- INC-02: Incorrect quantity datatype - PASS
- INC-03: Within-batch duplicate detection - PASS
- INC-04: Broken product reference - PASS
- INC-07: Sales calculation verification - PASS
- INC-08: Invalid date detection - PASS
- INC-09: Empty input detection - PASS

## Additional Verification

- Recovery after schema correction
- Repeatable batch validation
- Referential integrity verification
- Multiple rejection reasons
- Run identifier tracking
- Source data preservation
- Record count reconciliation

## Pending Integration Testing

- INC-05: Database unavailability
- INC-06: Partial database loading and recovery
- INC-10: Pipeline audit logging
- Database-level rerun idempotency
- Incremental batch loading
- Post-load SQL verification

## Limitations

Python-level repeatability does not establish database-level
idempotency. Component tests do not establish complete
end-to-end pipeline recovery.

The validation configuration argument is currently reserved
for compatibility. Mandatory business rules remain enforced.

## Conclusion

All 60 automated component and regression tests passed.
The validation engine successfully separated valid and
invalid sales records while preserving rejection reasons.
End-to-end database and audit testing remains pending.

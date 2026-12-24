# NovaMart Automated ETL Pipeline – Final Reconciliation and Audit Report

## 1. Execution overview
- Date: 24 December 2026
- Run ID: `a6d66f2f0fcb44098c03c8652cc0fddb`
- Duration: 0.737 seconds
- Pipeline status: SUCCESS
- Audit evidence: `reports/run_logs/etl_a6d66f2f0fcb44098c03c8652cc0fddb.jsonl`

## 2. Stage verification
| Stage | Status | Duration (ms) |
|---|---|---:|
| Configuration | Success | 1.48 |
| Extraction | Success | 44.73 |
| Profiling | Success | 58.38 |
| Validation | Success | 69.19 |
| Rejection persistence | Success | 5.02 |
| Quality scorecard | Success | 7.76 |
| Reconciliation | Success | 10.55 |
| Transformation | Success | 177.86 |
| Database loading | Success | 338.20 |

## 3. Reconciliation and data quality
| Metric | Result | Evidence |
|---|---:|---|
| Source sales records | 500 | Earlier validation log |
| Valid records | 453 | Earlier validation log |
| Rejected records | 47 | Earlier validation log |
| Acceptance rate | 90.6% | Earlier validation log |
| Duplicate records | 0 | Earlier validation log |
| Missing mandatory values | 0 | Earlier validation log |
| Transformed records | 453 | Team lead confirmation |
| MySQL loaded records | 453 | Final JSONL |
| Expected versus loaded count difference | 0 | Calculated |
| Revenue difference | INR 0 | Earlier reconciliation log |
| Missing loaded records | 0 | Team lead confirmation |
| Value mismatches | 0 | Team lead confirmation |
| Reconciliation status | PASSED | Final JSONL |

The earlier validation run rejected 47 records for inactive or unverified products. The source count reconciles as 500 = 453 + 47. The final database-enabled run reports 453 loaded rows, matching the expected valid count.

## 4. Audit finding and resolution
The earlier execution (`1fb136822345466fa9f41136023d935e`) ended after transformation and did not record database loading. This evidence gap was identified during audit review. A fresh database-enabled execution subsequently recorded successful database loading and overall pipeline completion.

## 5. Conclusion and evidence limitations
All nine stages completed successfully, and the final JSONL explicitly reports PASSED reconciliation and 453 loaded rows. The team lead reports independent verification of zero missing records and value mismatches. The final JSONL does not expose detailed validation counts, revenue totals or row-level comparison results; those metrics are attributed to the earlier run or team confirmation rather than independently reverified from the final log. No failed stage is visible in the supplied final log. The previously identified missing loading-stage evidence is resolved.

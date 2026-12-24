# Data Analysis, Reconciliation and Quality Scorecard

## Objective
Ensure data accuracy, completeness and consistency across the ETL pipeline through validation reporting, revenue reconciliation, SQL analysis and post-load verification.

## Implemented Modules

- `quality_scorecard.py` – Generates data quality metrics and validation rule breakdown.
- `reconciliation.py` – Reconciles source, valid and rejected records and revenue.
- `analysis_queries.sql` – Contains 11 SQL business analysis and verification queries.
- `post_load_reconciliation.py` – Compares transformed data against MySQL-loaded records.

## Tools and Technologies

Python, Pandas, MySQL, MySQL Connector, MySQL Workbench, VS Code and GitHub.

## Data Quality Results

| Metric | Result |
|---|---:|
| Source records | 500 |
| Valid records | 453 |
| Rejected records | 47 |
| Data quality percentage | 90.6% |
| Rejection percentage | 9.4% |
| Duplicate records | 0 |
| Missing mandatory values | 0 |

All 47 rejected records were associated with inactive or unverified products.

## Revenue Reconciliation

| Metric | Amount (INR) |
|---|---:|
| Source net sales | 33,12,666.79 |
| Accepted net sales | 31,10,766.94 |
| Rejected net sales | 2,01,899.85 |
| Revenue difference | 0.00 |

**Reconciliation Status: PASSED**

## MySQL Post-Load Verification

- Expected records: 453
- Loaded records: 453
- Duplicate orders: 0
- Missing orders: 0
- Unexpected orders: 0
- Individual order revenue mismatches: 0
- Revenue difference: 0.00

**Post-Load Reconciliation Status: PASSED**

## Generated Reports

- `reports/quality_scorecard/quality_scorecard.csv`
- `reports/quality_scorecard/quality_rule_breakdown.csv`
- `reports/reconciliation/validation_reconciliation.csv`
- `reports/reconciliation/post_load_reconciliation.csv`

## Challenges and Solutions

- Dependency on teammates' ETL and validation outputs: Retrieved the required files from their GitHub branches.
- Rejected records affecting reconciliation: Incorporated accepted and rejected records into count and revenue verification.
- MySQL authentication issue: Verified connection credentials and established a successful Python-to-MySQL connection.

## Conclusion

The initial batch was successfully reconciled across source, validation, transformation and local MySQL loading stages, with zero record count and revenue discrepancies.

## Pending Integration

Final pipeline run reporting, run-specific SQL queries and integrated pipeline verification are pending completion of the central ETL orchestration.
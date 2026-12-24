# NovaMart ETL Dashboard

Power BI dashboard assets for the HCL NovaMart Automated ETL Pipeline.

## Source
- Main fact table: `data/processed/transformed_sales.csv`
- ETL scorecard: `data/processed/quality_scorecard/quality_scorecard.csv`
- Rule breakdown: `data/processed/quality_scorecard/quality_rule_breakdown.csv`

Import these CSVs into Power BI Desktop using **Home → Get data → Text/CSV**.

## KPI cards
Create Card visuals for:
1. Total Net Sales — `[Total Net Sales]`
2. Total Orders — `[Total Orders]`
3. Total Quantity — `[Total Quantity]`
4. Data Quality % — `[Data Quality %]`
5. Valid Records — `[Valid Records]`
6. Rejected Records — `[Rejected Records]`

## Charts
- Sales Trend: Line chart; X-axis `order_date` (Date), Y-axis `[Total Net Sales]`.
- Sales by Region: Clustered bar chart; Y-axis `region`, X-axis `[Total Net Sales]`.
- Sales by Category: Clustered column chart; X-axis `category`, Y-axis `[Total Net Sales]`.
- Rejection Reasons: Bar chart using `quality_rule_breakdown.csv`; axis `rule_name`, value `record_count`.
- Valid vs Rejected: Donut chart using the ETL scorecard table; category `metric`, value `record_count` after shaping the two rows `Valid Records` and `Rejected Records`.

## Notes
- `transformed_sales.csv` contains valid transformed sales rows only (453 rows).
- The quality scorecard reports 500 source rows, 453 valid rows, 47 rejected rows, 0 duplicates, and 90.6% data quality.
- Rejection breakdown reports 47 `INACTIVE_OR_UNVERIFIED_PRODUCT` records; other listed quality rules have 0.
- Do not add the 500/453/47 scorecard values into the sales fact table. Keep ETL quality metrics separate from sales metrics.
- Format `net_sales` as currency/decimal and use Sum aggregation.

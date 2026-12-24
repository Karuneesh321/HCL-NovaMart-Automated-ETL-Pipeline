# Dashboard build order (deadline-friendly)

1. Keep the existing `Total Net Sales` card.
2. Create a new Card. Put `order_id` in **Value** (not Categories); dropdown → **Count (Distinct)**. Title: Total Orders.
3. Duplicate that card; replace the field with `quantity`, aggregation Sum. Title: Total Quantity.
4. Add a Line chart: `order_date` on X-axis, `net_sales` on Y-axis (Sum). Title: Sales Trend.
5. Add a Clustered bar chart: `region` on Y-axis, `net_sales` on X-axis (Sum). Title: Sales by Region.
6. Add a Clustered column chart: `category` on X-axis, `net_sales` on Y-axis (Sum). Title: Sales by Category.
7. Import `quality_scorecard.csv` and `quality_rule_breakdown.csv` as separate tables. Add cards for Data Quality Percentage, Valid Records, Rejected Records.
8. Add a bar chart from `quality_rule_breakdown`: `rule_name` as category, `record_count` as value. Title: Rejection Reasons.
9. Save as `powerbi/NovaMart_ETL_Dashboard.pbix`.

Suggested page arrangement:
- Header: “NovaMart | Sales & ETL Quality Dashboard”
- First row: Total Net Sales | Total Orders | Total Quantity | Data Quality %
- Second row: Sales Trend (wide) | Sales by Region
- Third row: Sales by Category | Rejection Reasons
- Optional bottom row: Valid Records | Rejected Records

Before submission:
- Ctrl+S.
- Save the PBIX in the repository's `powerbi/` folder.
- Add screenshots under `powerbi/dashboard_screenshots/`.
- `git add powerbi/ && git commit -m "Add NovaMart Power BI dashboard" && git push -u origin feature/powerbi-dashboard`

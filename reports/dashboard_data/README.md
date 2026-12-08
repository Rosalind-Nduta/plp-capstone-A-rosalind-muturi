# Dashboard data sources

The live project preview is an interactive dashboard. If the course reviewer requires Looker Studio, these aggregate-only CSVs are ready to import into Google Sheets and then connect as Looker Studio data sources:

- `monthly_sales.csv`: month-level delivered GMV, order count, and average order value by state.
- `year_state_kpis.csv`: annual and whole-window GMV, orders, repeat rate, on-time rate, and review score by state.
- `category_sales.csv`: delivered sales by category, year, and state. Low-count groups are combined.
- `customer_segments.csv`: RFM customer counts and average spend by segment and state. Low-count groups are combined.

Suggested view: scorecards for GMV, orders, average order value, and repeat-customer rate; monthly GMV trend; category and customer-state breakdowns; RFM segment chart; filter controls for `year` and `state`. Keep both `All Brazil` and `All` records as the summary rows, not as separate territories or time periods.

Looker Studio publishing still requires the student’s own Google account; this package does not publish to an external Google workspace.

# Brazilian E-Commerce Performance | Track A

**Required public GitHub repository name:** `plp-capstone-a-rosalind-muturi`<br>
**Author:** Rosalind Nduta Muturi · **Track:** A — Retail and E-Commerce Performance<br>
**Dataset:** [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) · **Licence:** CC BY-NC-SA 4.0 · **Accessed:** 2026-12-08

## Business problem

Olist’s commercial and operations leads need to decide where to focus customer-retention campaigns, regional/category investment, and delivery improvements. This case study uses the historical marketplace dataset to establish a measurable baseline, identify high- and low-value customer groups, and test whether delivery timing is associated with review scores. The named stakeholder is an analysis assumption because no specific person was supplied.

### Analytical questions and success measures

1. How did delivered item-price sales and order volume change month to month, and how did Jan–Aug 2018 compare with the same months in 2017?
2. Which customer states and product categories contributed the most delivered GMV?
3. How many buyers returned, and how do RFM customer segments differ in average spend?
4. How much repeat purchasing appears in monthly customer cohorts?
5. Are order-level review scores different for on-time versus late deliveries?

Success means a second analyst can reproduce the 20-month scorecard and all reported charts from the listed Kaggle files; the six quality dimensions, cleaning log, SQLite tables, seven SQL questions, RFM/cohort analysis, and statistical test are included. No unsupported revenue target is invented.

## Key findings

- **Delivered GMV:** R$13,181,027 across **96,211 delivered orders** from January 2017 through August 2018; average order value was **R$137.00**. GMV is item price only, not profit or net revenue.
- **Growth:** Jan–Aug GMV rose **141.1% year over year**, from R$2,993,456 to R$7,218,125. August 2018 was **3.4% below July**; the later 2018 tail is excluded because it is incomplete.
- **Concentration:** São Paulo (SP) contributed **38.4%** of GMV. Health and beauty led categories at **R$1,229,558** (9.3%).
- **Retention:** **3.0%** of distinct buyers placed more than one delivered order in the window. RFM classified 6,293 buyers as Champions and 14,913 as At risk; average spend was R$296 versus R$47, about **6.2×** higher for Champions.
- **Delivery and reviews:** **91.9%** of delivered orders with complete dates arrived on time. Mean order-level review score was **4.30/5 on time** versus **2.57/5 late**; the two-sided Mann–Whitney U test gives **p < 0.001**. This is an association, not proof of causation; the order-level test does not adjust for repeat orders by the same buyer.
- **Data-quality note:** 814 rows share 789 reused review IDs across distinct orders. The project keeps each order’s score, drops the unreliable review IDs from clean tables, and averages ratings per order for analysis.

## Tools

Python, pandas, NumPy, SQLite, SQL, Matplotlib, SciPy, Jupyter, openpyxl, ReportLab, React, TypeScript, Recharts, and Tailwind CSS.

## Repository structure

```text
data/README.md                  Source, licence, field notes, privacy statement, download steps
notebooks/01_cleaning.ipynb     Six-dimension audit, cleaning log, pseudonymisation, SQLite
notebooks/02_eda.ipynb          Univariate, bivariate, RFM, cohort retention, charts
notebooks/03_analysis.ipynb     Seven SQL results, KPI scorecard, statistical test, exports
reports/                        Executive summary, visual report, slides, workbook, dashboard data
sql/queries.sql                  Seven commented analytical queries
src/cleaning.py                  Reusable cleaner returning cleaned rows and a log
src/analytics.py                 Shared cleaning, scoring, and analysis calculations
src/data/olist-dashboard.json    Aggregate-only data used by the live dashboard
src/reporting.py                 Dashboard, workbook, PDF, and slide generator
tests/test_analytics.py          Python cleaning and RFM rule checks
requirements.txt                 Python notebook and report dependencies
```

Raw source files and the local SQLite database are not distributed. Published outputs contain aggregate data only; small state/category/segment groups are combined. See [data/README.md](data/README.md) for the full Ethics and Privacy Statement.

## How to run

1. Clone the public repository and install Python dependencies:

   ```sh
   python -m pip install -r requirements.txt
   ```

2. Create `data/raw/`, download the dataset from the [Olist Kaggle page](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), extract the CSV files there, and do not commit them. The notebooks also accept the individual `.csv.zip` archives.
3. Start Jupyter and run the notebooks in order: `01_cleaning.ipynb`, `02_eda.ipynb`, then `03_analysis.ipynb`. Notebook 01 creates `data/processed/olist.sqlite`; later notebooks use that database.
4. Notebook 03 regenerates the privacy-safe dashboard JSON, Excel workbook, PDF reports, slide deck, dashboard image, and Looker Studio import files.
5. Run the included project rules with:

   ```sh
   python -m unittest discover -s tests -p 'test_*.py'
   ```

## Dashboard and reports

- **Interactive dashboard preview:** https://id-preview--310f5c79-2529-4c26-8d72-9f18e345ea6a.lovable.app/
- **Dashboard image:** [reports/dashboard.png](reports/dashboard.png)
- **Executive summary:** [reports/executive_summary.pdf](reports/executive_summary.pdf)
- **Visual report:** [reports/visual_report.pdf](reports/visual_report.pdf)
- **Presentation:** [reports/slides.pdf](reports/slides.pdf) — 8 slides
- **Stakeholder workbook:** [reports/stakeholder_summary.xlsx](reports/stakeholder_summary.xlsx)

The live view is the project dashboard. If the assessor strictly requires Looker Studio, use the aggregate CSVs in `reports/dashboard_data/` and its `README.md` to publish from your own Google account; this workspace cannot publish to an external Google account.

## Author

**Name:** Rosalind Nduta Muturi<br>
**Track:** A — Retail and E-Commerce Performance<br>
**Repository:** `plp-capstone-a-rosalind-muturi`

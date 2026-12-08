# Data source and handling

## Source, licence, and access date

- **Dataset:** Brazilian E-Commerce Public Dataset by Olist, supplied by Olist and hosted on Kaggle.
- **Source page:** https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
- **Licence:** Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (CC BY-NC-SA 4.0). Attribute Olist and keep derivative work non-commercial and under the same licence.
- **Accessed:** 2026-12-08 (the uploaded Kaggle files supplied for this project).
- **Included source tables:** customers, orders, order items, payments, reviews, products, sellers, and product-category translations.
- **Not used:** `olist_geolocation_dataset.csv`; ZIP-level coordinates are unnecessary for the questions and create avoidable location-privacy risk.

## Getting the source files

Raw data is not redistributed in this repository. This avoids republishing customer-level records. Download the dataset from the source page above, accept Kaggle's dataset terms, and extract the CSV files into `data/raw/`. Individual `.csv.zip` archives are also accepted by the notebooks. The largest source table (geolocation) is deliberately not required. The notebooks use the eight listed source tables and fail with a clear message if one is missing.

The grain varies by table: customers are one row per order-level customer record; orders are one row per order; order items are one row per item within an order; payments are one row per payment sequence; reviews are one row per review; products and sellers are one row per catalogue product or seller; translations are one row per Portuguese category.

## Fields used

- **Orders:** status, purchase timestamp, delivered timestamp, estimated delivery timestamp, and join key.
- **Customers:** customer join key, pseudonymous unique-customer key, and state. City and ZIP prefix are not retained in the clean database.
- **Order items:** order, product, and seller join keys; item price and freight; item number.
- **Payments:** order key, payment type, sequence, instalments, and payment value (used only for mix analysis; it is not GMV).
- **Reviews:** order key, 1–5 score, and review timestamps. The source reuses 789 review IDs across different orders (814 repeated-key rows); rows are retained, scores are averaged per order, and review IDs/free text are not retained.
- **Products, sellers, translations:** category, seller state, and product/seller join keys; product dimensions are audited but not needed for the scorecard.

## Ethics and Privacy Statement

The source contains pseudonymous customer, order, product, and seller identifiers; customer and seller city/state; customer ZIP prefixes; precise ZIP-level latitude/longitude in the unused geolocation file; and free-text review titles and comments that can contain sensitive or identifying content. Purchase and delivery timestamps may also reveal behavioural patterns. Pseudonymous IDs are still linkable data and are not treated as anonymous.

The clean SQLite tables hash customer/order/product/seller join keys for local analysis, retain only the customer state needed for regional comparison, and remove customer/seller city and ZIP fields, review titles/comments/IDs, and the geolocation table. Reused review IDs do not remove orders: each order’s score is retained, and any multiple reviews for one order are averaged before statistical analysis. The SQLite database is generated locally and must not be added to the public repository. Published charts, spreadsheets, PDFs, and dashboard data contain aggregates only; state groups and category/segment combinations with fewer than 50 distinct customers are combined. No customer-level RFM rows or raw identifiers are published. The original source itself is public and the analysis has no independent identity data; these safeguards reduce disclosure risk but do not make the source anonymous.

## Scope and reproducibility notes

The shared performance window is **1 January 2017–31 August 2018**, 20 complete calendar months. September 2016 is an initial partial month, while the later September–October 2018 order tail is incomplete and excluded. Core sales KPIs use delivered orders and item price (GMV), excluding freight, taxes, discounts, and returns. Missing dates and product fields are not imputed. Run the notebooks in order after placing the source files in `data/raw/`.
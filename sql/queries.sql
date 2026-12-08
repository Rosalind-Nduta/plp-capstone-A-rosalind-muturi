-- 1. Monthly delivered GMV (item price only), with month-over-month change.
WITH monthly AS (
  SELECT strftime('%Y-%m', o.order_purchase_timestamp) AS month,
         SUM(i.price) AS gmv,
         COUNT(DISTINCT o.order_id) AS delivered_orders
  FROM orders AS o
  JOIN items AS i ON i.order_id = o.order_id
  WHERE o.order_status = 'delivered'
    AND o.order_purchase_timestamp >= '2017-01-01'
    AND o.order_purchase_timestamp < '2018-09-01'
  GROUP BY strftime('%Y-%m', o.order_purchase_timestamp)
)
SELECT month, ROUND(gmv, 2) AS gmv, delivered_orders,
       ROUND(100.0 * (gmv / NULLIF(LAG(gmv) OVER (ORDER BY month), 0) - 1), 1) AS mom_growth_pct
FROM monthly
ORDER BY month;

-- 2. Category sales through an order-item / product JOIN.
SELECT COALESCE(t.product_category_name_english, p.product_category_name, 'uncategorized') AS category,
       ROUND(SUM(i.price), 2) AS gmv,
       COUNT(DISTINCT i.order_id) AS delivered_orders
FROM orders AS o
JOIN items AS i ON i.order_id = o.order_id
JOIN products AS p ON p.product_id = i.product_id
LEFT JOIN translations AS t ON t.product_category_name = p.product_category_name
WHERE o.order_status = 'delivered'
  AND o.order_purchase_timestamp >= '2017-01-01'
  AND o.order_purchase_timestamp < '2018-09-01'
GROUP BY category
ORDER BY gmv DESC
LIMIT 15;

-- 3. Seller performance with GROUP BY and HAVING to exclude very small totals.
SELECT s.seller_state,
       ROUND(SUM(i.price), 2) AS gmv,
       COUNT(DISTINCT i.order_id) AS delivered_orders
FROM orders AS o
JOIN items AS i ON i.order_id = o.order_id
JOIN sellers AS s ON s.seller_id = i.seller_id
WHERE o.order_status = 'delivered'
  AND o.order_purchase_timestamp >= '2017-01-01'
  AND o.order_purchase_timestamp < '2018-09-01'
GROUP BY s.seller_state
HAVING SUM(i.price) >= 10000
ORDER BY gmv DESC;

-- 4. Payment mix across delivered orders. Payment value includes freight and split payments.
SELECT p.payment_type,
       COUNT(DISTINCT o.order_id) AS delivered_orders,
       ROUND(SUM(p.payment_value), 2) AS recorded_payment_value
FROM orders AS o
JOIN payments AS p ON p.order_id = o.order_id
WHERE o.order_status = 'delivered'
  AND o.order_purchase_timestamp >= '2017-01-01'
  AND o.order_purchase_timestamp < '2018-09-01'
GROUP BY p.payment_type
ORDER BY delivered_orders DESC;

-- 5. Delivery-time summary by state, with review score averaged once per order.
WITH review_by_order AS (
  SELECT order_id, AVG(review_score) AS review_score
  FROM reviews
  GROUP BY order_id
)
SELECT c.customer_state,
       COUNT(DISTINCT o.order_id) AS delivered_orders,
       ROUND(AVG(julianday(o.order_delivered_customer_date) - julianday(o.order_purchase_timestamp)), 1) AS avg_days_to_customer,
       ROUND(AVG(r.review_score), 2) AS avg_review_score
FROM orders AS o
JOIN customers AS c ON c.customer_row_key = o.customer_id
LEFT JOIN review_by_order AS r ON r.order_id = o.order_id
WHERE o.order_status = 'delivered'
  AND o.order_purchase_timestamp >= '2017-01-01'
  AND o.order_purchase_timestamp < '2018-09-01'
GROUP BY c.customer_state
ORDER BY delivered_orders DESC;

-- 6. Rank states by delivered GMV within each year using a window function.
WITH state_year AS (
  SELECT strftime('%Y', o.order_purchase_timestamp) AS year,
         c.customer_state,
         SUM(i.price) AS gmv
  FROM orders AS o
  JOIN customers AS c ON c.customer_row_key = o.customer_id
  JOIN items AS i ON i.order_id = o.order_id
  WHERE o.order_status = 'delivered'
    AND o.order_purchase_timestamp >= '2017-01-01'
    AND o.order_purchase_timestamp < '2018-09-01'
  GROUP BY year, c.customer_state
)
SELECT year, customer_state, ROUND(gmv, 2) AS gmv,
       RANK() OVER (PARTITION BY year ORDER BY gmv DESC) AS gmv_rank
FROM state_year
ORDER BY year, gmv_rank;

-- 7. Customer purchase frequency distribution, with one row per customer and an ordered window.
WITH customer_orders AS (
  SELECT c.customer_key, COUNT(DISTINCT o.order_id) AS order_count
  FROM orders AS o
  JOIN customers AS c ON c.customer_row_key = o.customer_id
  WHERE o.order_status = 'delivered'
    AND o.order_purchase_timestamp >= '2017-01-01'
    AND o.order_purchase_timestamp < '2018-09-01'
  GROUP BY c.customer_key
)
SELECT order_count, COUNT(*) AS customers,
       SUM(COUNT(*)) OVER (ORDER BY order_count ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cumulative_customers
FROM customer_orders
GROUP BY order_count
ORDER BY order_count;
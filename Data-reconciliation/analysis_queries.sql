USE novamart_etl_db;

-- 1. Total loaded orders and net sales
SELECT
    COUNT(*) AS total_orders,
    SUM(net_sales) AS total_net_sales
FROM sales;


-- 2. Daily net sales
SELECT
    order_date,
    COUNT(*) AS total_orders,
    SUM(net_sales) AS daily_net_sales
FROM sales
GROUP BY order_date
ORDER BY order_date;


-- 3. Sales by store and region
SELECT
    store_id,
    store_name,
    region,
    SUM(net_sales) AS total_sales
FROM sales
GROUP BY store_id, store_name, region
ORDER BY total_sales DESC;


-- 4. Sales by product category
SELECT
    category,
    SUM(net_sales) AS total_sales
FROM sales
GROUP BY category
ORDER BY total_sales DESC;


-- 5. Top five products by net sales
SELECT
    product_id,
    product_name,
    SUM(net_sales) AS total_sales
FROM sales
GROUP BY product_id, product_name
ORDER BY total_sales DESC
LIMIT 5;


-- 6. Missing or unmatched references
SELECT *
FROM sales
WHERE customer_id IS NULL
   OR product_id IS NULL
   OR store_id IS NULL
   OR COALESCE(customer_matched, 0) = 0
   OR COALESCE(product_matched, 0) = 0
   OR COALESCE(store_matched, 0) = 0;


-- 7. Duplicate order IDs
SELECT
    order_id,
    COUNT(*) AS duplicate_count
FROM sales
GROUP BY order_id
HAVING COUNT(*) > 1;


-- 8. Invalid quantities
SELECT *
FROM sales
WHERE quantity <= 0
   OR quantity IS NULL;


-- 9. Invalid net sales
SELECT *
FROM sales
WHERE net_sales < 0
   OR net_sales IS NULL;


-- 10. Revenue calculation verification
SELECT
    order_id,
    net_sales,
    (quantity * unit_price - discount)
        AS expected_net_sales
FROM sales
WHERE net_sales IS NULL
   OR quantity IS NULL
   OR unit_price IS NULL
   OR discount IS NULL
   OR ABS(net_sales -
    (quantity * unit_price - discount)) > 0.01;


-- 11. Post-load verification summary
SELECT
    COUNT(*) AS loaded_records,
    COUNT(DISTINCT order_id) AS unique_orders,
    COUNT(*) - COUNT(DISTINCT order_id)
        AS duplicate_orders,
    SUM(net_sales) AS loaded_net_sales
FROM sales;
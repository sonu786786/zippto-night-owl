-- Independent SQL Verification Checks for Step 1 (M1)
-- Runs against data/clean/zippto.db

-- 1. Raw table counts
SELECT 'raw_rows' AS check_name, COUNT(*) AS value FROM raw_orders
UNION ALL
SELECT 'raw_distinct_order_id', COUNT(DISTINCT order_id) FROM raw_orders
UNION ALL
SELECT 'raw_utc_rows', SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) FROM raw_orders
UNION ALL
SELECT 'raw_z_suffix_rows', SUM(CASE WHEN created_at LIKE '%Z' THEN 1 ELSE 0 END) FROM raw_orders
UNION ALL
SELECT 'raw_test_rows', SUM(CASE WHEN is_test = 'True' THEN 1 ELSE 0 END) FROM raw_orders
UNION ALL
SELECT 'clean_all_orders_non_test', COUNT(*) FROM orders_all_clean
UNION ALL
SELECT 'clean_delivered_16w', COUNT(*) FROM orders_delivered
UNION ALL
SELECT 'clean_delivered_dup_ids', COUNT(*) - COUNT(DISTINCT order_id) FROM orders_delivered
UNION ALL
SELECT 'clean_delivered_test_rows', SUM(CASE WHEN is_test = 1 THEN 1 ELSE 0 END) FROM orders_delivered
UNION ALL
SELECT 'clean_delivered_since_launch', SUM(CASE WHEN is_since_launch = 1 THEN 1 ELSE 0 END) FROM orders_delivered
UNION ALL
SELECT 'clean_delivered_night_since_launch', SUM(CASE WHEN is_since_launch = 1 AND is_night = 1 THEN 1 ELSE 0 END) FROM orders_delivered
UNION ALL
SELECT 'clean_delivered_day_since_launch', SUM(CASE WHEN is_since_launch = 1 AND is_night = 0 THEN 1 ELSE 0 END) FROM orders_delivered
UNION ALL
SELECT 'clean_refunds_linked', COUNT(*) FROM refunds_clean
UNION ALL
SELECT 'clean_refunds_matched_on_delivered', SUM(CASE WHEN is_refunded = 1 THEN 1 ELSE 0 END) FROM orders_delivered
UNION ALL
SELECT 'clean_distinct_cities', COUNT(DISTINCT city) FROM orders_delivered
UNION ALL
SELECT 'store_nights_total', COUNT(*) FROM store_nights_spine
UNION ALL
SELECT 'store_nights_zero_orders', SUM(CASE WHEN night_orders = 0 THEN 1 ELSE 0 END) FROM store_nights_spine;

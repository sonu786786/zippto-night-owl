-- ============================================================================
-- M3: THE 12 BUSINESS QUESTIONS (questions.md definitions)
-- Engine: SQLite (data/clean/zippto.db)
-- Definitions:
--   Night = orders placed [00:00, 04:00) IST (order_hour_ist IN (0,1,2,3))
--   Since launch = orders placed >= 2026-09-28 00:00:00 IST (Weeks 9-16)
--   Cleaned data = DELIVERED orders only, deduplicated, test removed, city fixed,
--                  timestamps in IST, refunds linked via parent_order_id (O0xxxxxx-R)
-- ============================================================================

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS delivered_orders_16w
FROM orders_delivered;

-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked.
SELECT
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refund_gmv,
    ROUND(SUM(gmv - refund_gmv), 2) AS net_gmv,
    RANK() OVER (ORDER BY SUM(gmv - refund_gmv) DESC) AS city_rank
FROM orders_delivered
WHERE is_since_launch = 1
GROUP BY city
ORDER BY city_rank;

-- Q3: Share of orders since launch that are night orders (%).
SELECT
    SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_share_pct
FROM orders_delivered
WHERE is_since_launch = 1;

-- Q4: Average order value (GMV) of night orders and of day orders since launch.
SELECT
    day_part,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_gmv,
    ROUND(AVG(gmv - refund_gmv), 2) AS aov_net_gmv
FROM orders_delivered
WHERE is_since_launch = 1
GROUP BY day_part
ORDER BY CASE WHEN day_part = 'night' THEN 1 ELSE 2 END;

-- Q5: On-time % (delivered within the promised minutes) for night and day orders since launch.
SELECT
    day_part,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders,
    COUNT(*) AS total_orders,
    ROUND(100.0 * SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) / COUNT(*), 2) AS on_time_pct
FROM orders_delivered
WHERE is_since_launch = 1
GROUP BY day_part
ORDER BY CASE WHEN day_part = 'night' THEN 1 ELSE 2 END;

-- Q6: Contribution margin per order for night and day orders since launch
--     (net revenue after discounts, minus rider, packaging and night store cost,
--      including store-nights with no orders).
WITH store_spine AS (
    SELECT
        s.store_id,
        d.order_date_ist,
        2300.0 AS night_store_cost
    FROM stores s
    CROSS JOIN (
        SELECT DISTINCT order_date_ist
        FROM orders_delivered
        WHERE is_since_launch = 1
    ) d
    WHERE s.night_enabled = 1
),
total_night_cost AS (
    SELECT SUM(night_store_cost) AS night_store_cost_total
    FROM store_spine
),
agg AS (
    SELECT
        day_part,
        COUNT(*) AS orders,
        SUM(0.22 * (gmv - discount) + delivery_fee) AS net_revenue,
        SUM(rider_cost_per_order) AS rider_cost,
        SUM(7.0) AS packaging_cost
    FROM orders_delivered
    WHERE is_since_launch = 1
    GROUP BY day_part
)
SELECT
    a.day_part,
    a.orders,
    ROUND(a.net_revenue / a.orders, 2) AS net_rev_per_order,
    ROUND(a.rider_cost / a.orders, 2) AS rider_per_order,
    ROUND(a.packaging_cost / a.orders, 2) AS packaging_per_order,
    ROUND(CASE WHEN a.day_part = 'night' THEN t.night_store_cost_total ELSE 0.0 END / a.orders, 2) AS night_store_per_order,
    ROUND(
        (a.net_revenue - a.rider_cost - a.packaging_cost
         - CASE WHEN a.day_part = 'night' THEN t.night_store_cost_total ELSE 0.0 END) / a.orders,
        2
    ) AS cm_per_order
FROM agg a
CROSS JOIN total_night_cost t
ORDER BY CASE WHEN a.day_part = 'night' THEN 1 ELSE 2 END;

-- Q7: Which city has the most negative contribution margin per night order?
WITH city_night_cost AS (
    SELECT
        s.city,
        COUNT(*) * 2300.0 AS total_night_store_cost,
        COUNT(*) AS store_nights
    FROM stores s
    CROSS JOIN (
        SELECT DISTINCT order_date_ist
        FROM orders_delivered
        WHERE is_since_launch = 1
    ) d
    WHERE s.night_enabled = 1
    GROUP BY s.city
),
city_orders AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(0.22 * (gmv - discount) + delivery_fee) AS net_revenue,
        SUM(rider_cost_per_order) AS rider_cost,
        SUM(7.0) AS packaging_cost
    FROM orders_delivered
    WHERE is_since_launch = 1 AND is_night = 1
    GROUP BY city
)
SELECT
    o.city,
    o.night_orders,
    c.store_nights,
    ROUND(c.total_night_store_cost, 2) AS total_night_store_cost,
    ROUND((o.net_revenue - o.rider_cost - o.packaging_cost) / o.night_orders, 2) AS variable_cm_per_order,
    ROUND(c.total_night_store_cost / o.night_orders, 2) AS store_cost_per_order,
    ROUND((o.net_revenue - o.rider_cost - o.packaging_cost - c.total_night_store_cost) / o.night_orders, 2) AS cm_per_night_order,
    ROUND(o.net_revenue - o.rider_cost - o.packaging_cost - c.total_night_store_cost, 2) AS total_night_cm
FROM city_orders o
JOIN city_night_cost c ON o.city = c.city
ORDER BY cm_per_night_order ASC;

-- Q8: Night repeat rate: of customers with >=1 night order since launch, what % placed 2 or more?
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders_delivered
    WHERE is_since_launch = 1 AND is_night = 1
    GROUP BY customer_id
)
SELECT
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    COUNT(*) AS total_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
SELECT
    day_part,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct,
    ROUND(100.0 * SUM(CASE WHEN is_refunded = 1 THEN 1 ELSE 0 END) / COUNT(*), 2) AS refund_order_share_pct
FROM orders_delivered
WHERE is_since_launch = 1
GROUP BY day_part
ORDER BY CASE WHEN day_part = 'night' THEN 1 ELSE 2 END;

-- Q10: How many duplicate order rows did you remove?
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM raw_orders;

-- Q11: How many raw rows have timestamps stamped in UTC?
SELECT
    SUM(CASE WHEN source_system = 'legacy_pos' OR created_at LIKE '%Z' THEN 1 ELSE 0 END) AS raw_utc_rows,
    COUNT(*) AS total_raw_rows,
    ROUND(100.0 * SUM(CASE WHEN source_system = 'legacy_pos' OR created_at LIKE '%Z' THEN 1 ELSE 0 END) / COUNT(*), 2) AS utc_share_pct
FROM raw_orders;

-- Q12: Experiment: night orders per assigned user in free_delivery vs control since launch, and % lift.
WITH grp AS (
    SELECT
        e.experiment_group,
        COUNT(DISTINCT e.customer_id) AS assigned_users,
        COUNT(o.order_id) AS night_orders
    FROM experiment_assignment e
    LEFT JOIN orders_delivered o
        ON e.customer_id = o.customer_id
       AND o.is_since_launch = 1
       AND o.is_night = 1
    GROUP BY e.experiment_group
)
SELECT
    g.experiment_group,
    g.assigned_users,
    g.night_orders,
    ROUND(1.0 * g.night_orders / g.assigned_users, 6) AS night_orders_per_assigned_user,
    ROUND(
        100.0 * (
            (1.0 * g.night_orders / g.assigned_users)
            - (SELECT 1.0 * night_orders / assigned_users FROM grp WHERE experiment_group = 'control')
        ) / (SELECT 1.0 * night_orders / assigned_users FROM grp WHERE experiment_group = 'control'),
        2
    ) AS pct_lift_vs_control
FROM grp g
ORDER BY CASE WHEN g.experiment_group = 'free_delivery' THEN 1 ELSE 2 END;

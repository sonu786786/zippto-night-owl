-- ============================================================================
-- M2: UNIT ECONOMICS & CONTRIBUTION MARGIN WATERFALL (Since Launch: >= 2026-09-28 IST)
-- Engine: SQLite (data/clean/zippto.db)
-- Formula (cost_sheet.json):
--   net_revenue    = 0.22 * (gmv - discount) + delivery_fee
--   variable_cm    = net_revenue - rider_cost_per_order - 7.0 (packaging)
--   night_store_cost = 2300.0 per night-enabled store per night since launch
--                      (built from store_nights_spine, INCLUDING 0-order nights!)
-- ============================================================================

-- [1] Overall Day vs Night Waterfall (Since Launch)
WITH store_cost_total AS (
    SELECT SUM(night_store_cost) AS total_night_store_cost,
           COUNT(*) AS total_store_nights,
           SUM(CASE WHEN night_orders = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights
    FROM store_nights_spine
),
order_agg AS (
    SELECT
        day_part,
        COUNT(*) AS orders,
        SUM(gmv) AS total_gmv,
        SUM(discount) AS total_discount,
        SUM(delivery_fee) AS total_delivery_fee,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost_per_order) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(refund_gmv) AS total_refund_gmv
    FROM orders_delivered
    WHERE is_since_launch = 1
    GROUP BY day_part
)
SELECT
    o.day_part,
    o.orders,
    ROUND(o.total_gmv / o.orders, 2) AS aov_gmv,
    ROUND(o.total_discount / o.orders, 2) AS discount_per_order,
    ROUND(o.total_delivery_fee / o.orders, 2) AS delivery_fee_per_order,
    ROUND(o.total_net_revenue / o.orders, 2) AS net_rev_per_order,
    ROUND(o.total_rider_cost / o.orders, 2) AS rider_cost_per_order,
    ROUND(o.total_packaging_cost / o.orders, 2) AS packaging_per_order,
    ROUND(CASE WHEN o.day_part = 'night' THEN s.total_night_store_cost ELSE 0.0 END / o.orders, 2) AS night_store_cost_per_order,
    ROUND(
        (o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost
         - CASE WHEN o.day_part = 'night' THEN s.total_night_store_cost ELSE 0.0 END) / o.orders,
        2
    ) AS cm_per_order,
    ROUND(
        o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost
        - CASE WHEN o.day_part = 'night' THEN s.total_night_store_cost ELSE 0.0 END,
        2
    ) AS total_cm_inr,
    ROUND(
        (o.total_net_revenue - o.total_rider_cost - o.total_packaging_cost
         - CASE WHEN o.day_part = 'night' THEN s.total_night_store_cost ELSE 0.0 END)
        / NULLIF(o.total_gmv, 0) * 100.0,
        2
    ) AS cm_pct_of_gmv
FROM order_agg o
CROSS JOIN store_cost_total s
ORDER BY CASE WHEN o.day_part = 'night' THEN 1 ELSE 2 END;

-- [2] Waterfall by Hour Band (Since Launch)
WITH store_cost_total AS (
    SELECT SUM(night_store_cost) AS total_night_store_cost FROM store_nights_spine
),
hb AS (
    SELECT
        hour_band,
        COUNT(*) AS orders,
        SUM(gmv) AS total_gmv,
        SUM(discount) AS total_discount,
        SUM(delivery_fee) AS total_delivery_fee,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost_per_order) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(refund_gmv) AS total_refund_gmv
    FROM orders_delivered
    WHERE is_since_launch = 1
    GROUP BY hour_band
)
SELECT
    hb.hour_band,
    hb.orders,
    ROUND(hb.total_gmv / hb.orders, 2) AS aov_gmv,
    ROUND(hb.total_discount / hb.orders, 2) AS disc_po,
    ROUND(hb.total_delivery_fee / hb.orders, 2) AS fee_po,
    ROUND(hb.total_net_revenue / hb.orders, 2) AS net_rev_po,
    ROUND(hb.total_rider_cost / hb.orders, 2) AS rider_po,
    ROUND(hb.total_packaging_cost / hb.orders, 2) AS pkg_po,
    ROUND(CASE WHEN hb.hour_band = '00-04 Night' THEN s.total_night_store_cost ELSE 0.0 END / hb.orders, 2) AS store_po,
    ROUND(
        (hb.total_net_revenue - hb.total_rider_cost - hb.total_packaging_cost
         - CASE WHEN hb.hour_band = '00-04 Night' THEN s.total_night_store_cost ELSE 0.0 END) / hb.orders,
        2
    ) AS cm_per_order,
    ROUND(
        hb.total_net_revenue - hb.total_rider_cost - hb.total_packaging_cost
        - CASE WHEN hb.hour_band = '00-04 Night' THEN s.total_night_store_cost ELSE 0.0 END,
        2
    ) AS total_cm_inr
FROM hb
CROSS JOIN store_cost_total s
ORDER BY hb.hour_band;

-- [3] Waterfall by City x Day/Night (Since Launch) + Break-Even Orders/Store-Night
WITH city_store_cost AS (
    SELECT city,
           COUNT(*) AS store_nights,
           SUM(night_store_cost) AS total_night_store_cost
    FROM store_nights_spine
    GROUP BY city
),
cd AS (
    SELECT
        city,
        day_part,
        COUNT(*) AS orders,
        SUM(gmv) AS total_gmv,
        SUM(discount) AS total_discount,
        SUM(delivery_fee) AS total_delivery_fee,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost_per_order) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(refund_gmv) AS total_refund_gmv
    FROM orders_delivered
    WHERE is_since_launch = 1
    GROUP BY city, day_part
)
SELECT
    cd.city,
    cd.day_part,
    cd.orders,
    ROUND(cd.total_gmv / cd.orders, 2) AS aov_gmv,
    ROUND(cd.total_discount / cd.orders, 2) AS disc_po,
    ROUND(cd.total_delivery_fee / cd.orders, 2) AS fee_po,
    ROUND(cd.total_net_revenue / cd.orders, 2) AS net_rev_po,
    ROUND(cd.total_rider_cost / cd.orders, 2) AS rider_po,
    ROUND(cd.total_packaging_cost / cd.orders, 2) AS pkg_po,
    ROUND((cd.total_net_revenue - cd.total_rider_cost - cd.total_packaging_cost) / cd.orders, 2) AS variable_cm_po,
    ROUND(CASE WHEN cd.day_part = 'night' THEN csc.total_night_store_cost ELSE 0.0 END / cd.orders, 2) AS store_po,
    ROUND(
        (cd.total_net_revenue - cd.total_rider_cost - cd.total_packaging_cost
         - CASE WHEN cd.day_part = 'night' THEN csc.total_night_store_cost ELSE 0.0 END) / cd.orders,
        2
    ) AS cm_per_order,
    ROUND(
        cd.total_net_revenue - cd.total_rider_cost - cd.total_packaging_cost
        - CASE WHEN cd.day_part = 'night' THEN csc.total_night_store_cost ELSE 0.0 END,
        2
    ) AS total_cm_inr,
    CASE WHEN cd.day_part = 'night' THEN ROUND(CAST(cd.orders AS REAL) / csc.store_nights, 2) ELSE NULL END AS orders_per_store_night,
    CASE WHEN cd.day_part = 'night' AND (cd.total_net_revenue - cd.total_rider_cost - cd.total_packaging_cost) > 0
         THEN ROUND(2300.0 / ((cd.total_net_revenue - cd.total_rider_cost - cd.total_packaging_cost) / cd.orders), 1)
         ELSE NULL END AS breakeven_orders_per_store_night
FROM cd
JOIN city_store_cost csc ON cd.city = csc.city
ORDER BY cd.day_part DESC, cm_per_order ASC;

-- [4] Night Unit Economics Weekly Trend (Weeks 9-16)
WITH wk_store_cost AS (
    SELECT week_num,
           COUNT(*) AS store_nights,
           SUM(night_store_cost) AS total_night_store_cost
    FROM store_nights_spine
    GROUP BY week_num
),
wk_orders AS (
    SELECT
        week_num,
        COUNT(*) AS orders,
        SUM(gmv) AS total_gmv,
        SUM(discount) AS total_discount,
        SUM(delivery_fee) AS total_delivery_fee,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost_per_order) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(refund_gmv) AS total_refund_gmv
    FROM orders_delivered
    WHERE is_since_launch = 1 AND is_night = 1
    GROUP BY week_num
)
SELECT
    w.week_num,
    w.orders,
    ROUND(CAST(w.orders AS REAL) / sc.store_nights, 2) AS orders_per_store_night,
    ROUND(w.total_gmv / w.orders, 2) AS aov_gmv,
    ROUND(w.total_delivery_fee / w.orders, 2) AS fee_po,
    ROUND((w.total_net_revenue - w.total_rider_cost - w.total_packaging_cost) / w.orders, 2) AS variable_cm_po,
    ROUND(sc.total_night_store_cost / w.orders, 2) AS store_po,
    ROUND((w.total_net_revenue - w.total_rider_cost - w.total_packaging_cost - sc.total_night_store_cost) / w.orders, 2) AS cm_per_order,
    ROUND(w.total_net_revenue - w.total_rider_cost - w.total_packaging_cost - sc.total_night_store_cost, 2) AS total_cm_inr
FROM wk_orders w
JOIN wk_store_cost sc ON w.week_num = sc.week_num
ORDER BY w.week_num;

-- [5] Night Unit Economics by Experiment Group (diagnostic, allocating store cost pro-rata per order)
WITH store_cost_total AS (
    SELECT SUM(night_store_cost) AS total_night_store_cost FROM store_nights_spine
),
tot_n AS (
    SELECT COUNT(*) AS all_night_orders FROM orders_delivered WHERE is_since_launch = 1 AND is_night = 1
)
SELECT
    o.experiment_group,
    COUNT(*) AS orders,
    ROUND(AVG(o.gmv), 2) AS aov_gmv,
    ROUND(AVG(o.discount), 2) AS disc_po,
    ROUND(AVG(o.delivery_fee), 2) AS fee_po,
    ROUND(AVG(o.net_revenue), 2) AS net_rev_po,
    ROUND(AVG(o.rider_cost_per_order), 2) AS rider_po,
    ROUND(AVG(o.packaging_cost), 2) AS pkg_po,
    ROUND(AVG(o.variable_cm), 2) AS variable_cm_po,
    ROUND(MAX(s.total_night_store_cost) / MAX(t.all_night_orders), 2) AS avg_store_po_alloc,
    ROUND(AVG(o.variable_cm) - (MAX(s.total_night_store_cost) / MAX(t.all_night_orders)), 2) AS cm_po_with_avg_store_alloc,
    ROUND(SUM(o.refund_gmv) / SUM(o.gmv) * 100.0, 2) AS refund_rate_pct,
    ROUND(AVG(o.is_on_time) * 100.0, 2) AS on_time_pct
FROM orders_delivered o
CROSS JOIN store_cost_total s
CROSS JOIN tot_n t
WHERE o.is_since_launch = 1 AND o.is_night = 1
GROUP BY o.experiment_group
ORDER BY o.experiment_group;

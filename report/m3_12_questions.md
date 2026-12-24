# M3 — The 12 Business Questions (Answer Table & SQL)

**Definitions applied (per `questions.md`):**
- **Night:** orders placed `[00:00, 04:00) IST` (`order_hour_ist IN (0,1,2,3)`). Everything else is **day**.
- **Since launch:** orders placed `>= 2026-09-28 00:00:00 IST` (Weeks 9–16, 56 nights).
- **Cleaned data:** `DELIVERED` orders only (`orders_delivered` table in `data/clean/zippto.db`), deduplicated on `order_id` after city & UTC→IST normalization, test orders removed, refunds linked via `parent_order_id` (`O0xxxxxx-R`).
- **Full executable SQL:** [03_12_questions.sql](../sql/03_12_questions.sql) · **Cross-verified with pandas:** [04_run_step2_step3.py](../src/04_run_step2_step3.py) (0 discrepancies).

---

## Answer Summary Table

| # | Business Question | Answer | Key Nuance / Context |
|---:|---|---|---|
| **1** | Delivered orders after cleaning (all 16 weeks) | **316,981** | 143,255 pre-launch (W1–W8) + 173,726 since launch (W9–W16) |
| **2** | Net GMV (GMV − refunds) by city since launch, ranked | **1. Bengaluru:** ₹32,123,771.74<br>**2. Mumbai:** ₹29,164,027.49<br>**3. Gurugram:** ₹17,017,372.66<br>**4. Hyderabad:** ₹16,815,852.52 | Total net GMV since launch: ₹95,121,024.41 (gross ₹97,003,805.44 − refunds ₹1,882,781.03) |
| **3** | Share of orders since launch that are night orders (%) | **16.89%** (`16.8904%`) | `29,343` night / `173,726` total delivered since launch |
| **4** | Average order value (GMV) of night and day orders since launch | **Night:** ₹475.08<br>**Day:** ₹575.30 | Night AOV is ₹100.22 (-17.4%) lower than Day. *(Net of refunds: Night ₹462.16, Day ₹564.89)* |
| **5** | On-time % (delivered ≤ promised minutes) since launch | **Night:** **80.31%** (`23,566 / 29,343`)<br>**Day:** **66.58%** (`96,136 / 144,383`) | Driven by SLA gap: Night promise is **15 min** (avg `12.51` min); Day promise is **10 min** (avg `9.12` min) |
| **6** | Contribution margin per order since launch (incl. 0-order store-nights) | **Night:** **-₹21.52 / order**<br>**Day:** **+₹97.17 / order** | Total fixed store cost: `16 × 56 × ₹2,300 = ₹20,60,800` (`₹70.23/night order`). *(0 zero-order store-nights)* |
| **7** | City with most negative contribution margin per night order | **Hyderabad (`-₹52.14 / night order`)** | Full ranking: Hyderabad `-₹52.14`, Gurugram `-₹50.65`, Mumbai `-₹9.41`, Bengaluru `-₹1.77`. *(Largest total INR loss is Gurugram: `-₹2,65,379.95`)* |
| **8** | Night repeat rate (% with ≥2 night orders since launch) | **85.72%** | `7,687` repeat customers / `8,968` total night customers |
| **9** | Refund rate (refunded GMV as % of GMV) since launch | **Night:** **2.72%** (`₹3,78,998.28 / ₹1,39,40,154.26`)<br>**Day:** **1.81%** (`₹15,03,782.75 / ₹8,30,63,651.18`) | Refunds joined via `parent_order_id` (not refund's +6h timestamp). *% of orders refunded: Night `4.62%`, Day `2.99%`* |
| **10** | Duplicate order rows removed | **3,702** | `340,249` raw − `336,547` unique `order_id`s. *(Naive full-row dedupe misses 2,569 due to pre-clean city/UTC diffs)* |
| **11** | Raw rows with timestamps stamped in UTC | **102,224** (`30.04%` of raw rows) | Exact 1:1 match between `source_system = 'legacy_pos'` and trailing `'Z'` |
| **12** | Experiment: night orders per assigned user & % lift since launch | **free_delivery:** **0.7467** (`15,754 / 21,098`)<br>**control:** **0.6501** (`13,589 / 20,902`)<br>**Lift:** **+14.85%** | Denominator is **all assigned users** (`42,000` total), not just ordering users |

---

## Exact SQL Queries Producing Each Answer

### Q1 — Delivered orders after cleaning (all 16 weeks)
```sql
SELECT COUNT(*) AS delivered_orders_16w
FROM orders_delivered;
```
**Result:** `316981`

### Q2 — Net GMV by city since launch, ranked
```sql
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
```
**Result:** Bengaluru `32123771.74` (#1), Mumbai `29164027.49` (#2), Gurugram `17017372.66` (#3), Hyderabad `16815852.52` (#4)

### Q3 — Share of orders since launch that are night orders (%)
```sql
SELECT
    SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_share_pct
FROM orders_delivered
WHERE is_since_launch = 1;
```
**Result:** `29343 / 173726 = 16.8904%`

### Q4 — Average order value (GMV) of night and day orders since launch
```sql
SELECT
    day_part,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_gmv,
    ROUND(AVG(gmv - refund_gmv), 2) AS aov_net_gmv
FROM orders_delivered
WHERE is_since_launch = 1
GROUP BY day_part
ORDER BY CASE WHEN day_part = 'night' THEN 1 ELSE 2 END;
```
**Result:** Night `475.08`, Day `575.30`

### Q5 — On-time % for night and day orders since launch
```sql
SELECT
    day_part,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders,
    COUNT(*) AS total_orders,
    ROUND(100.0 * SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) / COUNT(*), 2) AS on_time_pct
FROM orders_delivered
WHERE is_since_launch = 1
GROUP BY day_part
ORDER BY CASE WHEN day_part = 'night' THEN 1 ELSE 2 END;
```
**Result:** Night `80.31%`, Day `66.58%`

### Q6 — Contribution margin per order for night and day orders since launch
```sql
WITH store_spine AS (
    SELECT s.store_id, d.order_date_ist, 2300.0 AS night_store_cost
    FROM stores s
    CROSS JOIN (
        SELECT DISTINCT order_date_ist
        FROM orders_delivered
        WHERE is_since_launch = 1
    ) d
    WHERE s.night_enabled = 1
),
total_night_cost AS (
    SELECT SUM(night_store_cost) AS night_store_cost_total FROM store_spine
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
```
**Result:** Night `-21.52`, Day `97.17`

### Q7 — City with most negative contribution margin per night order
```sql
WITH city_night_cost AS (
    SELECT s.city, COUNT(*) * 2300.0 AS total_night_store_cost, COUNT(*) AS store_nights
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
```
**Result:** Hyderabad `-52.14` (most negative per order), Gurugram `-50.65`, Mumbai `-9.41`, Bengaluru `-1.77`

### Q8 — Night repeat rate since launch
```sql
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
```
**Result:** `7687 / 8968 = 85.72%`

### Q9 — Refund rate (refunded GMV % of GMV) since launch
```sql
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
```
**Result:** Night `2.72%`, Day `1.81%`

### Q10 — Duplicate order rows removed
```sql
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM raw_orders;
```
**Result:** `3702`

### Q11 — Raw rows with timestamps stamped in UTC
```sql
SELECT
    SUM(CASE WHEN source_system = 'legacy_pos' OR created_at LIKE '%Z' THEN 1 ELSE 0 END) AS raw_utc_rows,
    COUNT(*) AS total_raw_rows,
    ROUND(100.0 * SUM(CASE WHEN source_system = 'legacy_pos' OR created_at LIKE '%Z' THEN 1 ELSE 0 END) / COUNT(*), 2) AS utc_share_pct
FROM raw_orders;
```
**Result:** `102224` (`30.04%`)

### Q12 — Experiment night orders per assigned user & % lift
```sql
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
```
**Result:** `free_delivery` `0.746706`, `control` `0.650129`, **lift `+14.85%`**

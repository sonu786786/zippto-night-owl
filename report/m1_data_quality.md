# M1 — Data Quality Audit & Cleaning Summary

**Dataset:** Zippto Night Owl v1.1 (`orders.csv` + 4 dimension tables + 2 cost files)  
**Pipeline:** [03_clean_pipeline.py](../src/03_clean_pipeline.py) → clean Parquet files + SQLite DB (`data/clean/zippto.db`)  
**Verification SQL:** [01_verify_m1.sql](../sql/01_verify_m1.sql)

---

## 1. Raw → Clean Row Reconciliation

| Step | Action | Rows Removed / Split | Remaining Rows | Notes |
|---|---|---:|---:|---|
| 0 | Raw `orders.csv` | — | **340,249** | 321,328 `DELIVERED`, 10,128 `REFUNDED`, 8,793 `CANCELLED` |
| 1 | Standardize `city` (13 → 4) & convert UTC → IST | 0 | 340,249 | Done *before* deduplication so dup pairs match identically |
| 2 | Deduplicate on `order_id` | **-3,702** | 336,547 | 3,477 `DELIVERED`, 123 `REFUNDED`, 102 `CANCELLED` (naive exact-row dups: 1,133) |
| 3 | Remove test orders (`is_test = True`) | **-900** | 335,647 | 870 `DELIVERED`, 30 `CANCELLED`, 0 `REFUNDED` (all `customer_id = 'C_TEST_QA'`) |
| 4 | Split `REFUNDED` negative rows & link via `parent_order_id` | **-10,005** | 325,642 | 100% matched to a `DELIVERED` order via `O0xxxxxx-R` → `O0xxxxxx` |
| 5 | Separate `CANCELLED` orders (retained in `orders_all_clean`) | **-8,661** | **316,981** | Final clean `DELIVERED` orders across all 16 weeks |

### Split of Clean Delivered Orders (316,981)
- **Pre-launch (Weeks 1–8, `2026-08-03` to `2026-09-27` IST):** `143,255` (all day orders; 0 night orders)
- **Since launch (Weeks 9–16, `2026-09-28` to `2026-11-22` IST):** `173,726`
  - **Night (`00:00–04:00 IST`):** `29,343` (100% from `night_enabled = True` stores)
  - **Day (all other hours IST):** `144,383`

---

## 2. Every Data Quality Issue Found, Impact & Fix

| # | Issue | Rows Affected (Raw) | Root Cause / Subtlety | Fix Applied | Before → After |
|---|---|---:|---|---|---|
| 1 | **Duplicate order rows** | **3,702** duplicate rows removed (`7,404` total rows in pairs) | Messy city spellings & UTC formatting were applied *independently per row*, so naive full-row `drop_duplicates()` only catches **1,133** duplicates and silently leaves **2,569** duplicates behind! | Normalized `city` and converted `created_at` to IST first, verified **0 conflicting business fields** across all 3,702 pairs, then deduplicated on `order_id` (preferring `app` over `legacy_pos`). | `340,249` rows → `336,547` unique `order_id`s (Q10: **3,702** duplicate rows removed) |
| 2 | **Mixed UTC & IST timestamps** | **102,224** raw rows in UTC (`238,025` in IST) | `source_system = 'legacy_pos'` is 100% identical to ISO timestamps ending in `Z` (UTC). `source_system = 'app'` is naive IST. | Converted `legacy_pos` rows from UTC to `Asia/Kolkata` (`+05:30`), leaving `app` rows as IST. **No double-shifting.** | Forgetting UTC→IST misclassifies **12,071** post-launch delivered orders (`8,769` true night → day, `3,302` true day → night), understating night volume as `23,876` instead of **`29,343`** (Q11: **102,224** raw UTC rows) |
| 3 | **Inconsistent city spellings** | **102,359** raw rows non-canonical | 13 raw strings (lowercase, trailing whitespace, legacy names, abbreviations): `Bombay`, `mumbai`, `bengaluru `, `Bangalore`, `BLR`, `Gurgaon`, `gurugram`, `hyderabad `, `Hyd`. | `strip().lower()` + explicit dictionary map to canonical 4 cities. Verified **0 mismatches** against `stores.csv`, `riders.csv`, and `customers.csv`. | `13` raw city strings → `4` canonical cities (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`) |
| 4 | **Refunds as separate negative rows** | **10,128** raw rows (**10,005** deduped) | Every refund has negative `gmv`, `order_id` ending in `-R` (`O0xxxxxx-R`), and is stamped **exactly 360 minutes (6 hours)** after the parent order. Classifying refunds by their *own* timestamp wrongly creates `1,461` pre-launch "night" refunds and `1,251` non-night-store "night" refunds. `9,939` are partial (20%–99% of GMV, median 60%) and `66` are full (100%). | Split `REFUNDED` rows out, stripped `-R` to join via `parent_order_id`, and inherited the parent order's `created_at_ist`, `is_night`, `is_since_launch`, and `city`. Zero orphan refunds; zero refunds exceed GMV. | Negative GMV rows separated → `10,005` clean refund links totaling **₹3,374,553.45** |
| 5 | **Test orders** | **917** raw rows (**900** deduped: `870` delivered, `30` cancelled) | Exact 1:1 match between `is_test = True`, `customer_id = 'C_TEST_QA'`, `order_id` prefix `'T0'`, and all unknown `customer_id` rows not in `customers.csv` / `experiment_assignment.csv`. | Filtered out `is_test = True` after deduplication. | `917` test rows → **0** test rows in clean tables |
| 6 | **Non-delivered (`CANCELLED`) orders** | **8,793** raw rows (**8,661** deduped non-test) | `delivered_minutes` is blank for all `CANCELLED` (`8,793`) and `REFUNDED` (`10,128`) rows (`18,921` blanks total). | Kept `CANCELLED` in `orders_all_clean` for cancellation-rate checks; filtered to `status = 'DELIVERED'` for Q1–Q12 and delivered-order KPIs. | `18,921` blank `delivered_minutes` → **0** blanks in `orders_delivered` |

---

## 3. Clean City Breakdown (Raw 13 Strings → 4 Canonical Cities)

| Canonical City | Raw Variant Spellings (Raw Rows) | Raw Total | Clean Delivered (16w) |
|---|---|---:|---:|
| **Bengaluru** | `Bengaluru` (80,300), `bengaluru ` (11,624), `Bangalore` (11,578), `BLR` (11,501) | 115,003 | **107,135** |
| **Mumbai** | `Mumbai` (72,839), `Bombay` (15,687), `mumbai` (15,577) | 104,103 | **97,030** |
| **Gurugram** | `Gurugram` (42,640), `Gurgaon` (9,228), `gurugram` (9,088) | 60,956 | **56,772** |
| **Hyderabad** | `Hyderabad` (42,111), `hyderabad ` (9,041), `Hyd` (9,035) | 60,187 | **56,044** |
| **Total** | **13 raw strings** | **340,249** | **316,981** |

---

## 4. Dimension & Integrity Checks (All Passed)

- `stores.csv`: 28 stores (7/city), **16 night-enabled** (4/city), 0 duplicates, 0 nulls.
- `riders.csv`: 240 riders (60/city), 0 duplicates, 0 nulls.
- `customers.csv`: 42,000 customers, 0 duplicates, 0 nulls; signup dates `2025-06-30` to `2026-08-03`.
- `experiment_assignment.csv`: 42,000 rows (`free_delivery`: `21,098`, `control`: `20,902`), 100% 1:1 with `customers.csv`, all assigned `2026-09-28`.
- **Treatment compliance check (night orders since launch):** `control` paid `₹25.0` on **13,589 / 13,589** orders (100%); `free_delivery` paid `₹0.0` on **15,754 / 15,754** orders (100%).
- **Store-night spine:** 16 night-enabled stores × 56 nights (`2026-09-28` to `2026-11-22`) = **896 store-nights**. Minimum orders on any store-night: Bengaluru `24`, Mumbai `21`, Hyderabad `12`, Gurugram `10` (`0` zero-order store-nights — spine retained for guaranteed completeness in Step 2 SQL).
- **Date range (clean delivered):** `2026-08-03 06:00:31` to `2026-11-22 23:59:33` IST (exact 16 weeks). No orders occur at `04:00:00` exactly.
- **Price/discount/promo invariants:** `0` negative discounts, `0` `discount > gmv`, `0` unmatched promo codes (`SAVE15`: `51,673`, `NIGHT15`: `5,317`, none: `259,991`).

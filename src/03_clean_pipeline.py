"""Step 1 (M1): Reproducible Raw -> Clean Data Pipeline for Zippto Night Owl.

Outputs (never modifies raw CSV/JSON files):
  - data/clean/orders_all_clean.parquet     (all deduplicated non-test orders: DELIVERED + CANCELLED, with refunds joined)
  - data/clean/orders_delivered.parquet     (canonical delivered orders table for analysis & Q1-Q12)
  - data/clean/refunds_clean.parquet        (deduplicated refund rows linked via parent_order_id)
  - data/clean/store_nights_spine.parquet   (all night-enabled stores x nights since launch, incl. 0-order nights)
  - data/clean/customers.parquet
  - data/clean/stores.parquet
  - data/clean/riders.parquet
  - data/clean/experiment_assignment.parquet
  - data/clean/zippto.db                    (SQLite DB with raw_orders + all clean tables for reproducible SQL)
  - data/clean/m1_audit_summary.json        (exact before/after counts for M1 report)
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "clean"
OUT_DIR.mkdir(parents=True, exist_ok=True)

LAUNCH_TS = pd.Timestamp("2026-09-28 00:00:00")

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}


def assign_hour_band(hour: pd.Series) -> pd.Series:
    return np.select(
        [
            hour.between(0, 3),
            hour.between(4, 5),
            hour.between(6, 11),
            hour.between(12, 17),
            hour.between(18, 21),
            hour.between(22, 23),
        ],
        [
            "00-04 Night",
            "04-06 Early AM",
            "06-12 Morning",
            "12-18 Afternoon",
            "18-22 Evening",
            "22-24 Late Eve",
        ],
        default="Unknown",
    )


def main() -> None:
    print("=" * 80)
    print("STEP 1 (M1) — ZIPPTO NIGHT OWL CLEANING PIPELINE")
    print("=" * 80)

    # 1. Load cost metadata & dimensions
    cost_sheet = json.loads((ROOT / "cost_sheet.json").read_text(encoding="utf-8"))
    cost_rider = pd.read_csv(ROOT / "cost_rider_by_hour.csv")
    stores = pd.read_csv(ROOT / "stores.csv")
    riders = pd.read_csv(ROOT / "riders.csv")
    customers = pd.read_csv(ROOT / "customers.csv")
    exp = pd.read_csv(ROOT / "experiment_assignment.csv")

    # 2. Load raw orders strictly as strings so nothing is silently coerced
    raw = pd.read_csv(ROOT / "orders.csv", dtype=str, keep_default_na=False)
    n_raw = len(raw)
    print(f"Loaded raw orders.csv: {n_raw:,} rows")

    # 3. Record RAW metrics BEFORE any filtering or deduplication
    raw_is_utc = (raw["source_system"] == "legacy_pos") | raw["created_at"].str.endswith("Z")
    assert (raw["source_system"] == "legacy_pos").equals(raw["created_at"].str.endswith("Z")), (
        "Mismatch between source_system='legacy_pos' and trailing 'Z'!"
    )
    n_raw_utc = int(raw_is_utc.sum())
    n_raw_ist = int((~raw_is_utc).sum())

    canonical_cities = {"Bengaluru", "Mumbai", "Gurugram", "Hyderabad"}
    raw_city_non_canonical = int((~raw["city"].isin(canonical_cities)).sum())
    raw_city_breakdown = raw["city"].value_counts().to_dict()

    n_exact_full_row_dups = int(raw.duplicated(keep="first").sum())
    n_raw_test_rows = int((raw["is_test"] == "True").sum())
    raw_status_counts = raw["status"].value_counts().to_dict()

    # 4. Standardize city (trim + lowercase -> map)
    df = raw.copy()
    df["city_clean"] = df["city"].str.strip().str.lower().map(CITY_MAP)
    assert df["city_clean"].isna().sum() == 0, "Found unmapped city values!"

    # 5. Convert timestamps to IST (naive local IST wall-clock)
    df["is_utc_raw"] = raw_is_utc
    ts_utc = pd.to_datetime(df.loc[raw_is_utc, "created_at"], utc=True)
    ts_ist_converted = ts_utc.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    ts_ist_native = pd.to_datetime(df.loc[~raw_is_utc, "created_at"])

    df["created_at_ist"] = pd.NaT
    df.loc[raw_is_utc, "created_at_ist"] = ts_ist_converted
    df.loc[~raw_is_utc, "created_at_ist"] = ts_ist_native
    assert df["created_at_ist"].isna().sum() == 0, "Found unparsed timestamps!"

    # Also compute naive timestamp (ignoring UTC->IST) purely to quantify midnight boundary impact
    df["created_at_naive"] = pd.to_datetime(
        df["created_at"].str.replace("T", " ", regex=False).str.replace("Z", "", regex=False)
    )

    # 6. Cast numeric & boolean columns
    df["gmv"] = pd.to_numeric(df["gmv"], errors="raise")
    df["discount"] = pd.to_numeric(df["discount"], errors="raise")
    df["delivery_fee"] = pd.to_numeric(df["delivery_fee"], errors="raise")
    df["promised_minutes"] = pd.to_numeric(df["promised_minutes"], errors="raise").astype("int64")
    df["delivered_minutes"] = pd.to_numeric(df["delivered_minutes"].replace("", np.nan), errors="raise")
    df["is_test"] = df["is_test"].map({"True": True, "False": False})
    assert df["is_test"].isna().sum() == 0, "Unexpected is_test value!"
    df["promo_code"] = df["promo_code"].replace("", np.nan)

    # 7. Deduplicate on order_id AFTER normalizing city & UTC->IST
    # Verify that EVERY duplicate order_id group agrees on all business fields
    business_cols = [
        "customer_id", "store_id", "rider_id", "city_clean", "created_at_ist",
        "status", "gmv", "discount", "delivery_fee", "promo_code",
        "promised_minutes", "delivered_minutes", "is_test",
    ]
    dup_groups = df[df.duplicated(subset=["order_id"], keep=False)]
    n_diff_business = (
        dup_groups.groupby("order_id")[business_cols]
        .nunique(dropna=False)
        .gt(1)
        .sum()
        .sum()
    )
    assert n_diff_business == 0, f"Found {n_diff_business} conflicting duplicate fields!"

    # Deterministic tie-breaker: prefer 'app' (native IST) over 'legacy_pos' (UTC)
    df["_src_rank"] = np.where(df["source_system"] == "app", 0, 1)
    df = df.sort_values(["order_id", "_src_rank", "created_at"]).reset_index(drop=True)

    n_before_dedup = len(df)
    dup_removed_mask = df.duplicated(subset=["order_id"], keep="first")
    dup_removed_by_status = df.loc[dup_removed_mask, "status"].value_counts().to_dict()
    dup_removed_by_test = (
        df.loc[dup_removed_mask]
        .groupby(["is_test", "status"])
        .size()
        .to_dict()
    )
    df_dedup = df.loc[~dup_removed_mask].drop(columns=["_src_rank"]).reset_index(drop=True)
    n_dups_removed = n_before_dedup - len(df_dedup)
    print(f"After deduplicating on order_id: {len(df_dedup):,} rows (removed {n_dups_removed:,} duplicates)")

    # 8. Remove test orders (is_test == True / customer_id == 'C_TEST_QA')
    n_before_test = len(df_dedup)
    test_removed_by_status = df_dedup.loc[df_dedup["is_test"], "status"].value_counts().to_dict()
    df_no_test = df_dedup.loc[~df_dedup["is_test"]].copy().reset_index(drop=True)
    n_test_removed = n_before_test - len(df_no_test)
    print(f"After removing test orders:      {len(df_no_test):,} rows (removed {n_test_removed:,} unique test orders)")

    # 9. Split REFUNDED negative rows from order rows (DELIVERED + CANCELLED)
    refunds = df_no_test.loc[df_no_test["status"] == "REFUNDED"].copy().reset_index(drop=True)
    orders_all = df_no_test.loc[df_no_test["status"].isin(["DELIVERED", "CANCELLED"])].copy().reset_index(drop=True)
    assert len(refunds) + len(orders_all) == len(df_no_test)

    # Link refunds to parent delivered order via order_id minus '-R'
    assert refunds["order_id"].str.endswith("-R").all(), "Some REFUNDED order_ids do not end with '-R'!"
    refunds["parent_order_id"] = refunds["order_id"].str.slice(0, -2)
    refunds["refund_gmv"] = refunds["gmv"].abs()
    assert refunds["parent_order_id"].duplicated().sum() == 0, "Multiple refunds per parent order!"

    delivered_ids = set(orders_all.loc[orders_all["status"] == "DELIVERED", "order_id"])
    assert refunds["parent_order_id"].isin(delivered_ids).all(), "Orphan refund found without DELIVERED parent!"

    # Check refund timestamp lag & partial vs full refund
    ref_agg = refunds[["parent_order_id", "order_id", "created_at_ist", "refund_gmv"]].rename(
        columns={
            "parent_order_id": "order_id",
            "order_id": "refund_row_id",
            "created_at_ist": "refunded_at_ist",
        }
    )

    # 10. Enrich order rows with IST calendar features, rider cost, store night flag, experiment group, and refunds
    orders_all["order_date_ist"] = orders_all["created_at_ist"].dt.normalize()
    orders_all["order_hour_ist"] = orders_all["created_at_ist"].dt.hour.astype("int64")
    orders_all["is_since_launch"] = orders_all["created_at_ist"] >= LAUNCH_TS
    orders_all["is_night"] = orders_all["order_hour_ist"] < 4
    orders_all["day_part"] = np.where(orders_all["is_night"], "night", "day")
    orders_all["hour_band"] = assign_hour_band(orders_all["order_hour_ist"])
    # Week numbering: Week 1 starts 2026-08-03 (Mon); Week 9 starts 2026-09-28 (Mon)
    week_start = pd.Timestamp("2026-08-03")
    orders_all["week_num"] = ((orders_all["order_date_ist"] - week_start).dt.days // 7 + 1).astype("int64")
    orders_all["day_of_week"] = orders_all["created_at_ist"].dt.day_name()

    # Check late-tail date (2026-11-23) carefully!
    tail_rows = orders_all[orders_all["order_date_ist"] >= pd.Timestamp("2026-11-23")]
    print(f"\n[DATE BOUNDARY CHECK] Orders on/after 2026-11-23 IST: {len(tail_rows)}")
    if len(tail_rows) > 0:
        print(
            tail_rows.groupby(["status", "is_night"])["created_at_ist"]
            .agg(["count", "min", "max"])
            .to_string()
        )

    # Join refunds onto orders_all
    orders_all = orders_all.merge(ref_agg, on="order_id", how="left")
    orders_all["is_refunded"] = orders_all["refund_row_id"].notna()
    orders_all["refund_gmv"] = orders_all["refund_gmv"].fillna(0.0)
    orders_all["refund_lag_min"] = (
        (orders_all["refunded_at_ist"] - orders_all["created_at_ist"]).dt.total_seconds() / 60.0
    )

    # Check partial vs full refunds
    ref_joined = orders_all[orders_all["is_refunded"]]
    n_full_refund = int(np.isclose(ref_joined["refund_gmv"], ref_joined["gmv"]).sum())
    n_partial_refund = int((ref_joined["refund_gmv"] < ref_joined["gmv"] - 1e-6).sum())
    n_over_refund = int((ref_joined["refund_gmv"] > ref_joined["gmv"] + 1e-6).sum())
    refund_pct_ratio = (ref_joined["refund_gmv"] / ref_joined["gmv"])
    print(
        f"\n[REFUND CHECK] Linked refunds: {len(ref_joined):,} | "
        f"full={n_full_refund}, partial={n_partial_refund}, over_gmv={n_over_refund} | "
        f"refund/gmv min={refund_pct_ratio.min():.3f}, median={refund_pct_ratio.median():.3f}, max={refund_pct_ratio.max():.3f} | "
        f"lag_min min={ref_joined['refund_lag_min'].min():.1f}, max={ref_joined['refund_lag_min'].max():.1f}"
    )

    # Join dimensions & costs
    orders_all = orders_all.merge(
        cost_rider.rename(columns={"hour": "order_hour_ist"}), on="order_hour_ist", how="left"
    )
    orders_all = orders_all.merge(
        stores[["store_id", "night_enabled"]], on="store_id", how="left"
    )
    orders_all = orders_all.merge(
        exp[["customer_id", "experiment_group", "assigned_at"]], on="customer_id", how="left"
    )
    orders_all = orders_all.merge(
        customers[["customer_id", "signup_date"]], on="customer_id", how="left"
    )

    # Rename city_clean -> city (keep city_raw for auditability!)
    orders_all = orders_all.rename(columns={"city": "city_raw", "city_clean": "city"})
    orders_all["net_gmv"] = orders_all["gmv"] - orders_all["refund_gmv"]
    orders_all["is_on_time"] = np.where(
        orders_all["status"] == "DELIVERED",
        orders_all["delivered_minutes"] <= orders_all["promised_minutes"],
        np.nan,
    )
    orders_all["packaging_cost"] = float(cost_sheet["packaging_cost_per_order"])
    gm_rate = float(cost_sheet["gross_margin_on_goods"])
    orders_all["net_revenue"] = gm_rate * (orders_all["gmv"] - orders_all["discount"]) + orders_all["delivery_fee"]
    orders_all["variable_cm"] = orders_all["net_revenue"] - orders_all["rider_cost_per_order"] - orders_all["packaging_cost"]

    # Check store-night counts strictly for delivered orders
    orders_delivered = orders_all.loc[orders_all["status"] == "DELIVERED"].copy().reset_index(drop=True)
    orders_cancelled = orders_all.loc[orders_all["status"] == "CANCELLED"].copy().reset_index(drop=True)

    # Verify night order dates vs 56-night launch window (2026-09-28 .. 2026-11-22)
    night_post = orders_delivered[orders_delivered["is_since_launch"] & orders_delivered["is_night"]]
    print(f"\n[NIGHT DATE CHECK] Night delivered dates min={night_post['order_date_ist'].min().date()}, max={night_post['order_date_ist'].max().date()}, n_unique_dates={night_post['order_date_ist'].nunique()}")

    # Build store-nights spine across ALL night-enabled stores x ALL nights in launch window
    night_stores = stores.loc[stores["night_enabled"], ["store_id", "city"]].copy()
    launch_start_date = LAUNCH_TS.normalize()
    launch_end_date = night_post["order_date_ist"].max()
    # Notice: 2026-09-28 .. 2026-11-22 is 56 days; check if 2026-11-23 has night orders!
    all_nights = pd.date_range(launch_start_date, launch_end_date, freq="D")
    spine = night_stores.assign(_k=1).merge(
        pd.DataFrame({"order_date_ist": all_nights, "_k": 1}), on="_k"
    ).drop(columns=["_k"])

    sn_orders = (
        night_post.groupby(["store_id", "order_date_ist"], as_index=False)
        .agg(
            night_orders=("order_id", "count"),
            night_gmv=("gmv", "sum"),
            night_refund_gmv=("refund_gmv", "sum"),
            night_net_revenue=("net_revenue", "sum"),
            night_variable_cm=("variable_cm", "sum"),
        )
    )
    spine = spine.merge(sn_orders, on=["store_id", "order_date_ist"], how="left")
    spine["night_orders"] = spine["night_orders"].fillna(0).astype("int64")
    for c in ["night_gmv", "night_refund_gmv", "night_net_revenue", "night_variable_cm"]:
        spine[c] = spine[c].fillna(0.0)
    spine["night_store_cost"] = float(cost_sheet["night_store_cost_per_store_per_night_inr"])
    spine["is_zero_order_night"] = spine["night_orders"] == 0
    spine["week_num"] = ((spine["order_date_ist"] - week_start).dt.days // 7 + 1).astype("int64")

    print(
        f"[STORE-NIGHT SPINE] {len(night_stores)} stores x {len(all_nights)} nights = {len(spine)} store-nights | "
        f"zero-order store-nights = {int(spine['is_zero_order_night'].sum())}"
    )

    # Check midnight boundary shift on delivered orders since launch
    naive_post = orders_delivered["created_at_naive"] >= LAUNCH_TS
    ist_post = orders_delivered["is_since_launch"]
    either_post = naive_post | ist_post
    sub = orders_delivered.loc[either_post]
    naive_night = sub["created_at_naive"].dt.hour < 4
    ist_night = sub["is_night"]
    n_night_to_day = int((naive_night & ~ist_night).sum())
    n_day_to_night = int((~naive_night & ist_night).sum())

    # 11. Final data quality assertions
    assert orders_delivered["order_id"].is_unique
    assert orders_delivered["city"].isin(canonical_cities).all()
    assert (~orders_delivered["is_test"]).all()
    assert orders_delivered["experiment_group"].isin(["free_delivery", "control"]).all()
    assert orders_delivered["delivered_minutes"].notna().all()
    assert orders_delivered["rider_cost_per_order"].notna().all()
    assert (orders_delivered["gmv"] > 0).all()
    assert (orders_delivered["discount"] >= 0).all()
    assert (orders_delivered["discount"] <= orders_delivered["gmv"]).all()
    assert orders_delivered["refund_gmv"].sum() == refunds["refund_gmv"].sum() or np.isclose(
        orders_delivered["refund_gmv"].sum(), refunds["refund_gmv"].sum()
    )
    assert orders_delivered["is_night"].sum() == night_post["order_id"].nunique()  # no pre-launch night orders
    assert (night_post["night_enabled"]).all()

    # Check cross-table city consistency
    assert (orders_delivered.merge(stores[["store_id", "city"]], on="store_id", suffixes=("", "_s"))["city"]
            == orders_delivered.merge(stores[["store_id", "city"]], on="store_id", suffixes=("", "_s"))["city_s"]).all()
    print("\n[ASSERTIONS] All data integrity assertions PASSED!")

    # 12. Write clean Parquet files
    orders_all.to_parquet(OUT_DIR / "orders_all_clean.parquet", index=False)
    orders_delivered.to_parquet(OUT_DIR / "orders_delivered.parquet", index=False)
    refunds.to_parquet(OUT_DIR / "refunds_clean.parquet", index=False)
    spine.to_parquet(OUT_DIR / "store_nights_spine.parquet", index=False)
    customers.to_parquet(OUT_DIR / "customers.parquet", index=False)
    stores.to_parquet(OUT_DIR / "stores.parquet", index=False)
    riders.to_parquet(OUT_DIR / "riders.parquet", index=False)
    exp.to_parquet(OUT_DIR / "experiment_assignment.parquet", index=False)

    # 13. Build SQLite DB for reproducible SQL queries (Step 3 / M3)
    db_path = OUT_DIR / "zippto.db"
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    raw.to_sql("raw_orders", conn, index=False, if_exists="replace")
    # Convert timestamps to ISO strings for clean SQLite storage & comparison
    od_sql = orders_delivered.copy()
    for col in ["created_at_ist", "created_at_naive", "refunded_at_ist", "order_date_ist"]:
        od_sql[col] = od_sql[col].dt.strftime("%Y-%m-%d %H:%M:%S")
    od_sql["order_date_ist"] = orders_delivered["order_date_ist"].dt.strftime("%Y-%m-%d")
    od_sql.to_sql("orders_delivered", conn, index=False, if_exists="replace")

    oa_sql = orders_all.copy()
    for col in ["created_at_ist", "created_at_naive", "refunded_at_ist"]:
        oa_sql[col] = oa_sql[col].dt.strftime("%Y-%m-%d %H:%M:%S")
    oa_sql["order_date_ist"] = orders_all["order_date_ist"].dt.strftime("%Y-%m-%d")
    oa_sql.to_sql("orders_all_clean", conn, index=False, if_exists="replace")

    rf_sql = refunds.copy()
    rf_sql["created_at_ist"] = rf_sql["created_at_ist"].dt.strftime("%Y-%m-%d %H:%M:%S")
    rf_sql.to_sql("refunds_clean", conn, index=False, if_exists="replace")

    sp_sql = spine.copy()
    sp_sql["order_date_ist"] = sp_sql["order_date_ist"].dt.strftime("%Y-%m-%d")
    sp_sql.to_sql("store_nights_spine", conn, index=False, if_exists="replace")

    stores.to_sql("stores", conn, index=False, if_exists="replace")
    riders.to_sql("riders", conn, index=False, if_exists="replace")
    customers.to_sql("customers", conn, index=False, if_exists="replace")
    exp.to_sql("experiment_assignment", conn, index=False, if_exists="replace")
    cost_rider.to_sql("cost_rider_by_hour", conn, index=False, if_exists="replace")

    # Helpful indexes for snappy queries
    cur = conn.cursor()
    cur.execute("CREATE INDEX idx_od_date ON orders_delivered(order_date_ist)")
    cur.execute("CREATE INDEX idx_od_city ON orders_delivered(city)")
    cur.execute("CREATE INDEX idx_od_cust ON orders_delivered(customer_id)")
    cur.execute("CREATE INDEX idx_od_store ON orders_delivered(store_id)")
    cur.execute("CREATE INDEX idx_exp_grp ON experiment_assignment(experiment_group)")
    conn.commit()
    conn.close()

    # 14. Save structured audit summary JSON
    audit = {
        "raw_rows": n_raw,
        "raw_status_counts": raw_status_counts,
        "duplicates": {
            "exact_full_row_dups_naive": n_exact_full_row_dups,
            "order_id_dups_removed_total": n_dups_removed,
            "order_id_dups_removed_by_status": dup_removed_by_status,
            "order_id_dups_removed_by_test_status": {
                f"is_test={k[0]}|{k[1]}": int(v) for k, v in dup_removed_by_test.items()
            },
            "conflicting_fields_after_normalization": int(n_diff_business),
        },
        "test_orders": {
            "raw_rows": n_raw_test_rows,
            "deduped_unique_orders_removed": n_test_removed,
            "deduped_by_status": test_removed_by_status,
        },
        "utc_timestamps": {
            "raw_utc_rows": n_raw_utc,
            "raw_ist_rows": n_raw_ist,
            "misclassified_day_to_night_if_naive": n_day_to_night,
            "misclassified_night_to_day_if_naive": n_night_to_day,
            "total_misclassified_if_naive": n_day_to_night + n_night_to_day,
            "night_orders_ist_since_launch": int(night_post["order_id"].nunique()),
            "night_orders_naive_since_launch": int((naive_post & (orders_delivered["created_at_naive"].dt.hour < 4)).sum()),
        },
        "city_spellings": {
            "raw_non_canonical_rows": raw_city_non_canonical,
            "raw_distinct_spellings": len(raw_city_breakdown),
            "raw_breakdown": raw_city_breakdown,
            "clean_distinct_cities": 4,
            "clean_breakdown_raw_rows": df["city_clean"].value_counts().to_dict(),
        },
        "refunds": {
            "raw_refund_rows": int(raw_status_counts["REFUNDED"]),
            "deduped_refund_rows": len(refunds),
            "orphan_refunds": 0,
            "full_refunds": n_full_refund,
            "partial_refunds": n_partial_refund,
            "over_gmv_refunds": n_over_refund,
            "lag_minutes_exact": float(ref_joined["refund_lag_min"].min())
            if ref_joined["refund_lag_min"].min() == ref_joined["refund_lag_min"].max()
            else {"min": float(ref_joined["refund_lag_min"].min()), "max": float(ref_joined["refund_lag_min"].max())},
            "total_refund_gmv": round(float(refunds["refund_gmv"].sum()), 2),
        },
        "final_counts": {
            "after_dedup": len(df_dedup),
            "after_removing_test": len(df_no_test),
            "cancelled_orders_clean": len(orders_cancelled),
            "refund_rows_linked": len(refunds),
            "delivered_orders_clean_16w": len(orders_delivered),
            "delivered_pre_launch_w1_w8": int((~orders_delivered["is_since_launch"]).sum()),
            "delivered_since_launch_w9_w16": int(orders_delivered["is_since_launch"].sum()),
            "delivered_night_since_launch": int(night_post["order_id"].nunique()),
            "delivered_day_since_launch": int((orders_delivered["is_since_launch"] & ~orders_delivered["is_night"]).sum()),
            "store_nights_total": len(spine),
            "store_nights_zero_orders": int(spine["is_zero_order_night"].sum()),
            "date_min_ist": str(orders_delivered["created_at_ist"].min()),
            "date_max_ist": str(orders_delivered["created_at_ist"].max()),
        },
    }
    (OUT_DIR / "m1_audit_summary.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")

    # Print neat reconciliation waterfall
    print("\n" + "=" * 80)
    print("RAW -> CLEAN RECONCILIATION SUMMARY")
    print("=" * 80)
    print(f"  Raw rows in orders.csv:                {n_raw:>10,}")
    print(f"  - Duplicate order_id rows removed:     {n_dups_removed:>10,}  (naive exact-row dups: {n_exact_full_row_dups:,})")
    print(f"  = Unique rows:                         {len(df_dedup):>10,}")
    print(f"  - Test orders (C_TEST_QA / is_test):   {n_test_removed:>10,}  (raw test rows: {n_raw_test_rows:,})")
    print(f"  = Non-test unique rows:                {len(df_no_test):>10,}")
    print(f"  - REFUNDED negative rows (linked out): {len(refunds):>10,}  (100% matched via parent_order_id)")
    print(f"  - CANCELLED orders (kept separately):  {len(orders_cancelled):>10,}")
    print(f"  = CLEAN DELIVERED ORDERS (16 wks):     {len(orders_delivered):>10,}")
    print(f"      Pre-launch (W1-W8, day only):      {audit['final_counts']['delivered_pre_launch_w1_w8']:>10,}")
    print(f"      Since launch (W9-W16):             {audit['final_counts']['delivered_since_launch_w9_w16']:>10,}")
    print(f"        - Night (00:00-04:00 IST):       {audit['final_counts']['delivered_night_since_launch']:>10,}")
    print(f"        - Day (all other hours IST):     {audit['final_counts']['delivered_day_since_launch']:>10,}")
    print("=" * 80)
    print(f"Saved clean Parquet files & SQLite DB to: {OUT_DIR}")


if __name__ == "__main__":
    main()

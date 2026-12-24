"""Build lightweight, self-contained dashboard datasets inside dashboard/data/.

Allows Streamlit Community Cloud deployment straight from GitHub without pushing the 37MB raw CSV.
Every KPI computed dynamically from these files matches Q1-Q12 exactly.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CLEAN_DIR = ROOT / "data" / "clean"
DASH_DATA = ROOT / "dashboard" / "data"
DASH_DATA.mkdir(parents=True, exist_ok=True)


def main() -> None:
    od = pd.read_parquet(CLEAN_DIR / "orders_delivered.parquet")
    spine = pd.read_parquet(CLEAN_DIR / "store_nights_spine.parquet")
    oa = pd.read_parquet(CLEAN_DIR / "orders_all_clean.parquet")

    # 1. Fact cube aggregated by filter dimensions (tiny, fast, exact!)
    cube = (
        od.groupby(
            ["week_num", "city", "hour_band", "day_part", "is_since_launch", "experiment_group"],
            as_index=False,
        )
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            discount=("discount", "sum"),
            delivery_fee=("delivery_fee", "sum"),
            net_revenue=("net_revenue", "sum"),
            rider_cost=("rider_cost_per_order", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            variable_cm=("variable_cm", "sum"),
            refund_gmv=("refund_gmv", "sum"),
            net_gmv=("net_gmv", "sum"),
            refunded_orders=("is_refunded", "sum"),
            on_time_orders=("is_on_time", "sum"),
            delivered_minutes_sum=("delivered_minutes", "sum"),
            promised_minutes_sum=("promised_minutes", "sum"),
        )
    )
    cube.to_parquet(DASH_DATA / "cube.parquet", index=False)

    # 2. Store-night spine (896 rows exact — guarantees 0-order store-nights are always included!)
    spine.to_parquet(DASH_DATA / "store_nights.parquet", index=False)

    # 3. Compact customer-week-slice table for EXACT dynamic Repeat Rate under ANY filter combination!
    cust_slice = (
        od.groupby(
            ["week_num", "city", "hour_band", "day_part", "is_since_launch", "experiment_group", "customer_id"],
            as_index=False,
        )
        .agg(orders=("order_id", "count"))
    )
    # Use categoricals to keep parquet super tiny for GitHub!
    for c in ["city", "hour_band", "day_part", "experiment_group", "customer_id"]:
        cust_slice[c] = cust_slice[c].astype("category")
    cust_slice["week_num"] = cust_slice["week_num"].astype("int8")
    cust_slice["orders"] = cust_slice["orders"].astype("int16")
    cust_slice.to_parquet(DASH_DATA / "cust_slice.parquet", index=False)

    # 4. Store-level & Promo-level drilldown tables
    store_dd = (
        od.groupby(["city", "store_id", "night_enabled", "day_part", "week_num", "experiment_group"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            refund_gmv=("refund_gmv", "sum"),
            variable_cm=("variable_cm", "sum"),
            on_time_orders=("is_on_time", "sum"),
        )
    )
    store_dd.to_parquet(DASH_DATA / "store_drilldown.parquet", index=False)

    promo_dd = (
        od.assign(promo_code=od["promo_code"].fillna("(No Promo)"))
        .groupby(["city", "day_part", "is_since_launch", "experiment_group", "promo_code"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            gmv=("gmv", "sum"),
            discount=("discount", "sum"),
            refund_gmv=("refund_gmv", "sum"),
            variable_cm=("variable_cm", "sum"),
        )
    )
    promo_dd.to_parquet(DASH_DATA / "promo_drilldown.parquet", index=False)

    cancel_dd = (
        oa.groupby(["city", "day_part", "is_since_launch", "experiment_group", "status"], as_index=False)
        .agg(orders=("order_id", "count"))
    )
    cancel_dd.to_parquet(DASH_DATA / "cancel_drilldown.parquet", index=False)

    # 5. Copy compact analysis JSONs
    for fname in [
        "m1_audit_summary.json",
        "unit_economics_tables.json",
        "q1_q12_answers.json",
        "m4_experiment_results.json",
        "b1_halo_results.json",
        "b2_forecast_results.json",
    ]:
        shutil.copy2(CLEAN_DIR / fname, DASH_DATA / fname)

    # Report sizes
    total_bytes = sum(p.stat().st_size for p in DASH_DATA.iterdir() if p.is_file())
    print(f"Exported dashboard/data/ ({total_bytes / 1024:.1f} KB total):")
    for p in sorted(DASH_DATA.iterdir()):
        print(f"  {p.name:30s}: {p.stat().st_size / 1024:7.1f} KB")


if __name__ == "__main__":
    main()

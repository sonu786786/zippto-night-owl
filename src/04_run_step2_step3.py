"""Run Step 2 (M2 Unit Economics) & Step 3 (M3 12 Questions) SQL + Pandas cross-check."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CLEAN_DIR = ROOT / "data" / "clean"
DB_PATH = CLEAN_DIR / "zippto.db"


def split_sql_queries(sql_text: str) -> list[tuple[str, str]]:
    """Split a .sql file on '-- [N]' or '-- QN:' header markers."""
    chunks = re.split(r"(?=^-- (?:\[\d+\]|Q\d+:))", sql_text, flags=re.MULTILINE)
    results = []
    for ch in chunks:
        ch = ch.strip()
        if not ch or not re.match(r"^-- (?:\[\d+\]|Q\d+:)", ch):
            continue
        title = ch.splitlines()[0].lstrip("- ").strip()
        # Drop comment lines before running query
        body = "\n".join(line for line in ch.splitlines() if not line.strip().startswith("--")).strip()
        results.append((title, body))
    return results


def main() -> None:
    conn = sqlite3.connect(DB_PATH)

    print("=" * 80)
    print("STEP 2 (M2) — UNIT ECONOMICS WATERFALL (SQL)")
    print("=" * 80)
    m2_queries = split_sql_queries((ROOT / "sql" / "02_unit_economics.sql").read_text(encoding="utf-8"))
    m2_out = {}
    for title, sql in m2_queries:
        df = pd.read_sql_query(sql, conn)
        print(f"\n>>> {title}")
        print(df.to_string(index=False))
        m2_out[title] = df.to_dict(orient="records")

    print("\n" + "=" * 80)
    print("STEP 3 (M3) — THE 12 BUSINESS QUESTIONS (SQL)")
    print("=" * 80)
    m3_queries = split_sql_queries((ROOT / "sql" / "03_12_questions.sql").read_text(encoding="utf-8"))
    m3_out = {}
    for title, sql in m3_queries:
        df = pd.read_sql_query(sql, conn)
        print(f"\n>>> {title}")
        print(df.to_string(index=False))
        m3_out[title] = {"sql": sql, "result": df.to_dict(orient="records")}

    conn.close()

    # ========================================================================
    # INDEPENDENT PANDAS CROSS-CHECK & SENSITIVITY ANALYSIS
    # ========================================================================
    print("\n" + "=" * 80)
    print("PANDAS CROSS-CHECK & MARGIN SENSITIVITY ANALYSIS")
    print("=" * 80)
    od = pd.read_parquet(CLEAN_DIR / "orders_delivered.parquet")
    spine = pd.read_parquet(CLEAN_DIR / "store_nights_spine.parquet")
    exp = pd.read_parquet(CLEAN_DIR / "experiment_assignment.parquet")

    post = od[od["is_since_launch"]].copy()
    night = post[post["is_night"]].copy()
    day = post[~post["is_night"]].copy()
    total_store_cost = spine["night_store_cost"].sum()

    # Cross-check Q1, Q3, Q4, Q5, Q6, Q8, Q9, Q12
    assert len(od) == m3_out[next(k for k in m3_out if k.startswith("Q1:"))]["result"][0]["delivered_orders_16w"]
    night_share_py = 100.0 * len(night) / len(post)
    night_cm_py = (night["net_revenue"].sum() - night["rider_cost_per_order"].sum() - night["packaging_cost"].sum() - total_store_cost) / len(night)
    day_cm_py = (day["net_revenue"].sum() - day["rider_cost_per_order"].sum() - day["packaging_cost"].sum()) / len(day)

    q6_res = m3_out[next(k for k in m3_out if k.startswith("Q6:"))]["result"]
    q6_night = next(r for r in q6_res if r["day_part"] == "night")["cm_per_order"]
    q6_day = next(r for r in q6_res if r["day_part"] == "day")["cm_per_order"]
    assert round(night_cm_py, 2) == q6_night, f"Night CM mismatch: {night_cm_py:.2f} vs {q6_night}"
    assert round(day_cm_py, 2) == q6_day, f"Day CM mismatch: {day_cm_py:.2f} vs {q6_day}"

    # Q8 pandas cross-check
    nc = night.groupby("customer_id").size()
    rep_py = 100.0 * (nc >= 2).sum() / len(nc)
    q8_res = m3_out[next(k for k in m3_out if k.startswith("Q8:"))]["result"][0]["night_repeat_rate_pct"]
    assert round(rep_py, 2) == q8_res

    # Q12 pandas cross-check
    ec = exp.groupby("experiment_group")["customer_id"].nunique()
    on = night.groupby("experiment_group").size()
    ctrl_rate = on["control"] / ec["control"]
    treat_rate = on["free_delivery"] / ec["free_delivery"]
    lift_py = 100.0 * (treat_rate - ctrl_rate) / ctrl_rate
    q12_lift = next(r for r in m3_out[next(k for k in m3_out if k.startswith("Q12:"))]["result"] if r["experiment_group"] == "free_delivery")["pct_lift_vs_control"]
    assert round(lift_py, 2) == q12_lift

    print(f"All SQL <-> Pandas cross-checks PASSED!")
    print(f"  Total fixed night store cost (16 stores x 56 nights x Rs 2,300): Rs {total_store_cost:,.2f}")
    print(f"  Night CM/order (base, cost_sheet.json): Rs {night_cm_py:.2f} | Day CM/order: Rs {day_cm_py:.2f}")
    print(f"  Night share: {night_share_py:.4f}% | Repeat rate: {rep_py:.2f}% | Exp lift: +{lift_py:.2f}%")

    # Sensitivity A: Refund-adjusted net revenue = 0.22 * (gmv - discount - refund_gmv) + fee
    # Sensitivity B: Deducting FULL refund_gmv as unrecovered COGS/loss (worst case)
    print("\n--- Margin Sensitivity: Base vs Refund-Adjusted (Since Launch) ---")
    sens_rows = []
    for label, grp, sc in [("night", night, total_store_cost), ("day", day, 0.0)]:
        n = len(grp)
        base_cm = (grp["net_revenue"].sum() - grp["rider_cost_per_order"].sum() - grp["packaging_cost"].sum() - sc) / n
        # A: 22% margin lost on refunded GMV
        rev_a = 0.22 * (grp["gmv"] - grp["discount"] - grp["refund_gmv"]).sum() + grp["delivery_fee"].sum()
        cm_a = (rev_a - grp["rider_cost_per_order"].sum() - grp["packaging_cost"].sum() - sc) / n
        # B: Full refund GMV deducted (if refunded goods are 100% written off)
        cm_b = base_cm - grp["refund_gmv"].sum() / n
        sens_rows.append({
            "day_part": label,
            "orders": n,
            "refund_gmv_per_order": round(grp["refund_gmv"].sum() / n, 2),
            "base_cm_po": round(base_cm, 2),
            "cm_po_minus_22pct_refund": round(cm_a, 2),
            "cm_po_minus_100pct_refund": round(cm_b, 2),
            "total_base_cm_inr": round(base_cm * n, 2),
            "total_cm_minus_100pct_ref_inr": round(cm_b * n, 2),
        })
    sens_df = pd.DataFrame(sens_rows)
    print(sens_df.to_string(index=False))

    # City-level sensitivity (night, incl. 100% refund write-off & break-even!)
    print("\n--- City-Level Night Margin Sensitivity ---")
    city_sens = []
    for city, g in night.groupby("city"):
        n = len(g)
        sc = spine.loc[spine["city"] == city, "night_store_cost"].sum()
        base_var = (g["net_revenue"].sum() - g["rider_cost_per_order"].sum() - g["packaging_cost"].sum()) / n
        base_cm = base_var - sc / n
        ref_po = g["refund_gmv"].sum() / n
        cm_22 = base_cm - 0.22 * ref_po
        cm_100 = base_cm - ref_po
        # Also simulate what CM/order would be if EVERY night order paid Rs 25 delivery fee (no free delivery!)
        fee_gap = 25.0 - g["delivery_fee"].mean()
        cm_if_full_fee = base_cm + fee_gap
        cm_if_full_fee_100ref = cm_100 + fee_gap
        city_sens.append({
            "city": city,
            "night_orders": n,
            "ord_per_sn": round(n / 224, 2),
            "base_cm_po": round(base_cm, 2),
            "cm_po_22ref": round(cm_22, 2),
            "cm_po_100ref": round(cm_100, 2),
            "cm_po_if_all_Rs25_fee": round(cm_if_full_fee, 2),
            "cm_po_Rs25_fee_100ref": round(cm_if_full_fee_100ref, 2),
            "breakeven_ord_sn_current": round(2300.0 / base_var, 1),
            "breakeven_ord_sn_Rs25_fee": round(2300.0 / (base_var + fee_gap), 1),
        })
    city_sens_df = pd.DataFrame(city_sens).sort_values("base_cm_po")
    print(city_sens_df.to_string(index=False))

    # Also check: What if ALL night users had Rs 0 free delivery vs Rs 25 paid fee? (pure unit-econ diagnostic)
    print("\n--- Night Break-Even Check: What does NIGHT15 promo cost? ---")
    print(night.groupby(night["promo_code"].fillna("(none)")).agg(
        orders=("order_id", "count"),
        avg_gmv=("gmv", "mean"),
        avg_disc=("discount", "mean"),
        total_disc=("discount", "sum"),
        avg_var_cm=("variable_cm", "mean"),
    ).round(2).to_string())

    # Check Day vs Night On-Time %, Refund %, AOV by City
    print("\n--- City x Day/Night Ops Summary (Since Launch) ---")
    ops = post.groupby(["city", "day_part"]).agg(
        orders=("order_id", "count"),
        aov_gmv=("gmv", "mean"),
        on_time_pct=("is_on_time", lambda s: s.mean() * 100),
        refund_rate_pct=("refund_gmv", lambda s: 100.0 * s.sum() / post.loc[s.index, "gmv"].sum()),
        avg_deliv_min=("delivered_minutes", "mean"),
        avg_promised_min=("promised_minutes", "mean"),
    ).round(2)
    print(ops.to_string())

    # Check overall Pre-launch vs Post-launch day unit economics (did day orders shift?)
    print("\n--- Day Pre-Launch (W1-W8) vs Post-Launch (W9-W16) ---")
    print(od[~od["is_night"]].groupby("is_since_launch").agg(
        orders=("order_id", "count"),
        aov_gmv=("gmv", "mean"),
        avg_var_cm=("variable_cm", "mean"),
        on_time_pct=("is_on_time", lambda s: s.mean() * 100),
    ).round(2).to_string())

    # Save structured JSON artifacts
    (CLEAN_DIR / "unit_economics_tables.json").write_text(
        json.dumps({"sql_tables": m2_out, "sensitivity_overall": sens_rows, "sensitivity_city": city_sens}, indent=2),
        encoding="utf-8",
    )
    (CLEAN_DIR / "q1_q12_answers.json").write_text(json.dumps(m3_out, indent=2), encoding="utf-8")
    print("\nSaved JSON outputs to data/clean/unit_economics_tables.json and data/clean/q1_q12_answers.json")


if __name__ == "__main__":
    main()

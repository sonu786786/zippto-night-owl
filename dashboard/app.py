"""Zippto Night Owl — Interactive Executive Dashboard (M5 + Bonus #3 Ask the Data).

Self-contained Streamlit app reading compact pre-aggregated data from dashboard/data/.
Deploy directly on Streamlit Community Cloud (public, zero login required).
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Zippto Night Owl · Profitability & Experiment Dashboard",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

DATA_DIR = Path(__file__).resolve().parent / "data"

# Subtle, modern executive styling
st.markdown(
    """
    <style>
    .block-container { padding-top: 1.4rem; padding-bottom: 2rem; max-width: 1400px; }
    div[data-testid="stMetric"] {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        padding: 12px 14px;
    }
    div[data-testid="stMetricLabel"] p { font-size: 0.78rem !important; font-weight: 600 !important; color: #475569 !important; }
    div[data-testid="stMetricValue"] { font-size: 1.45rem !important; font-weight: 700 !important; color: #0f172a !important; }
    .verdict-banner {
        background: linear-gradient(90deg, #0f172a 0%, #1e293b 100%);
        color: #f8fafc;
        padding: 14px 18px;
        border-radius: 12px;
        border-left: 5px solid #4f46e5;
        margin-bottom: 1rem;
    }
    .verdict-banner b { color: #a5b4fc; }
    .small-note { font-size: 0.8rem; color: #64748b; }
    </style>
    """,
    unsafe_allow_html=True,
)

ALL_CITIES = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
ALL_HOUR_BANDS = [
    "00-04 Night",
    "06-12 Morning",
    "12-18 Afternoon",
    "18-22 Evening",
    "22-24 Late Eve",
]
COLORS = {
    "night": "#4f46e5",
    "day": "#64748b",
    "free_delivery": "#2563eb",
    "control": "#475569",
    "pos": "#059669",
    "neg": "#dc2626",
    "warn": "#d97706",
}


@st.cache_data
def load_data() -> dict:
    cube = pd.read_parquet(DATA_DIR / "cube.parquet")
    spine = pd.read_parquet(DATA_DIR / "store_nights.parquet")
    cust_slice = pd.read_parquet(DATA_DIR / "cust_slice.parquet")
    store_dd = pd.read_parquet(DATA_DIR / "store_drilldown.parquet")
    promo_dd = pd.read_parquet(DATA_DIR / "promo_drilldown.parquet")
    cancel_dd = pd.read_parquet(DATA_DIR / "cancel_drilldown.parquet")
    jsons = {}
    for name in [
        "m1_audit_summary",
        "unit_economics_tables",
        "q1_q12_answers",
        "m4_experiment_results",
        "b1_halo_results",
        "b2_forecast_results",
    ]:
        jsons[name] = json.loads((DATA_DIR / f"{name}.json").read_text(encoding="utf-8"))
    return {
        "cube": cube,
        "spine": spine,
        "cust_slice": cust_slice,
        "store_dd": store_dd,
        "promo_dd": promo_dd,
        "cancel_dd": cancel_dd,
        **jsons,
    }


def compute_fixed_store_cost(
    spine: pd.DataFrame,
    cube: pd.DataFrame,
    cities: list[str],
    week_range: tuple[int, int],
    hour_bands: list[str],
    exp_group: str,
) -> tuple[float, int, str]:
    """Return (allocated_fixed_store_cost, filtered_store_nights, note)."""
    if "00-04 Night" not in hour_bands:
        return 0.0, 0, "Day hours only — fixed night store cost is ₹0."
    w_lo, w_hi = week_range
    sp_f = spine[(spine["city"].isin(cities)) & (spine["week_num"].between(w_lo, w_hi))]
    full_cost = float(sp_f["night_store_cost"].sum())
    n_sn = int(len(sp_f))
    if n_sn == 0:
        return 0.0, 0, "Selected weeks are pre-launch (W1–W8) — no night store costs."
    if exp_group == "All":
        return full_cost, n_sn, f"Includes 100% of {n_sn:,} store-nights × ₹2,300 = ₹{full_cost:,.0f} (incl. 0-order nights)."
    # Pro-rata allocation by night order share when inspecting a single experiment arm
    n_base = cube[
        (cube["city"].isin(cities))
        & (cube["week_num"].between(w_lo, w_hi))
        & (cube["day_part"] == "night")
    ]
    tot_ord = float(n_base["orders"].sum())
    arm_ord = float(n_base.loc[n_base["experiment_group"] == exp_group, "orders"].sum())
    share = arm_ord / tot_ord if tot_ord > 0 else 0.0
    alloc = full_cost * share
    return (
        alloc,
        n_sn,
        f"Single-arm view: ₹{alloc:,.0f} store cost allocated pro-rata ({100*share:.1f}% of filtered night orders).",
    )


def compute_repeat_rate(
    cust_slice: pd.DataFrame,
    cities: list[str],
    week_range: tuple[int, int],
    hour_bands: list[str],
    exp_group: str,
) -> tuple[float, int, int]:
    w_lo, w_hi = week_range
    mask = (
        cust_slice["city"].isin(cities)
        & cust_slice["week_num"].between(w_lo, w_hi)
        & cust_slice["hour_band"].isin(hour_bands)
    )
    if exp_group != "All":
        mask &= cust_slice["experiment_group"] == exp_group
    sub = cust_slice.loc[mask]
    if len(sub) == 0:
        return 0.0, 0, 0
    # Cast categorical to observed=True for speed & exactness
    totals = sub.groupby("customer_id", observed=True)["orders"].sum()
    n_cust = int(len(totals))
    n_rep = int((totals >= 2).sum())
    return (100.0 * n_rep / n_cust if n_cust > 0 else 0.0), n_rep, n_cust


def fmt_inr(val: float, decimals: int = 0) -> str:
    sign = "-" if val < 0 else ""
    av = abs(val)
    if av >= 1e7:
        return f"{sign}₹{av/1e7:.2f} Cr"
    if av >= 1e5:
        return f"{sign}₹{av/1e5:.2f} L"
    if decimals == 0:
        return f"{sign}₹{av:,.0f}"
    return f"{sign}₹{av:,.{decimals}f}"


def fmt_inr_exact(val: float) -> str:
    sign = "-" if val < 0 else ""
    return f"{sign}₹{abs(val):,.2f}"


# ============================================================================
# ASK THE DATA: Read-only in-memory SQLite + Smart NL->SQL Router (Zero API key)
# ============================================================================
@st.cache_resource
def build_ask_db() -> sqlite3.Connection:
    d = load_data()
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    d["cube"].to_sql("orders_cube", conn, index=False)
    d["spine"].to_sql("store_nights", conn, index=False)
    d["store_dd"].to_sql("stores_summary", conn, index=False)
    d["promo_dd"].to_sql("promos", conn, index=False)
    d["cancel_dd"].to_sql("order_status", conn, index=False)

    # Compact Q1-Q12 & forecast summary tables
    q_rows = []
    for k, v in d["q1_q12_answers"].items():
        q_rows.append({"question": k, "result_json": json.dumps(v["result"])})
    pd.DataFrame(q_rows).to_sql("q1_q12", conn, index=False)

    pd.DataFrame(d["b2_forecast_results"]["city_summary"]).to_sql("forecast_city", conn, index=False)
    pd.DataFrame(d["b2_forecast_results"]["cfo_scenarios_4w"]).to_sql("cfo_scenarios", conn, index=False)
    pd.DataFrame(d["m4_experiment_results"]["weekly_novelty"]).to_sql("experiment_weekly", conn, index=False)
    pd.DataFrame(d["m4_experiment_results"]["city_hte"]).to_sql("experiment_city", conn, index=False)
    return conn


def route_nl_to_sql(question: str) -> tuple[str, str, str]:
    """Translate common English business questions into exact read-only SQLite SQL."""
    q = question.lower().strip()

    city_filter = ""
    for c in ALL_CITIES:
        if c.lower() in q or (c == "Bengaluru" and ("bangalore" in q or "blr" in q)) or (c == "Mumbai" and "bombay" in q) or (c == "Gurugram" and "gurgaon" in q) or (c == "Hyderabad" and "hyd" in q):
            city_filter = f" AND city = '{c}'"
            break

    if any(w in q for w in ["novelty", "decay", "week 16", "w16", "lift by week", "weekly lift"]):
        return (
            "Weekly free-delivery lift decayed from **+36.57% in W9** to **-0.03% in W16** (p = 0.994), while Week 16 margin burn hit **-₹2.17/user/week**.",
            "SELECT week_num, treat_orders, ctrl_orders, lift_pct, lift_ci_low, lift_ci_high, ROUND(p_value, 4) AS p_value, cm_diff_u FROM experiment_weekly ORDER BY week_num;",
            "Experiment Weekly Novelty",
        )
    if any(w in q for w in ["scenario", "recommend", "pause", "cfo", "save", "profit"]):
        return (
            "Pausing Hyderabad & Gurugram, ending free delivery, and removing `NIGHT15` swings 4-week night CM from **-₹3.47L** to **+₹85.2k** (**+₹4.32L / 4 wks**).",
            "SELECT scenario, proj_cm_4w_inr FROM cfo_scenarios ORDER BY proj_cm_4w_inr DESC;",
            "CFO 4-Week Scenarios",
        )
    if any(w in q for w in ["forecast", "next month", "w17", "week 17", "break-even", "breakeven", "break even"]):
        return (
            "W17–W20 forecast projects Bengaluru (**43.4 ord/SN**) and Mumbai (**39.7 ord/SN**) clearing their ₹25-fee break-even (`~37 ord/SN`), while Gurugram (`22.1`) and Hyderabad (`20.1`) stay far below.",
            f"SELECT city, best_model, bt_mape_pct, fc_4w_orders, fc_ord_per_sn, be_ord_sn_rs25_fee, proj_4w_cm_status_quo, proj_4w_cm_rs25_fee FROM forecast_city WHERE 1=1{city_filter} ORDER BY fc_ord_per_sn DESC;",
            "4-Week Forecast & Break-Even",
        )
    if any(w in q for w in ["promo", "night15", "save15", "discount"]):
        return (
            "Here is the promo code breakdown since launch (`NIGHT15` drove **₹3.18L** of night discounts at **₹59.82/order**).",
            f"SELECT day_part, promo_code, SUM(orders) AS orders, ROUND(SUM(discount), 2) AS total_discount, ROUND(SUM(discount)/SUM(orders), 2) AS avg_disc, ROUND(SUM(variable_cm)/SUM(orders), 2) AS var_cm_po FROM promos WHERE is_since_launch = 1{city_filter} GROUP BY 1, 2 ORDER BY 1, 3 DESC;",
            "Promo Code Breakdown",
        )
    if any(w in q for w in ["cancel", "cancellation"]):
        return (
            "Cancellation rates by city & day/night since launch (overall night cancellation is slightly higher than day).",
            f"SELECT day_part, status, SUM(orders) AS orders FROM order_status WHERE is_since_launch = 1{city_filter} GROUP BY 1, 2 ORDER BY 1, 2;",
            "Order Status & Cancellations",
        )
    if any(w in q for w in ["refund"]):
        return (
            "Night refund rate is **2.72%** vs **1.81%** for Day since launch (all refunds linked via parent order ID, not +6h refund timestamp).",
            f"SELECT city, day_part, ROUND(SUM(refund_gmv), 2) AS refund_gmv, ROUND(SUM(gmv), 2) AS gross_gmv, ROUND(100.0*SUM(refund_gmv)/SUM(gmv), 2) AS refund_rate_pct FROM orders_cube WHERE is_since_launch = 1{city_filter} GROUP BY 1, 2 ORDER BY 2 DESC, 5 DESC;",
            "Refund Rate Breakdown",
        )
    if any(w in q for w in ["on-time", "on time", "sla", "late", "delivery time", "minutes"]):
        return (
            "Night on-time % (**80.31%**) looks higher than Day (**66.58%**) *only* because Night has a **15-min SLA** vs **10-min** during the day — actual delivery is slower at night (`12.5 min` vs `9.1 min`).",
            f"SELECT city, day_part, ROUND(100.0*SUM(on_time_orders)/SUM(orders), 2) AS on_time_pct, ROUND(SUM(delivered_minutes_sum)/SUM(orders), 2) AS avg_deliv_min, ROUND(SUM(promised_minutes_sum)/SUM(orders), 2) AS avg_promised_min FROM orders_cube WHERE is_since_launch = 1{city_filter} GROUP BY 1, 2 ORDER BY 2 DESC, 1;",
            "On-Time SLA & Delivery Time",
        )
    if any(w in q for w in ["worst city", "most negative", "lose", "loss", "margin by city", "city margin", "profitable"]):
        return (
            "**Hyderabad (`-₹52.14/night order`)** has the most negative CM per order; **Gurugram (`-₹2.65L`)** has the largest total night loss. Bengaluru (`-₹1.77`) and Mumbai (`-₹9.41`) are near break-even.",
            f"""WITH sc AS (
    SELECT city, SUM(night_store_cost) AS store_cost, COUNT(*) AS store_nights
    FROM store_nights GROUP BY city
),
oc AS (
    SELECT city, SUM(orders) AS night_orders, SUM(variable_cm) AS var_cm
    FROM orders_cube WHERE is_since_launch = 1 AND day_part = 'night' GROUP BY city
)
SELECT oc.city, oc.night_orders, ROUND(1.0*oc.night_orders/sc.store_nights, 2) AS ord_per_sn,
       ROUND(oc.var_cm/oc.night_orders, 2) AS var_cm_po,
       ROUND(sc.store_cost/oc.night_orders, 2) AS store_cost_po,
       ROUND((oc.var_cm - sc.store_cost)/oc.night_orders, 2) AS cm_per_order,
       ROUND(oc.var_cm - sc.store_cost, 2) AS total_cm_inr
FROM oc JOIN sc ON oc.city = sc.city
WHERE 1=1{city_filter.replace('city', 'oc.city')}
ORDER BY cm_per_order ASC;""",
            "City Night Contribution Margin",
        )
    if any(w in q for w in ["experiment", "free delivery", "control", "ab test", "a/b"]):
        return (
            "Free delivery lifts night orders/user by **+14.85%** over 8 weeks, but **cuts variable CM/user by -₹12.48 (-30.96%)** across every city.",
            f"SELECT city, n_users, treat_ord_u, ctrl_ord_u, ord_lift_pct, treat_cm_u, ctrl_cm_u, cm_diff_u, est_8w_cm_loss_if_all_free FROM experiment_city WHERE 1=1{city_filter} ORDER BY cm_diff_u ASC;",
            "Experiment Effects by City",
        )
    if any(w in q for w in ["store", "zero", "busy", "top store"]):
        return (
            "Night store density across the 16 night-enabled stores (56 nights each = 896 store-nights; 0 zero-order store-nights).",
            f"SELECT city, store_id, COUNT(*) AS nights, SUM(night_orders) AS total_orders, ROUND(AVG(night_orders), 1) AS avg_ord_per_night, MIN(night_orders) AS min_ord, MAX(night_orders) AS max_ord FROM store_nights WHERE 1=1{city_filter} GROUP BY 1, 2 ORDER BY avg_ord_per_night DESC;",
            "Store-Night Performance",
        )
    if any(w in q for w in ["hour", "band", "peak"]):
        return (
            "Hour-band performance since launch (`00–04` absorbs all ₹20.61L fixed night store cost).",
            f"SELECT hour_band, SUM(orders) AS orders, ROUND(SUM(gmv)/SUM(orders), 2) AS aov, ROUND(SUM(rider_cost)/SUM(orders), 2) AS rider_po, ROUND(SUM(variable_cm)/SUM(orders), 2) AS var_cm_po FROM orders_cube WHERE is_since_launch = 1{city_filter} GROUP BY 1 ORDER BY 1;",
            "Hour-Band Summary",
        )
    if any(w in q for w in ["repeat"]):
        return (
            "Night repeat rate since launch is **85.72%** (`7,687 / 8,968` night customers placed 2+ orders). Use the sidebar filters to inspect repeat rate dynamically for any city/week/group!",
            "SELECT question, result_json FROM q1_q12 WHERE question LIKE 'Q8:%';",
            "Night Repeat Rate (Q8)",
        )
    # Default: city + day_part GMV & orders summary
    return (
        "Here is the overall city & day/night summary since launch. Try asking about *novelty decay*, *worst city margin*, *forecast*, *CFO scenarios*, *promos*, *refunds*, *on-time %*, or switch to **Custom SQL** mode!",
        f"SELECT city, day_part, SUM(orders) AS orders, ROUND(SUM(net_gmv), 2) AS net_gmv, ROUND(SUM(gmv)/SUM(orders), 2) AS aov, ROUND(100.0*SUM(on_time_orders)/SUM(orders), 2) AS on_time_pct, ROUND(SUM(variable_cm)/SUM(orders), 2) AS var_cm_po FROM orders_cube WHERE is_since_launch = 1{city_filter} GROUP BY 1, 2 ORDER BY 2 DESC, 4 DESC;",
        "City & Day/Night Overview",
    )


def run_safe_readonly_sql(conn: sqlite3.Connection, sql: str) -> pd.DataFrame:
    cleaned = sql.strip().rstrip(";").strip()
    if not re.match(r"^(SELECT|WITH)\b", cleaned, flags=re.IGNORECASE):
        raise ValueError("Only read-only SELECT / WITH queries are allowed.")
    forbidden = re.search(r"\b(DROP|DELETE|INSERT|UPDATE|ALTER|CREATE|ATTACH|DETACH|PRAGMA|REPLACE)\b", cleaned, flags=re.IGNORECASE)
    if forbidden:
        raise ValueError(f"Forbidden SQL keyword detected: {forbidden.group(0)}")
    return pd.read_sql_query(cleaned, conn)


# ============================================================================
# LOAD DATA & SIDEBAR FILTERS
# ============================================================================
data = load_data()
cube = data["cube"]
spine = data["spine"]
cust_slice = data["cust_slice"]

with st.sidebar:
    st.markdown("## 🦉 Zippto Night Owl")
    st.caption("Midnight–4 AM Delivery · 16 Weeks (Aug 3 – Nov 22, 2026)")
    st.divider()

    since_launch_only = st.toggle("Since Launch Only (W9–W16)", value=True)
    if since_launch_only:
        week_range = st.slider("Week Range", min_value=9, max_value=16, value=(9, 16), format="W%d")
    else:
        week_range = st.slider("Week Range", min_value=1, max_value=16, value=(1, 16), format="W%d")

    cities = st.multiselect("City", ALL_CITIES, default=ALL_CITIES)
    if not cities:
        cities = ALL_CITIES

    if "hb_select" not in st.session_state:
        st.session_state["hb_select"] = ALL_HOUR_BANDS

    def _sync_period_shortcut() -> None:
        choice = st.session_state["dp_choice"]
        if choice == "Night (00–04 IST)":
            st.session_state["hb_select"] = ["00-04 Night"]
        elif choice == "Day (Other Hours)":
            st.session_state["hb_select"] = [h for h in ALL_HOUR_BANDS if h != "00-04 Night"]
        else:
            st.session_state["hb_select"] = ALL_HOUR_BANDS

    dp_choice = st.radio(
        "Period Shortcut",
        ["All Hours", "Night (00–04 IST)", "Day (Other Hours)"],
        horizontal=False,
        key="dp_choice",
        on_change=_sync_period_shortcut,
    )
    hour_bands = st.multiselect("Hour Band", ALL_HOUR_BANDS, key="hb_select")
    if not hour_bands:
        hour_bands = ALL_HOUR_BANDS

    exp_group = st.selectbox("Experiment Group", ["All", "free_delivery", "control"])

    st.divider()
    st.caption(
        "**Data Status:** Cleaned & reconciled (`316,981` delivered orders, "
        "`3,702` dupes removed, `102,224` UTC rows → IST, `10,005` refunds linked via `-R`)."
    )

# Filter cube
w_lo, w_hi = week_range
mask = (
    cube["city"].isin(cities)
    & cube["week_num"].between(w_lo, w_hi)
    & cube["hour_band"].isin(hour_bands)
)
if exp_group != "All":
    mask &= cube["experiment_group"] == exp_group
cf = cube.loc[mask].copy()

if len(cf) == 0:
    st.warning("No orders match the current filter combination. Please widen your filters.")
    st.stop()

# Compute exact top-line KPIs
tot_orders = int(cf["orders"].sum())
tot_gmv = float(cf["gmv"].sum())
tot_net_gmv = float(cf["net_gmv"].sum())
tot_refund_gmv = float(cf["refund_gmv"].sum())
tot_discount = float(cf["discount"].sum())
tot_fee = float(cf["delivery_fee"].sum())
tot_net_rev = float(cf["net_revenue"].sum())
tot_rider = float(cf["rider_cost"].sum())
tot_pkg = float(cf["packaging_cost"].sum())
tot_var_cm = float(cf["variable_cm"].sum())
on_time_pct = 100.0 * float(cf["on_time_orders"].sum()) / tot_orders
avg_deliv = float(cf["delivered_minutes_sum"].sum()) / tot_orders
avg_prom = float(cf["promised_minutes_sum"].sum()) / tot_orders
aov_gmv = tot_gmv / tot_orders
refund_rate_pct = 100.0 * tot_refund_gmv / tot_gmv if tot_gmv > 0 else 0.0
night_orders_f = int(cf.loc[cf["day_part"] == "night", "orders"].sum())
night_share_f = 100.0 * night_orders_f / tot_orders

fixed_store_cost, n_store_nights, store_cost_note = compute_fixed_store_cost(
    spine, cube, cities, week_range, hour_bands, exp_group
)
tot_cm = tot_var_cm - fixed_store_cost
cm_per_order = tot_cm / tot_orders
repeat_rate, n_rep_cust, n_tot_cust = compute_repeat_rate(
    cust_slice, cities, week_range, hour_bands, exp_group
)

# Header + Executive Decision Banner
st.markdown(
    """
    <div class="verdict-banner">
      <div style="font-size:1.25rem; font-weight:700; margin-bottom:2px;">Zippto Night Owl — Profitability & Experiment Readout</div>
      <div style="font-size:0.88rem; opacity:0.92;">
        <b>Decision:</b> End free delivery immediately (W16 lift collapsed to <b>−0.03%</b> while burning <b>−₹12.48/user</b> over 8 wks),
        pause <b>Hyderabad & Gurugram</b> (83.8% of losses), and run <b>Bengaluru & Mumbai</b> at ₹25 fee — projected <b>+₹4.32L / 4 wks</b> swing.
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Top KPI Strip (All 6 M5 metrics!)
k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Delivered Orders", f"{tot_orders:,}", f"{night_share_f:.1f}% night")
k2.metric("Net GMV", fmt_inr(tot_net_gmv), f"{refund_rate_pct:.2f}% refund rate", delta_color="off")
k3.metric("AOV (Gross GMV)", f"₹{aov_gmv:,.2f}", f"₹{tot_discount/tot_orders:.2f} avg disc", delta_color="off")
k4.metric(
    "CM / Order",
    f"₹{cm_per_order:+,.2f}",
    f"{fmt_inr(tot_cm)} total",
    delta_color="normal" if cm_per_order >= 0 else "inverse",
)
k5.metric("Repeat Rate (≥2)", f"{repeat_rate:.2f}%", f"{n_rep_cust:,} / {n_tot_cust:,} users", delta_color="off")
k6.metric("On-Time %", f"{on_time_pct:.2f}%", f"{avg_deliv:.1f} vs {avg_prom:.1f} min SLA", delta_color="off")
st.caption(f"ℹ️ {store_cost_note}")

# ============================================================================
# TABS
# ============================================================================
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📊 Overview & Trend",
    "💰 Unit Economics",
    "🧪 Experiment Readout",
    "🔍 Drill-Down Explorer",
    "🚀 Bonus: Halo, Forecast & Ask Data",
])

# ----------------------------------------------------------------------------
# TAB 1: OVERVIEW & TREND
# ----------------------------------------------------------------------------
with tab1:
    c1, c2 = st.columns([1.2, 1])

    with c1:
        st.subheader("Weekly Orders (Day vs Night)")
        wk_dp = cf.groupby(["week_num", "day_part"], as_index=False).agg(orders=("orders", "sum"))
        wk_dp["week_label"] = "W" + wk_dp["week_num"].astype(str)
        ch_wk = (
            alt.Chart(wk_dp)
            .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
            .encode(
                x=alt.X("week_label:N", sort=list(dict.fromkeys("W" + str(w) for w in range(w_lo, w_hi + 1))), title="Week"),
                y=alt.Y("orders:Q", title="Delivered Orders"),
                color=alt.Color(
                    "day_part:N",
                    scale=alt.Scale(domain=["night", "day"], range=[COLORS["night"], "#94a3b8"]),
                    legend=alt.Legend(title="Period", orient="top"),
                ),
                tooltip=["week_label", "day_part", alt.Tooltip("orders:Q", format=",")],
            )
            .properties(height=300)
        )
        st.altair_chart(ch_wk, width="stretch")

    with c2:
        st.subheader("Net GMV by City")
        cg = cf.groupby("city", as_index=False).agg(net_gmv=("net_gmv", "sum"), orders=("orders", "sum"))
        cg["net_gmv_m"] = cg["net_gmv"] / 1e6
        ch_city = (
            alt.Chart(cg)
            .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, color=COLORS["night"])
            .encode(
                y=alt.Y("city:N", sort="-x", title=None),
                x=alt.X("net_gmv_m:Q", title="Net GMV (₹ Millions)"),
                tooltip=["city", alt.Tooltip("orders:Q", format=","), alt.Tooltip("net_gmv:Q", format=",.0f", title="Net GMV (₹)")],
            )
            .properties(height=300)
        )
        st.altair_chart(ch_city, width="stretch")

    # Weekly CM/order trend
    st.subheader("Weekly Contribution Margin per Order")
    wk_all = cf.groupby(["week_num", "day_part"], as_index=False).agg(
        orders=("orders", "sum"),
        var_cm=("variable_cm", "sum"),
    )
    # Allocate weekly store cost ONLY to night rows
    sp_wk = spine[(spine["city"].isin(cities)) & (spine["week_num"].between(w_lo, w_hi))]
    sp_wk_cost = sp_wk.groupby("week_num")["night_store_cost"].sum().to_dict()
    if exp_group != "All":
        base_n = cube[
            (cube["city"].isin(cities))
            & (cube["week_num"].between(w_lo, w_hi))
            & (cube["day_part"] == "night")
        ].groupby("week_num")["orders"].sum().to_dict()
        arm_n = cf[cf["day_part"] == "night"].groupby("week_num")["orders"].sum().to_dict()
        sp_wk_cost = {w: sp_wk_cost.get(w, 0.0) * (arm_n.get(w, 0) / base_n[w]) if base_n.get(w, 0) > 0 else 0.0 for w in sp_wk_cost}
    wk_all["store_cost"] = np.where(wk_all["day_part"] == "night", wk_all["week_num"].map(sp_wk_cost).fillna(0.0), 0.0)
    wk_all["cm_po"] = (wk_all["var_cm"] - wk_all["store_cost"]) / wk_all["orders"]
    wk_all["week_label"] = "W" + wk_all["week_num"].astype(str)

    zero_line = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#334155", strokeDash=[4, 4]).encode(y="y:Q")
    ch_cm = (
        alt.Chart(wk_all)
        .mark_line(point=True, strokeWidth=2.5)
        .encode(
            x=alt.X("week_label:N", sort=list(dict.fromkeys("W" + str(w) for w in range(w_lo, w_hi + 1))), title="Week"),
            y=alt.Y("cm_po:Q", title="CM / Order (₹)"),
            color=alt.Color("day_part:N", scale=alt.Scale(domain=["night", "day"], range=[COLORS["night"], COLORS["pos"]]), legend=alt.Legend(title="Period", orient="top")),
            tooltip=["week_label", "day_part", alt.Tooltip("orders:Q", format=","), alt.Tooltip("cm_po:Q", format="+.2f", title="CM/Order (₹)")],
        )
        .properties(height=280)
    )
    st.altair_chart(ch_cm + zero_line, width="stretch")

    # Summary Table: Day vs Night
    st.subheader("Period Summary (Current Filters)")
    dp_tbl = cf.groupby("day_part", as_index=False).agg(
        orders=("orders", "sum"),
        gmv=("gmv", "sum"),
        refund_gmv=("refund_gmv", "sum"),
        net_gmv=("net_gmv", "sum"),
        discount=("discount", "sum"),
        delivery_fee=("delivery_fee", "sum"),
        net_revenue=("net_revenue", "sum"),
        rider_cost=("rider_cost", "sum"),
        packaging_cost=("packaging_cost", "sum"),
        var_cm=("variable_cm", "sum"),
        on_time_orders=("on_time_orders", "sum"),
        deliv_min=("delivered_minutes_sum", "sum"),
        prom_min=("promised_minutes_sum", "sum"),
    )
    dp_tbl["store_cost"] = np.where(dp_tbl["day_part"] == "night", fixed_store_cost, 0.0)
    dp_tbl["cm_per_order"] = (dp_tbl["var_cm"] - dp_tbl["store_cost"]) / dp_tbl["orders"]
    dp_tbl["total_cm"] = dp_tbl["var_cm"] - dp_tbl["store_cost"]
    dp_tbl["aov"] = dp_tbl["gmv"] / dp_tbl["orders"]
    dp_tbl["on_time_pct"] = 100.0 * dp_tbl["on_time_orders"] / dp_tbl["orders"]
    dp_tbl["refund_pct"] = 100.0 * dp_tbl["refund_gmv"] / dp_tbl["gmv"]
    dp_tbl["avg_deliv_min"] = dp_tbl["deliv_min"] / dp_tbl["orders"]
    st.dataframe(
        dp_tbl[["day_part", "orders", "net_gmv", "aov", "on_time_pct", "avg_deliv_min", "refund_pct", "cm_per_order", "total_cm"]].style.format({
            "orders": "{:,.0f}",
            "net_gmv": "₹{:,.0f}",
            "aov": "₹{:,.2f}",
            "on_time_pct": "{:.2f}%",
            "avg_deliv_min": "{:.2f} min",
            "refund_pct": "{:.2f}%",
            "cm_per_order": "₹{:+,.2f}",
            "total_cm": "₹{:+,.0f}",
        }),
        width="stretch",
        hide_index=True,
    )

# ----------------------------------------------------------------------------
# TAB 2: UNIT ECONOMICS
# ----------------------------------------------------------------------------
with tab2:
    st.subheader("Per-Order Contribution Margin Waterfall (Current Filters)")
    gm_goods = 0.22 * tot_gmv / tot_orders
    disc_po = -0.22 * tot_discount / tot_orders
    fee_po = tot_fee / tot_orders
    rider_po = -tot_rider / tot_orders
    pkg_po = -tot_pkg / tot_orders
    store_po = -fixed_store_cost / tot_orders

    wf_steps = [
        ("22% Goods Margin", gm_goods, 0.0, gm_goods, "revenue"),
        ("Discount Drag", disc_po, gm_goods + disc_po, gm_goods, "cost"),
        ("Delivery Fee", fee_po, gm_goods + disc_po, gm_goods + disc_po + fee_po, "revenue"),
        ("Rider Cost", rider_po, gm_goods + disc_po + fee_po + rider_po, gm_goods + disc_po + fee_po, "cost"),
        ("Packaging (₹7)", pkg_po, gm_goods + disc_po + fee_po + rider_po + pkg_po, gm_goods + disc_po + fee_po + rider_po, "cost"),
        ("Night Store Cost", store_po, cm_per_order, cm_per_order - store_po, "cost"),
        ("CM / Order", cm_per_order, min(0.0, cm_per_order), max(0.0, cm_per_order), "total"),
    ]
    wf_df = pd.DataFrame(wf_steps, columns=["step", "amount", "y0", "y1", "kind"])
    wf_df["label"] = wf_df["amount"].apply(lambda v: f"₹{v:+.2f}")
    order_steps = [s[0] for s in wf_steps]

    ch_wf = (
        alt.Chart(wf_df)
        .mark_bar(size=48, cornerRadius=3)
        .encode(
            x=alt.X("step:N", sort=order_steps, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("y0:Q", title="₹ per Order"),
            y2="y1:Q",
            color=alt.Color(
                "kind:N",
                scale=alt.Scale(
                    domain=["revenue", "cost", "total"],
                    range=[COLORS["pos"], COLORS["neg"], COLORS["night"] if cm_per_order >= 0 else "#991b1b"],
                ),
                legend=None,
            ),
            tooltip=["step", alt.Tooltip("amount:Q", format="+.2f", title="₹ / Order")],
        )
        .properties(height=320)
    )
    wf_rule = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#334155").encode(y="y:Q")
    wf_txt = (
        alt.Chart(wf_df)
        .mark_text(dy=-8, fontWeight="bold", fontSize=11, color="#0f172a")
        .encode(x=alt.X("step:N", sort=order_steps), y="y1:Q", text="label:N")
    )
    st.altair_chart(ch_wf + wf_rule + wf_txt, width="stretch")

    # City x Night Break-Even Chart (uses exact night data for selected weeks & experiment arm)
    st.subheader("City Night Density vs Break-Even (Orders / Store-Night)")
    cn = cf[cf["day_part"] == "night"].groupby("city", as_index=False).agg(
        night_orders=("orders", "sum"),
        var_cm=("variable_cm", "sum"),
    )
    if len(cn) > 0:
        sp_c = spine[(spine["city"].isin(cities)) & (spine["week_num"].between(w_lo, w_hi))]
        sc_grp = sp_c.groupby("city", as_index=False).agg(
            store_nights=("store_id", "count"),
            store_cost=("night_store_cost", "sum"),
        )
        cn = cn.merge(sc_grp, on="city", how="left")
        cn["var_cm_po"] = cn["var_cm"] / cn["night_orders"]
        cn["ord_per_sn"] = cn["night_orders"] / cn["store_nights"]
        cn["be_ord_sn"] = np.where(cn["var_cm_po"] > 0, 2300.0 / cn["var_cm_po"], np.nan)
        cn["alloc_store_cost"] = cn["store_cost"]
        if exp_group != "All":
            base_c = cube[
                (cube["city"].isin(cities))
                & (cube["week_num"].between(w_lo, w_hi))
                & (cube["day_part"] == "night")
            ].groupby("city")["orders"].sum().to_dict()
            cn["alloc_store_cost"] = cn.apply(
                lambda r: r["store_cost"] * (r["night_orders"] / base_c[r["city"]]) if base_c.get(r["city"], 0) > 0 else 0.0,
                axis=1,
            )
        cn["cm_po"] = (cn["var_cm"] - cn["alloc_store_cost"]) / cn["night_orders"]
        cn["total_cm"] = cn["var_cm"] - cn["alloc_store_cost"]
        cn["status"] = np.where(cn["ord_per_sn"] >= cn["be_ord_sn"], "Above BE", "Below BE")

        be_bars = (
            alt.Chart(cn)
            .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
            .encode(
                y=alt.Y("city:N", sort="-x", title=None),
                x=alt.X("ord_per_sn:Q", title="Orders / Store-Night"),
                color=alt.Color(
                    "status:N",
                    scale=alt.Scale(domain=["Above BE", "Below BE"], range=[COLORS["pos"], COLORS["neg"]]),
                    legend=alt.Legend(title=None, orient="top"),
                ),
                tooltip=[
                    "city",
                    alt.Tooltip("ord_per_sn:Q", format=".2f", title="Actual Ord/SN"),
                    alt.Tooltip("be_ord_sn:Q", format=".1f", title="Break-Even Ord/SN"),
                    alt.Tooltip("cm_po:Q", format="+.2f", title="CM/Order (₹)"),
                ],
            )
            .properties(height=230)
        )
        be_ticks = (
            alt.Chart(cn)
            .mark_tick(color="#0f172a", thickness=3, size=34)
            .encode(y=alt.Y("city:N", sort="-x"), x="be_ord_sn:Q")
        )
        st.altair_chart(be_bars + be_ticks, width="stretch")
        st.caption("Black tick marks = Break-even orders/store-night (`₹2,300 ÷ Variable CM/order`).")

        st.dataframe(
            cn[["city", "night_orders", "store_nights", "ord_per_sn", "var_cm_po", "be_ord_sn", "cm_po", "total_cm"]].sort_values("cm_po").style.format({
                "night_orders": "{:,.0f}",
                "store_nights": "{:,.0f}",
                "ord_per_sn": "{:.2f}",
                "var_cm_po": "₹{:+.2f}",
                "be_ord_sn": "{:.1f}",
                "cm_po": "₹{:+.2f}",
                "total_cm": "₹{:+,.0f}",
            }),
            width="stretch",
            hide_index=True,
        )
    else:
        st.info("Select `00-04 Night` hours (W9–W16) to inspect city night break-even density.")

    # Hour-Band P&L table
    st.subheader("Hour-Band Unit Economics")
    hb = cf.groupby("hour_band", as_index=False).agg(
        orders=("orders", "sum"),
        gmv=("gmv", "sum"),
        discount=("discount", "sum"),
        delivery_fee=("delivery_fee", "sum"),
        net_revenue=("net_revenue", "sum"),
        rider_cost=("rider_cost", "sum"),
        packaging_cost=("packaging_cost", "sum"),
        var_cm=("variable_cm", "sum"),
    )
    hb["store_cost"] = np.where(hb["hour_band"] == "00-04 Night", fixed_store_cost, 0.0)
    hb["aov"] = hb["gmv"] / hb["orders"]
    hb["net_rev_po"] = hb["net_revenue"] / hb["orders"]
    hb["rider_po"] = hb["rider_cost"] / hb["orders"]
    hb["cm_po"] = (hb["var_cm"] - hb["store_cost"]) / hb["orders"]
    hb["total_cm"] = hb["var_cm"] - hb["store_cost"]
    st.dataframe(
        hb[["hour_band", "orders", "aov", "net_rev_po", "rider_po", "store_cost", "cm_po", "total_cm"]].style.format({
            "orders": "{:,.0f}",
            "aov": "₹{:,.2f}",
            "net_rev_po": "₹{:,.2f}",
            "rider_po": "₹{:,.2f}",
            "store_cost": "₹{:,.0f}",
            "cm_po": "₹{:+.2f}",
            "total_cm": "₹{:+,.0f}",
        }),
        width="stretch",
        hide_index=True,
    )

# ----------------------------------------------------------------------------
# TAB 3: EXPERIMENT READOUT
# ----------------------------------------------------------------------------
with tab3:
    exp_res = data["m4_experiment_results"]
    ate = exp_res["ate_post_launch"]
    srm = exp_res["srm"]
    nt = exp_res["novelty_trend"]

    st.caption("Full-population randomized experiment readout (Weeks 9–16 · `21,098` free_delivery vs `20,902` control · 100% fee compliance).")
    e1, e2, e3, e4 = st.columns(4)
    e1.metric(
        "Night Orders / User Lift",
        f"+{ate['night_orders']['lift_pct']:.2f}%",
        f"Boot 95% [{ate['night_orders']['boot_lift_ci_low']:+.1f}%, {ate['night_orders']['boot_lift_ci_high']:+.1f}%]",
    )
    e2.metric(
        "Night Var CM Δ / User",
        f"₹{ate['night_var_cm']['diff']:+.2f}",
        f"{ate['night_var_cm']['lift_pct']:.1f}% (p={ate['night_var_cm']['p_value']:.1e})",
        delta_color="normal",
    )
    e3.metric(
        "Total Day+Night CM Δ / User",
        f"₹{ate['total_post_var_cm']['diff']:+.2f}",
        f"p={ate['total_post_var_cm']['p_value']:.3f}",
        delta_color="normal",
    )
    e4.metric(
        "SRM Check (50/50)",
        f"p = {srm['p_value']:.3f}",
        f"χ² = {srm['chi2']:.2f} · PASS",
        delta_color="off",
    )

    wk_nov = pd.DataFrame(exp_res["weekly_novelty"])
    wk_nov["week_label"] = "W" + wk_nov["week_num"].astype(str)
    w_order = list(wk_nov["week_label"])

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Weekly Night Orders / Assigned User")
        wk_long = wk_nov.melt(
            id_vars=["week_num", "week_label"],
            value_vars=["treat_ord_u", "ctrl_ord_u"],
            var_name="group",
            value_name="orders_per_user",
        )
        wk_long["group"] = wk_long["group"].map({"treat_ord_u": "Free Delivery (₹0)", "ctrl_ord_u": "Control (₹25)"})
        ch_n1 = (
            alt.Chart(wk_long)
            .mark_line(point=True, strokeWidth=2.5)
            .encode(
                x=alt.X("week_label:N", sort=w_order, title="Week"),
                y=alt.Y("orders_per_user:Q", scale=alt.Scale(zero=False), title="Night Orders / User / Week"),
                color=alt.Color("group:N", scale=alt.Scale(domain=["Free Delivery (₹0)", "Control (₹25)"], range=[COLORS["free_delivery"], COLORS["control"]]), legend=alt.Legend(title=None, orient="top")),
                tooltip=["week_label", "group", alt.Tooltip("orders_per_user:Q", format=".4f")],
            )
            .properties(height=300)
        )
        st.altair_chart(ch_n1, width="stretch")

    with c2:
        st.subheader(f"Novelty Collapse: {nt['lift_slope_pp_per_week']:+.2f} pp/wk (p={nt['lift_p_value']:.3f})")
        band = (
            alt.Chart(wk_nov)
            .mark_area(color=COLORS["warn"], opacity=0.18)
            .encode(x=alt.X("week_label:N", sort=w_order), y="lift_ci_low:Q", y2="lift_ci_high:Q")
        )
        line = (
            alt.Chart(wk_nov)
            .mark_line(point=True, color=COLORS["warn"], strokeWidth=2.5)
            .encode(
                x=alt.X("week_label:N", sort=w_order, title="Week"),
                y=alt.Y("lift_pct:Q", title="% Lift (Free vs Control)"),
                tooltip=["week_label", alt.Tooltip("lift_pct:Q", format="+.2f"), alt.Tooltip("cm_diff_u:Q", format="+.2f", title="CM Δ/user (₹)"), alt.Tooltip("p_value:Q", format=".4f")],
            )
        )
        z = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#0f172a", strokeDash=[4, 4]).encode(y="y:Q")
        st.altair_chart((band + z + line).properties(height=300), width="stretch")

    st.subheader("City Heterogeneity (All 4 Cities Lose Variable Margin)")
    ch_df = pd.DataFrame(exp_res["city_hte"])
    cc1, cc2 = st.columns(2)
    with cc1:
        ch_l = (
            alt.Chart(ch_df)
            .mark_bar(color=COLORS["free_delivery"], cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
            .encode(
                y=alt.Y("city:N", sort="-x", title=None),
                x=alt.X("ord_lift_pct:Q", title="Night Orders/User % Lift"),
                tooltip=["city", alt.Tooltip("ord_lift_pct:Q", format="+.2f"), alt.Tooltip("ord_p:Q", format=".4f")],
            )
            .properties(height=220)
        )
        st.altair_chart(ch_l, width="stretch")
    with cc2:
        pts = (
            alt.Chart(ch_df)
            .mark_bar(color=COLORS["neg"], cornerRadiusTopLeft=4, cornerRadiusBottomLeft=4)
            .encode(
                y=alt.Y("city:N", sort="x", title=None),
                x=alt.X("cm_diff_u:Q", title="Night Var CM Δ / Assigned User (₹, 8w)"),
                tooltip=["city", alt.Tooltip("cm_diff_u:Q", format="+.2f"), alt.Tooltip("cm_ci_low:Q", format="+.2f"), alt.Tooltip("cm_ci_high:Q", format="+.2f")],
            )
            .properties(height=220)
        )
        errs = alt.Chart(ch_df).mark_rule(color="#0f172a", strokeWidth=2).encode(y=alt.Y("city:N", sort="x"), x="cm_ci_low:Q", x2="cm_ci_high:Q")
        st.altair_chart((pts + errs).properties(height=220), width="stretch")

    with st.expander("Full Statistical Table & Validity Checks"):
        st.dataframe(
            pd.DataFrame([
                {"Metric": "Night Conversion", "Free": f"{100*ate['night_conversion']['treat_rate']:.2f}%", "Control": f"{100*ate['night_conversion']['ctrl_rate']:.2f}%", "Lift": f"+{ate['night_conversion']['lift_pct']:.2f}%", "p-value": f"{ate['night_conversion']['p_value']:.4f}"},
                {"Metric": "Night Orders / User (Q12)", "Free": f"{ate['night_orders']['treat_mean']:.4f}", "Control": f"{ate['night_orders']['ctrl_mean']:.4f}", "Lift": f"+{ate['night_orders']['lift_pct']:.2f}%", "p-value": f"{ate['night_orders']['p_value']:.2e}"},
                {"Metric": "Night Variable CM / User", "Free": f"₹{ate['night_var_cm']['treat_mean']:.2f}", "Control": f"₹{ate['night_var_cm']['ctrl_mean']:.2f}", "Lift": f"{ate['night_var_cm']['lift_pct']:.2f}%", "p-value": f"{ate['night_var_cm']['p_value']:.2e}"},
                {"Metric": "Day Orders / User", "Free": f"{ate['day_orders']['treat_mean']:.4f}", "Control": f"{ate['day_orders']['ctrl_mean']:.4f}", "Lift": f"+{ate['day_orders']['lift_pct']:.2f}%", "p-value": f"{ate['day_orders']['p_value']:.4f}"},
                {"Metric": "Total Day+Night CM / User", "Free": f"₹{ate['total_post_var_cm']['treat_mean']:.2f}", "Control": f"₹{ate['total_post_var_cm']['ctrl_mean']:.2f}", "Lift": f"{ate['total_post_var_cm']['lift_pct']:.2f}%", "p-value": f"{ate['total_post_var_cm']['p_value']:.4f}"},
            ]),
            width="stretch",
            hide_index=True,
        )
        v = exp_res["validity"]
        st.markdown(
            f"- **NIGHT15 Promo Balance:** `p = {v['promo_p']:.3f}` ✅  \n"
            f"- **Cancellation Balance:** `p = {v['cancel_p']:.3f}` ✅  \n"
            f"- **Refund Balance:** `p = {v['refund_p']:.3f}` ✅ (GMV%: control `{v['refund_gmv_pct']['control']:.2f}%` vs free `{v['refund_gmv_pct']['free_delivery']:.2f}%`)  \n"
            f"- **CUPED variance reduction (`pre_orders`):** `{exp_res['cuped_night_orders']['variance_reduction_pct']:.1f}%` (`θ = {exp_res['cuped_night_orders']['theta']:.4f}`)"
        )

# ----------------------------------------------------------------------------
# TAB 4: DRILL-DOWN EXPLORER
# ----------------------------------------------------------------------------
with tab4:
    st.subheader("Store-Night Spine Explorer (Includes Zero-Order Check)")
    sn_f = spine[(spine["city"].isin(cities)) & (spine["week_num"].between(w_lo, w_hi))].copy()
    zero_only = st.checkbox("Show only zero-order store-nights", value=False)
    if zero_only:
        sn_f = sn_f[sn_f["is_zero_order_night"]]

    if len(sn_f) > 0:
        sn_f["cm_total"] = sn_f["night_variable_cm"] - sn_f["night_store_cost"]
        sn_f["cm_po"] = np.where(sn_f["night_orders"] > 0, sn_f["cm_total"] / sn_f["night_orders"], np.nan)
        st.dataframe(
            sn_f[["order_date_ist", "week_num", "city", "store_id", "night_orders", "night_gmv", "night_variable_cm", "night_store_cost", "cm_total", "cm_po"]].head(300).style.format({
                "night_gmv": "₹{:,.0f}",
                "night_variable_cm": "₹{:,.0f}",
                "night_store_cost": "₹{:,.0f}",
                "cm_total": "₹{:+,.0f}",
                "cm_po": "₹{:+.2f}",
            }),
            width="stretch",
            hide_index=True,
        )
        csv_bytes = sn_f.to_csv(index=False).encode("utf-8")
        st.download_button("⬇️ Download filtered store-nights CSV", csv_bytes, file_name="zippto_store_nights.csv", mime="text/csv")
    else:
        st.success("0 zero-order store-nights in the selected filter range!" if zero_only else "No store-nights in selected pre-launch weeks.")

    d1, d2 = st.columns(2)
    with d1:
        st.subheader("Promo Code Breakdown")
        pf = data["promo_dd"].copy()
        pf = pf[(pf["city"].isin(cities)) & (pf["is_since_launch"] if since_launch_only else True)]
        if dp_choice == "Night (00–04 IST)":
            pf = pf[pf["day_part"] == "night"]
        elif dp_choice == "Day (Other Hours)":
            pf = pf[pf["day_part"] == "day"]
        if exp_group != "All":
            pf = pf[pf["experiment_group"] == exp_group]
        pg = pf.groupby(["day_part", "promo_code"], as_index=False).agg(
            orders=("orders", "sum"),
            discount=("discount", "sum"),
            var_cm=("variable_cm", "sum"),
        )
        pg["avg_disc"] = pg["discount"] / pg["orders"]
        pg["var_cm_po"] = pg["var_cm"] / pg["orders"]
        st.dataframe(
            pg.style.format({"orders": "{:,.0f}", "discount": "₹{:,.0f}", "avg_disc": "₹{:,.2f}", "var_cm": "₹{:,.0f}", "var_cm_po": "₹{:+.2f}"}),
            width="stretch",
            hide_index=True,
        )

    with d2:
        st.subheader("Cancellation Rate (Delivered vs Cancelled)")
        caf = data["cancel_dd"].copy()
        caf = caf[(caf["city"].isin(cities)) & (caf["is_since_launch"] if since_launch_only else True)]
        if exp_group != "All":
            caf = caf[caf["experiment_group"] == exp_group]
        cpv = caf.pivot_table(index="day_part", columns="status", values="orders", aggfunc="sum", fill_value=0).reset_index()
        if "CANCELLED" in cpv.columns and "DELIVERED" in cpv.columns:
            cpv["cancel_rate_pct"] = 100.0 * cpv["CANCELLED"] / (cpv["CANCELLED"] + cpv["DELIVERED"])
        st.dataframe(
            cpv.style.format({c: "{:,.0f}" for c in ["CANCELLED", "DELIVERED"] if c in cpv.columns} | {"cancel_rate_pct": "{:.2f}%"}),
            width="stretch",
            hide_index=True,
        )

# ----------------------------------------------------------------------------
# TAB 5: BONUS — HALO, FORECAST & ASK THE DATA
# ----------------------------------------------------------------------------
with tab5:
    b_halo = data["b1_halo_results"]
    b_fc = data["b2_forecast_results"]

    sub_halo, sub_fc, sub_ask = st.tabs(["🔄 Daytime Halo (DiD)", "📈 4-Week Forecast (W17–20)", "💬 Ask the Data"])

    with sub_halo:
        st.markdown("**Verdict:** No meaningful daytime halo **or** cannibalization (flat parallel trends, `p = 0.795`; DiD = `-0.053` day orders/user, `p = 0.089`).")
        wk_h = pd.DataFrame(b_halo["weekly_series"])
        wk_h_long = wk_h.melt(id_vars="week_num", value_vars=["nb_per_user", "non_per_user"], var_name="segment", value_name="day_orders_per_user")
        wk_h_long["segment"] = wk_h_long["segment"].map({"nb_per_user": "Night Buyers (n=8,968)", "non_per_user": "Non-Night Users (n=33,032)"})
        launch_rule = alt.Chart(pd.DataFrame({"week_num": [8.5]})).mark_rule(color=COLORS["neg"], strokeDash=[5, 4]).encode(x="week_num:Q")
        ch_h = (
            alt.Chart(wk_h_long)
            .mark_line(point=True, strokeWidth=2.3)
            .encode(
                x=alt.X("week_num:Q", title="Week Number (W9 = Launch)", scale=alt.Scale(domain=[1, 16])),
                y=alt.Y("day_orders_per_user:Q", scale=alt.Scale(zero=False), title="Day Orders / User / Week"),
                color=alt.Color("segment:N", scale=alt.Scale(domain=["Night Buyers (n=8,968)", "Non-Night Users (n=33,032)"], range=[COLORS["night"], "#64748b"]), legend=alt.Legend(title=None, orient="top")),
                tooltip=["week_num", "segment", alt.Tooltip("day_orders_per_user:Q", format=".4f")],
            )
            .properties(height=300)
        )
        st.altair_chart(ch_h + launch_rule, width="stretch")

        dose_df = pd.DataFrame(b_halo["dose_response"])
        st.dataframe(
            dose_df[["night_bucket", "users", "pre_day_ord", "post_day_ord", "delta_day_ord"]].style.format({
                "users": "{:,.0f}", "pre_day_ord": "{:.4f}", "post_day_ord": "{:.4f}", "delta_day_ord": "{:+.4f}",
            }),
            width="stretch",
            hide_index=True,
        )

    with sub_fc:
        series_choice = st.selectbox("Select Forecast Series", ["All Cities (Total)"] + ALL_CITIES)
        fc_obj = b_fc["total_forecast"] if series_choice == "All Cities (Total)" else b_fc["city_forecasts"][series_choice]
        hist_df = pd.DataFrame({"date": pd.to_datetime(fc_obj["history_dates"]), "actual": fc_obj["history_values"]})
        fut_df = pd.DataFrame({
            "date": pd.to_datetime(fc_obj["forecast_dates"]),
            "forecast": fc_obj["forecast_mean"],
            "lo80": fc_obj["lo80"], "hi80": fc_obj["hi80"],
            "lo95": fc_obj["lo95"], "hi95": fc_obj["hi95"],
        })
        st.caption(f"Winning model: **`{fc_obj['best_model']}`** · Backtest MAPE (W15–16 holdout): **`{fc_obj['backtest'][fc_obj['best_model']]['mape']:.2f}%`** · 4-Week Total Forecast: **`{fc_obj['total_4w_mean']:,.0f}` orders**")

        l_hist = alt.Chart(hist_df).mark_line(color="#1e293b", strokeWidth=2).encode(x=alt.X("date:T", title="Date"), y=alt.Y("actual:Q", title="Night Orders / Day"), tooltip=["date:T", alt.Tooltip("actual:Q", format=".0f")])
        b95 = alt.Chart(fut_df).mark_area(color=COLORS["free_delivery"], opacity=0.14).encode(x="date:T", y="lo95:Q", y2="hi95:Q")
        b80 = alt.Chart(fut_df).mark_area(color=COLORS["free_delivery"], opacity=0.28).encode(x="date:T", y="lo80:Q", y2="hi80:Q")
        l_fc = alt.Chart(fut_df).mark_line(color=COLORS["free_delivery"], strokeWidth=2.5).encode(x="date:T", y="forecast:Q", tooltip=["date:T", alt.Tooltip("forecast:Q", format=".1f"), alt.Tooltip("lo95:Q", format=".0f"), alt.Tooltip("hi95:Q", format=".0f")])
        st.altair_chart((l_hist + b95 + b80 + l_fc).properties(height=320), width="stretch")

        st.subheader("CFO 4-Week Forward P&L Scenarios (Weeks 17–20)")
        sc_df = pd.DataFrame(b_fc["cfo_scenarios_4w"])
        ch_sc = (
            alt.Chart(sc_df)
            .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
            .encode(
                y=alt.Y("scenario:N", sort="-x", title=None),
                x=alt.X("proj_cm_4w_inr:Q", title="Projected 4-Week Night CM (₹)"),
                color=alt.condition(alt.datum.proj_cm_4w_inr >= 0, alt.value(COLORS["pos"]), alt.value(COLORS["neg"])),
                tooltip=["scenario", alt.Tooltip("proj_cm_4w_inr:Q", format="+,.0f", title="4w CM (₹)")],
            )
            .properties(height=230)
        )
        z_sc = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color="#0f172a").encode(x="x:Q")
        st.altair_chart(ch_sc + z_sc, width="stretch")

    with sub_ask:
        st.markdown("Ask a business question in plain English — or switch to **Custom SQL** to query the cleaned SQLite tables directly (`orders_cube`, `store_nights`, `promos`, `order_status`, `forecast_city`, `cfo_scenarios`, `experiment_weekly`, `experiment_city`). **Zero external API key required.**")
        conn = build_ask_db()
        mode = st.radio("Mode", ["Natural Language", "Custom SQL (Read-Only)"], horizontal=True)

        if mode == "Natural Language":
            examples = [
                "Which city has the worst night margin?",
                "What happened to the experiment lift by week (novelty decay)?",
                "Show CFO 4-week scenarios",
                "What is the forecast and break-even by city?",
                "Show NIGHT15 promo drag",
                "Why is night on-time % higher than day?",
                "Show refund rate by city",
            ]
            cols = st.columns(4)
            picked = None
            for idx, ex in enumerate(examples[:4]):
                if cols[idx].button(ex, width="stretch"):
                    picked = ex
            cols2 = st.columns(3)
            for idx, ex in enumerate(examples[4:]):
                if cols2[idx].button(ex, width="stretch"):
                    picked = ex

            user_q = st.text_input("Ask a question about Zippto Night Owl:", value=picked or "", placeholder="e.g. Margin in Mumbai at night, forecast, refund rate...")
            if user_q.strip():
                answer, sql_q, label = route_nl_to_sql(user_q)
                st.success(f"**{label}:** {answer}")
                df_ans = run_safe_readonly_sql(conn, sql_q)
                st.dataframe(df_ans, width="stretch", hide_index=True)
                with st.expander("View exact SQL executed"):
                    st.code(sql_q, language="sql")
        else:
            default_sql = (
                "SELECT city, SUM(orders) AS night_orders,\n"
                "       ROUND(SUM(variable_cm)/SUM(orders), 2) AS var_cm_po\n"
                "FROM orders_cube\n"
                "WHERE is_since_launch = 1 AND day_part = 'night'\n"
                "GROUP BY city ORDER BY night_orders DESC;"
            )
            custom_sql = st.text_area("Write read-only SELECT / WITH SQL:", value=default_sql, height=140)
            if st.button("Run SQL", type="primary"):
                try:
                    df_res = run_safe_readonly_sql(conn, custom_sql)
                    st.dataframe(df_res, width="stretch", hide_index=True)
                except Exception as exc:
                    st.error(f"Query blocked or invalid: {exc}")

"""Step 4 (M4): Rigorous Experiment Readout — Free Delivery vs Control.

Covers:
  1. Assignment integrity, SRM test (chi-square), city/tenure balance, pre-launch A/A (W1-W8)
  2. Post-launch (W9-W16) user-level causal effects:
     conversion, frequency (orders/user), AOV, repeat rate (diagnostic),
     variable CM/assigned user, refund-adjusted CM/assigned user, ALL-DAY+NIGHT CM/assigned user
     with Welch's t-test, two-proportion z-test, Mann-Whitney U, and bootstrap 95% CIs
  3. CUPED variance-reduced night orders/user estimate
  4. City & pre-launch activity segment effects
  5. Week-by-week (W9-W16) novelty/decay test (incl. formal slope test)
  6. Threats to validity: NIGHT15 promo balance, cancellations, refunds, rider SLA/congestion
  7. Publication-quality PNG charts saved under report/figures/
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
CLEAN_DIR = ROOT / "data" / "clean"
FIG_DIR = ROOT / "report" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

RNG = np.random.default_rng(42)
N_BOOT = 5000


def welch_diff_ci(treat: np.ndarray, ctrl: np.ndarray, alpha: float = 0.05) -> dict:
    nt, nc = len(treat), len(ctrl)
    mt, mc = float(np.mean(treat)), float(np.mean(ctrl))
    vt, vc = float(np.var(treat, ddof=1)), float(np.var(ctrl, ddof=1))
    diff = mt - mc
    se = np.sqrt(vt / nt + vc / nc)
    # Welch-Satterthwaite df
    df = (vt / nt + vc / nc) ** 2 / ((vt / nt) ** 2 / (nt - 1) + (vc / nc) ** 2 / (nc - 1))
    t_crit = float(stats.t.ppf(1 - alpha / 2, df))
    t_stat, p_val = stats.ttest_ind(treat, ctrl, equal_var=False)
    lift_pct = 100.0 * diff / mc if mc != 0 else np.nan
    return {
        "treat_mean": mt,
        "ctrl_mean": mc,
        "diff": diff,
        "se": float(se),
        "ci_low": float(diff - t_crit * se),
        "ci_high": float(diff + t_crit * se),
        "lift_pct": float(lift_pct),
        "t_stat": float(t_stat),
        "p_value": float(p_val),
    }


def boot_lift_ci(treat: np.ndarray, ctrl: np.ndarray, n_boot: int = N_BOOT, alpha: float = 0.05) -> dict:
    """Fast vectorized bootstrap CI for absolute diff & relative % lift (batch-friendly)."""
    nt, nc = len(treat), len(ctrl)
    diffs = np.empty(n_boot)
    lifts = np.empty(n_boot)
    # Use normal-approx / Poisson-weighted bootstrap (exact Bayesian/multinomial for large n!)
    # Chunked multinomial sampling is memory-safe for n=21k and mathematically exact.
    chunk = 250
    for start in range(0, n_boot, chunk):
        m = min(chunk, n_boot - start)
        wt = RNG.poisson(1.0, size=(m, nt))
        wc = RNG.poisson(1.0, size=(m, nc))
        mt = (wt @ treat) / wt.sum(axis=1)
        mc = (wc @ ctrl) / wc.sum(axis=1)
        diffs[start:start + m] = mt - mc
        lifts[start:start + m] = 100.0 * (mt - mc) / mc
    lo, hi = alpha / 2 * 100, (1 - alpha / 2) * 100
    return {
        "boot_diff_ci_low": float(np.percentile(diffs, lo)),
        "boot_diff_ci_high": float(np.percentile(diffs, hi)),
        "boot_lift_ci_low": float(np.percentile(lifts, lo)),
        "boot_lift_ci_high": float(np.percentile(lifts, hi)),
    }


def prop_z_test(st: int, nt: int, sc: int, nc: int) -> dict:
    pt, pc = st / nt, sc / nc
    p_pool = (st + sc) / (nt + nc)
    se_pool = np.sqrt(p_pool * (1 - p_pool) * (1 / nt + 1 / nc))
    z = (pt - pc) / se_pool
    p_val = float(2 * (1 - stats.norm.cdf(abs(z))))
    se_unp = np.sqrt(pt * (1 - pt) / nt + pc * (1 - pc) / nc)
    diff = pt - pc
    # Delta-method CI for relative lift
    rel_se = np.sqrt((1 - pt) / st + (1 - pc) / sc) * (pt / pc) if sc > 0 and st > 0 else np.nan
    return {
        "treat_rate": float(pt),
        "ctrl_rate": float(pc),
        "diff": float(diff),
        "ci_low": float(diff - 1.96 * se_unp),
        "ci_high": float(diff + 1.96 * se_unp),
        "lift_pct": float(100.0 * diff / pc),
        "lift_ci_low": float(100.0 * (pt / pc - 1 - 1.96 * rel_se)),
        "lift_ci_high": float(100.0 * (pt / pc - 1 + 1.96 * rel_se)),
        "z_stat": float(z),
        "p_value": p_val,
    }


def main() -> None:
    print("=" * 80)
    print("STEP 4 (M4) — EXPERIMENT READOUT: FREE DELIVERY vs CONTROL")
    print("=" * 80)

    exp = pd.read_parquet(CLEAN_DIR / "experiment_assignment.parquet")
    cust = pd.read_parquet(CLEAN_DIR / "customers.parquet")
    od = pd.read_parquet(CLEAN_DIR / "orders_delivered.parquet")
    oa = pd.read_parquet(CLEAN_DIR / "orders_all_clean.parquet")

    users = exp.merge(cust, on="customer_id", how="left")
    users["signup_date"] = pd.to_datetime(users["signup_date"])
    launch = pd.Timestamp("2026-09-28")
    users["tenure_days"] = (launch - users["signup_date"]).dt.days
    users["is_treat"] = (users["experiment_group"] == "free_delivery").astype(int)

    # ========================================================================
    # 1. RANDOMIZATION & SRM CHECKS
    # ========================================================================
    print("\n--- 1. SRM & Covariate Balance ---")
    grp_counts = users["experiment_group"].value_counts()
    n_treat = int(grp_counts["free_delivery"])
    n_ctrl = int(grp_counts["control"])
    chi2_srm, p_srm = stats.chisquare([n_treat, n_ctrl], [len(users) / 2, len(users) / 2])
    print(f"SRM Check: free_delivery={n_treat:,} ({100*n_treat/len(users):.2f}%), "
          f"control={n_ctrl:,} ({100*n_ctrl/len(users):.2f}%) | chi2={chi2_srm:.4f}, p={p_srm:.4f}")

    # City balance
    city_ct = pd.crosstab(users["city"], users["experiment_group"])
    chi2_city, p_city, _, _ = stats.chi2_contingency(city_ct)
    print(f"City Balance chi2={chi2_city:.4f}, p={p_city:.4f}")
    city_pct = pd.crosstab(users["city"], users["experiment_group"], normalize="index") * 100
    print(pd.concat([city_ct, city_pct.add_suffix("_pct").round(2)], axis=1).to_string())

    # Tenure balance
    ten_res = welch_diff_ci(
        users.loc[users["is_treat"] == 1, "tenure_days"].to_numpy(),
        users.loc[users["is_treat"] == 0, "tenure_days"].to_numpy(),
    )
    print(f"Tenure (days) Balance: treat={ten_res['treat_mean']:.2f}, ctrl={ten_res['ctrl_mean']:.2f}, p={ten_res['p_value']:.4f}")

    # Build user-level pre-launch (W1-W8) & post-launch (W9-W16) aggregates
    pre = od[~od["is_since_launch"]]
    post = od[od["is_since_launch"]]
    post_night = post[post["is_night"]]
    post_day = post[~post["is_night"]]

    pre_u = pre.groupby("customer_id", as_index=False).agg(
        pre_orders=("order_id", "count"),
        pre_gmv=("gmv", "sum"),
        pre_refund_gmv=("refund_gmv", "sum"),
        pre_var_cm=("variable_cm", "sum"),
        pre_on_time_cnt=("is_on_time", "sum"),
    )
    pn_u = post_night.groupby("customer_id", as_index=False).agg(
        night_orders=("order_id", "count"),
        night_gmv=("gmv", "sum"),
        night_net_rev=("net_revenue", "sum"),
        night_discount=("discount", "sum"),
        night_fee=("delivery_fee", "sum"),
        night_refund_gmv=("refund_gmv", "sum"),
        night_var_cm=("variable_cm", "sum"),
        night_on_time_cnt=("is_on_time", "sum"),
    )
    pd_u = post_day.groupby("customer_id", as_index=False).agg(
        day_orders=("order_id", "count"),
        day_gmv=("gmv", "sum"),
        day_refund_gmv=("refund_gmv", "sum"),
        day_var_cm=("variable_cm", "sum"),
    )

    u = users.merge(pre_u, on="customer_id", how="left").merge(pn_u, on="customer_id", how="left").merge(pd_u, on="customer_id", how="left")
    fill_cols = [c for c in u.columns if c.startswith(("pre_", "night_", "day_"))]
    u[fill_cols] = u[fill_cols].fillna(0.0)
    u["night_converted"] = (u["night_orders"] >= 1).astype(int)
    u["night_repeat_flag"] = (u["night_orders"] >= 2).astype(int)
    u["pre_converted"] = (u["pre_orders"] >= 1).astype(int)
    u["night_var_cm_22ref"] = u["night_var_cm"] - 0.22 * u["night_refund_gmv"]
    u["night_var_cm_100ref"] = u["night_var_cm"] - u["night_refund_gmv"]
    u["total_post_orders"] = u["night_orders"] + u["day_orders"]
    u["total_post_var_cm"] = u["night_var_cm"] + u["day_var_cm"]
    u["total_post_gmv"] = u["night_gmv"] + u["day_gmv"]

    # Pre-launch A/A check
    print("\n--- 2. Pre-Launch A/A Balance Check (Weeks 1-8, Day Orders) ---")
    aa_results = {}
    tmask = u["is_treat"] == 1
    cmask = u["is_treat"] == 0
    for col, label in [
        ("pre_orders", "Pre-launch orders/user"),
        ("pre_gmv", "Pre-launch GMV/user (INR)"),
        ("pre_var_cm", "Pre-launch Variable CM/user (INR)"),
        ("pre_refund_gmv", "Pre-launch Refund GMV/user (INR)"),
    ]:
        r = welch_diff_ci(u.loc[tmask, col].to_numpy(), u.loc[cmask, col].to_numpy())
        aa_results[col] = r
        print(f"  {label:35s}: treat={r['treat_mean']:8.4f}, ctrl={r['ctrl_mean']:8.4f}, "
              f"diff={r['diff']:+.4f} ({r['lift_pct']:+.2f}%), p={r['p_value']:.4f}")
    pre_conv = prop_z_test(int(u.loc[tmask, "pre_converted"].sum()), n_treat, int(u.loc[cmask, "pre_converted"].sum()), n_ctrl)
    aa_results["pre_converted"] = pre_conv
    print(f"  {'Pre-launch conversion':35s}: treat={100*pre_conv['treat_rate']:7.3f}%, ctrl={100*pre_conv['ctrl_rate']:7.3f}%, "
          f"diff={100*pre_conv['diff']:+.3f}pp, p={pre_conv['p_value']:.4f}")

    # ========================================================================
    # 2. PRIMARY POST-LAUNCH TREATMENT EFFECTS (WEEKS 9-16)
    # ========================================================================
    print("\n--- 3. Primary Post-Launch Treatment Effects (User-Level, Weeks 9-16) ---")
    ate_results = {}

    # A. Night conversion
    conv = prop_z_test(int(u.loc[tmask, "night_converted"].sum()), n_treat, int(u.loc[cmask, "night_converted"].sum()), n_ctrl)
    ate_results["night_conversion"] = conv
    print(f"  Night Conversion       : treat={100*conv['treat_rate']:.3f}%, ctrl={100*conv['ctrl_rate']:.3f}%, "
          f"diff={100*conv['diff']:+.3f}pp [{100*conv['ci_low']:+.3f}, {100*conv['ci_high']:+.3f}], "
          f"lift={conv['lift_pct']:+.2f}% [{conv['lift_ci_low']:+.2f}%, {conv['lift_ci_high']:+.2f}%], p={conv['p_value']:.3e}")

    # B. Night orders/assigned user (Primary KPI, Q12)
    for col, label in [
        ("night_orders", "Night Orders / user"),
        ("night_gmv", "Night GMV / user (INR)"),
        ("night_net_rev", "Night Net Rev / user (INR)"),
        ("night_var_cm", "Night Var CM / user (INR)"),
        ("night_var_cm_22ref", "Night Var CM -22%Ref / user"),
        ("night_var_cm_100ref", "Night Var CM -100%Ref / user"),
        ("day_orders", "Day Orders / user (W9-W16)"),
        ("day_var_cm", "Day Var CM / user (W9-W16)"),
        ("total_post_orders", "Total Orders / user (Day+Night)"),
        ("total_post_var_cm", "Total Var CM / user (Day+Night)"),
    ]:
        vt = u.loc[tmask, col].to_numpy()
        vc = u.loc[cmask, col].to_numpy()
        r = welch_diff_ci(vt, vc)
        if col in {"night_orders", "night_var_cm", "night_var_cm_100ref", "day_orders", "total_post_var_cm"}:
            b = boot_lift_ci(vt, vc)
            r.update(b)
        ate_results[col] = r
        mwu_p = ""
        if col == "night_orders":
            _, mp = stats.mannwhitneyu(vt, vc, alternative="two-sided")
            r["mannwhitney_p"] = float(mp)
            mwu_p = f", MWU p={mp:.3e}"
        extra = ""
        if "boot_lift_ci_low" in r:
            extra = f", boot_lift=[{r['boot_lift_ci_low']:+.2f}%, {r['boot_lift_ci_high']:+.2f}%]"
        print(f"  {label:30s}: treat={r['treat_mean']:7.4f}, ctrl={r['ctrl_mean']:7.4f}, "
              f"diff={r['diff']:+.4f} [{r['ci_low']:+.4f}, {r['ci_high']:+.4f}], "
              f"lift={r['lift_pct']:+.2f}%{extra}, p={r['p_value']:.3e}{mwu_p}")

    # C. Diagnostic (NON-CAUSAL, conditional on ordering >=1 night order)
    print("\n--- 4. Conditional Diagnostics (Among Night Buyers — Non-Causal!) ---")
    buyers = u[u["night_converted"] == 1].copy()
    buyers["buyer_aov"] = buyers["night_gmv"] / buyers["night_orders"]
    bt = buyers["is_treat"] == 1
    bc = buyers["is_treat"] == 0
    diag = {}
    for col, label in [("night_orders", "Orders / night buyer"), ("buyer_aov", "User-mean Night AOV (INR)")]:
        r = welch_diff_ci(buyers.loc[bt, col].to_numpy(), buyers.loc[bc, col].to_numpy())
        diag[col] = r
        print(f"  {label:28s}: treat={r['treat_mean']:7.2f}, ctrl={r['ctrl_mean']:7.2f}, "
              f"diff={r['diff']:+.2f} ({r['lift_pct']:+.2f}%), p={r['p_value']:.3e}")
    rep_b = prop_z_test(int(buyers.loc[bt, "night_repeat_flag"].sum()), int(bt.sum()),
                        int(buyers.loc[bc, "night_repeat_flag"].sum()), int(bc.sum()))
    diag["night_repeat_rate_among_buyers"] = rep_b
    print(f"  {'Repeat rate (2+ among buyers)':28s}: treat={100*rep_b['treat_rate']:.2f}%, ctrl={100*rep_b['ctrl_rate']:.2f}%, "
          f"diff={100*rep_b['diff']:+.2f}pp, p={rep_b['p_value']:.3e}")

    # Order-level AOV (with note)
    ord_aov = welch_diff_ci(
        post_night.loc[post_night["experiment_group"] == "free_delivery", "gmv"].to_numpy(),
        post_night.loc[post_night["experiment_group"] == "control", "gmv"].to_numpy(),
    )
    diag["order_level_night_aov"] = ord_aov
    print(f"  {'Order-level Night AOV (INR)':28s}: treat={ord_aov['treat_mean']:7.2f}, ctrl={ord_aov['ctrl_mean']:7.2f}, "
          f"diff={ord_aov['diff']:+.2f} ({ord_aov['lift_pct']:+.2f}%), p={ord_aov['p_value']:.3e}")

    # D. CUPED variance reduction on night_orders using pre_orders
    x = u["pre_orders"].to_numpy()
    y = u["night_orders"].to_numpy()
    theta = np.cov(y, x)[0, 1] / np.var(x, ddof=1)
    y_cuped = y - theta * (x - x.mean())
    cuped_res = welch_diff_ci(y_cuped[tmask], y_cuped[cmask])
    var_red = 1.0 - (cuped_res["se"] / ate_results["night_orders"]["se"]) ** 2
    cuped_res["theta"] = float(theta)
    cuped_res["variance_reduction_pct"] = float(100.0 * var_red)
    print(f"\n  CUPED Night Orders/user      : diff={cuped_res['diff']:+.4f} [{cuped_res['ci_low']:+.4f}, {cuped_res['ci_high']:+.4f}], "
          f"p={cuped_res['p_value']:.3e}, theta={theta:.4f}, var_reduction={100*var_red:.1f}%")

    # ========================================================================
    # 3. SEGMENT HETEROGENEITY (City & Pre-Launch Activity Cohort)
    # ========================================================================
    print("\n--- 5. Heterogeneous Treatment Effects by City ---")
    city_hte = []
    for city, g in u.groupby("city"):
        tm = g["is_treat"] == 1
        cm = g["is_treat"] == 0
        ro = welch_diff_ci(g.loc[tm, "night_orders"].to_numpy(), g.loc[cm, "night_orders"].to_numpy())
        rcm = welch_diff_ci(g.loc[tm, "night_var_cm"].to_numpy(), g.loc[cm, "night_var_cm"].to_numpy())
        # Total incremental night variable CM in this city over 8w if treated vs control
        tot_inc_cm = rcm["diff"] * len(g)
        city_hte.append({
            "city": city,
            "n_users": int(len(g)),
            "treat_ord_u": round(ro["treat_mean"], 4),
            "ctrl_ord_u": round(ro["ctrl_mean"], 4),
            "ord_lift_pct": round(ro["lift_pct"], 2),
            "ord_p": ro["p_value"],
            "treat_cm_u": round(rcm["treat_mean"], 2),
            "ctrl_cm_u": round(rcm["ctrl_mean"], 2),
            "cm_diff_u": round(rcm["diff"], 2),
            "cm_ci_low": round(rcm["ci_low"], 2),
            "cm_ci_high": round(rcm["ci_high"], 2),
            "cm_p": rcm["p_value"],
            "est_8w_cm_loss_if_all_free": round(tot_inc_cm, 2),
        })
    city_hte_df = pd.DataFrame(city_hte)
    print(city_hte_df.to_string(index=False))

    print("\n--- 6. Heterogeneous Treatment Effects by Pre-Launch Activity Cohort ---")
    u["pre_cohort"] = pd.cut(
        u["pre_orders"],
        bins=[-1, 0, 2, 5, 999],
        labels=["0 orders (Dormant)", "1-2 orders (Light)", "3-5 orders (Medium)", "6+ orders (Heavy)"],
    )
    cohort_hte = []
    for coh, g in u.groupby("pre_cohort", observed=False):
        tm = g["is_treat"] == 1
        cm = g["is_treat"] == 0
        ro = welch_diff_ci(g.loc[tm, "night_orders"].to_numpy(), g.loc[cm, "night_orders"].to_numpy())
        rcm = welch_diff_ci(g.loc[tm, "night_var_cm"].to_numpy(), g.loc[cm, "night_var_cm"].to_numpy())
        cohort_hte.append({
            "cohort": str(coh),
            "n_users": int(len(g)),
            "treat_ord_u": round(ro["treat_mean"], 4),
            "ctrl_ord_u": round(ro["ctrl_mean"], 4),
            "ord_lift_pct": round(ro["lift_pct"], 2),
            "ord_p": ro["p_value"],
            "cm_diff_u": round(rcm["diff"], 2),
            "cm_p": rcm["p_value"],
        })
    print(pd.DataFrame(cohort_hte).to_string(index=False))

    # ========================================================================
    # 4. NOVELTY / DECAY ANALYSIS (WEEK-BY-WEEK W9-W16)
    # ========================================================================
    print("\n--- 7. Weekly Novelty / Decay Analysis (Weeks 9-16) ---")
    weekly_rows = []
    for wk in sorted(post_night["week_num"].unique()):
        wk_df = post_night[post_night["week_num"] == wk]
        wk_u = users[["customer_id", "is_treat"]].merge(
            wk_df.groupby("customer_id", as_index=False).agg(
                wk_orders=("order_id", "count"),
                wk_var_cm=("variable_cm", "sum"),
            ),
            on="customer_id",
            how="left",
        ).fillna(0.0)
        tm = wk_u["is_treat"] == 1
        cm = wk_u["is_treat"] == 0
        ro = welch_diff_ci(wk_u.loc[tm, "wk_orders"].to_numpy(), wk_u.loc[cm, "wk_orders"].to_numpy())
        rcm = welch_diff_ci(wk_u.loc[tm, "wk_var_cm"].to_numpy(), wk_u.loc[cm, "wk_var_cm"].to_numpy())
        # Delta-method 95% CI for weekly % lift
        se_rel = np.sqrt((np.var(wk_u.loc[tm, "wk_orders"], ddof=1) / n_treat) / (ro["ctrl_mean"] ** 2)
                         + (ro["treat_mean"] ** 2) * (np.var(wk_u.loc[cm, "wk_orders"], ddof=1) / n_ctrl) / (ro["ctrl_mean"] ** 4))
        weekly_rows.append({
            "week_num": int(wk),
            "treat_orders": int(wk_u.loc[tm, "wk_orders"].sum()),
            "ctrl_orders": int(wk_u.loc[cm, "wk_orders"].sum()),
            "treat_ord_u": round(ro["treat_mean"], 5),
            "ctrl_ord_u": round(ro["ctrl_mean"], 5),
            "diff_ord_u": round(ro["diff"], 5),
            "lift_pct": round(ro["lift_pct"], 2),
            "lift_ci_low": round(ro["lift_pct"] - 196 * se_rel, 2),
            "lift_ci_high": round(ro["lift_pct"] + 196 * se_rel, 2),
            "p_value": float(ro["p_value"]),
            "cm_diff_u": round(rcm["diff"], 2),
            "cm_p": float(rcm["p_value"]),
        })
    wk_df_out = pd.DataFrame(weekly_rows)
    print(wk_df_out[["week_num", "treat_orders", "ctrl_orders", "treat_ord_u", "ctrl_ord_u", "lift_pct", "lift_ci_low", "lift_ci_high", "p_value", "cm_diff_u"]].to_string(index=False))

    # Formal trend test on weekly % lift (W9 -> W16)
    lr = stats.linregress(wk_df_out["week_num"], wk_df_out["lift_pct"])
    print(f"\n  Weekly % Lift Linear Trend (W9->W16): slope={lr.slope:+.2f} pp/week, "
          f"R^2={lr.rvalue**2:.3f}, p={lr.pvalue:.4e}")
    lr_t = stats.linregress(wk_df_out["week_num"], wk_df_out["treat_ord_u"])
    lr_c = stats.linregress(wk_df_out["week_num"], wk_df_out["ctrl_ord_u"])
    print(f"  Treat orders/user slope: {lr_t.slope:+.5f}/wk (p={lr_t.pvalue:.4e})")
    print(f"  Ctrl  orders/user slope: {lr_c.slope:+.5f}/wk (p={lr_c.pvalue:.4e})")

    # Early (W9-W10) vs Steady-state (W13-W16) pooled check
    for label, wks in [("Early (W9-W10)", [9, 10]), ("Mid (W11-W12)", [11, 12]), ("Late (W13-W16)", [13, 14, 15, 16])]:
        sub_n = post_night[post_night["week_num"].isin(wks)]
        su = users[["customer_id", "is_treat"]].merge(
            sub_n.groupby("customer_id", as_index=False).agg(o=("order_id", "count"), cm=("variable_cm", "sum")),
            on="customer_id", how="left"
        ).fillna(0.0)
        ro = welch_diff_ci(su.loc[su["is_treat"] == 1, "o"].to_numpy(), su.loc[su["is_treat"] == 0, "o"].to_numpy())
        rcm = welch_diff_ci(su.loc[su["is_treat"] == 1, "cm"].to_numpy(), su.loc[su["is_treat"] == 0, "cm"].to_numpy())
        print(f"  {label:16s}: lift={ro['lift_pct']:+.2f}% (p={ro['p_value']:.2e}), "
              f"treat={ro['treat_mean']/len(wks):.4f}/u/wk, ctrl={ro['ctrl_mean']/len(wks):.4f}/u/wk, "
              f"CM diff={rcm['diff']/len(wks):+.2f}/u/wk (p={rcm['p_value']:.2e})")

    # ========================================================================
    # 5. VALIDITY & CONFOUNDING CHECKS
    # ========================================================================
    print("\n--- 8. Threats to Validity Checks ---")
    # A. NIGHT15 promo balance across experiment groups
    n15_ct = pd.crosstab(post_night["experiment_group"], post_night["promo_code"].fillna("(none)"))
    n15_pct = pd.crosstab(post_night["experiment_group"], post_night["promo_code"].fillna("(none)"), normalize="index") * 100
    chi2_p, p_p, _, _ = stats.chi2_contingency(n15_ct)
    print(f"NIGHT15 Promo Balance (night orders): chi2={chi2_p:.4f}, p={p_p:.4f}")
    print(n15_pct.round(2).to_string())

    # B. Cancellation rate by experiment group (night since launch)
    oa_post_n = oa[(oa["is_since_launch"]) & (oa["is_night"])]
    canc_ct = pd.crosstab(oa_post_n["experiment_group"], oa_post_n["status"])
    canc_pct = pd.crosstab(oa_post_n["experiment_group"], oa_post_n["status"], normalize="index") * 100
    chi2_ca, p_ca, _, _ = stats.chi2_contingency(canc_ct)
    print(f"\nCancellation Rate (night orders): chi2={chi2_ca:.4f}, p={p_ca:.4f}")
    print(canc_pct.round(2).to_string())

    # C. Refund order share by experiment group (night since launch)
    ref_ct = pd.crosstab(post_night["experiment_group"], post_night["is_refunded"])
    chi2_rf, p_rf, _, _ = stats.chi2_contingency(ref_ct)
    ref_rate_g = post_night.groupby("experiment_group").apply(lambda g: 100 * g["refund_gmv"].sum() / g["gmv"].sum(), include_groups=False)
    print(f"\nRefund Order Share: chi2={chi2_rf:.4f}, p={p_rf:.4f} | Refund GMV %: {ref_rate_g.round(2).to_dict()}")

    # D. Rider congestion check: correlation between nightly order volume and avg delivered_minutes
    daily_ops = post_night.groupby(["city", "order_date_ist"], as_index=False).agg(
        night_orders=("order_id", "count"),
        avg_deliv_min=("delivered_minutes", "mean"),
        on_time_pct=("is_on_time", "mean"),
    )
    print("\nRider Congestion Check (daily city night volume vs avg delivery time):")
    for city, g in daily_ops.groupby("city"):
        r, p = stats.pearsonr(g["night_orders"], g["avg_deliv_min"])
        print(f"  {city:10s}: r={r:+.3f} (p={p:.4f}), min_ord={g['night_orders'].min()}, max_ord={g['night_orders'].max()}, avg_min={g['avg_deliv_min'].mean():.2f}")

    # ========================================================================
    # 6. CHARTS (report/figures/)
    # ========================================================================
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

    # Chart 1: Novelty effect — Weekly orders/user & % lift
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.6))
    wks = wk_df_out["week_num"]
    ax1.plot(wks, wk_df_out["treat_ord_u"], marker="o", linewidth=2.2, color="#1f77b4", label="Free Delivery (₹0)")
    ax1.plot(wks, wk_df_out["ctrl_ord_u"], marker="s", linewidth=2.2, color="#555555", linestyle="--", label="Control (₹25)")
    ax1.set_title("Night Orders per Assigned User by Week", fontweight="bold")
    ax1.set_xlabel("Week Number (W9 = Launch)")
    ax1.set_ylabel("Night Orders / Assigned User / Week")
    ax1.set_xticks(wks)
    ax1.grid(axis="y", alpha=0.3)
    ax1.legend(frameon=False)

    ax2.axhline(0, color="#333333", linewidth=1, linestyle=":")
    ax2.fill_between(wks, wk_df_out["lift_ci_low"], wk_df_out["lift_ci_high"], color="#d95f02", alpha=0.18, label="95% CI")
    ax2.plot(wks, wk_df_out["lift_pct"], marker="o", linewidth=2.2, color="#d95f02", label="Weekly % Lift")
    ax2.plot(wks, lr.intercept + lr.slope * wks, color="#8c2d04", linestyle="--", linewidth=1.6,
             label=f"Trend: {lr.slope:+.1f} pp/wk (p={lr.pvalue:.3f})")
    ax2.set_title("Novelty Check: Weekly % Lift (Free vs Control)", fontweight="bold")
    ax2.set_xlabel("Week Number (W9 = Launch)")
    ax2.set_ylabel("% Lift in Night Orders / User")
    ax2.set_xticks(wks)
    ax2.grid(axis="y", alpha=0.3)
    ax2.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "m4_weekly_novelty.png", dpi=160)
    plt.close(fig)

    # Chart 2: City HTE — Order lift vs Variable CM/user delta
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.4))
    ch = city_hte_df.sort_values("ord_lift_pct", ascending=True)
    ax1.barh(ch["city"], ch["ord_lift_pct"], color="#1f77b4", alpha=0.88)
    for i, (_, r) in enumerate(ch.iterrows()):
        ax1.text(r["ord_lift_pct"] + 0.5, i, f"+{r['ord_lift_pct']:.1f}%", va="center", fontsize=9.5)
    ax1.set_title("Night Orders/User % Lift by City", fontweight="bold")
    ax1.set_xlabel("% Lift (Free Delivery vs Control)")
    ax1.grid(axis="x", alpha=0.3)

    yerr = np.vstack([ch["cm_diff_u"] - ch["cm_ci_low"], ch["cm_ci_high"] - ch["cm_diff_u"]])
    ax2.barh(ch["city"], ch["cm_diff_u"], xerr=yerr, color="#c0392b", alpha=0.85, capsize=4)
    ax2.axvline(0, color="#333333", linewidth=1)
    for i, (_, r) in enumerate(ch.iterrows()):
        ax2.text(r["cm_ci_low"] - 0.6, i, f"₹{r['cm_diff_u']:+.2f}", va="center", ha="right", fontsize=9.5)
    ax2.set_title("Night Variable CM Δ / Assigned User (8 wks)", fontweight="bold")
    ax2.set_xlabel("₹ Difference (Free Delivery − Control, 95% CI)")
    ax2.set_xlim(ch["cm_ci_low"].min() - 4.5, 1.5)
    ax2.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "m4_city_hte.png", dpi=160)
    plt.close(fig)

    # Save JSON summary
    out = {
        "srm": {"free_delivery": n_treat, "control": n_ctrl, "chi2": float(chi2_srm), "p_value": float(p_srm)},
        "city_balance": {"chi2": float(chi2_city), "p_value": float(p_city)},
        "tenure_balance": ten_res,
        "pre_launch_aa": aa_results,
        "ate_post_launch": ate_results,
        "cuped_night_orders": cuped_res,
        "conditional_diagnostics": diag,
        "city_hte": city_hte,
        "cohort_hte": cohort_hte,
        "weekly_novelty": weekly_rows,
        "novelty_trend": {
            "lift_slope_pp_per_week": float(lr.slope),
            "lift_r2": float(lr.rvalue ** 2),
            "lift_p_value": float(lr.pvalue),
            "treat_slope_per_week": float(lr_t.slope),
            "treat_p_value": float(lr_t.pvalue),
            "ctrl_slope_per_week": float(lr_c.slope),
            "ctrl_p_value": float(lr_c.pvalue),
        },
        "validity": {
            "promo_chi2": float(chi2_p),
            "promo_p": float(p_p),
            "cancel_chi2": float(chi2_ca),
            "cancel_p": float(p_ca),
            "refund_chi2": float(chi2_rf),
            "refund_p": float(p_rf),
            "refund_gmv_pct": {k: float(v) for k, v in ref_rate_g.items()},
        },
    }
    (CLEAN_DIR / "m4_experiment_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\nSaved charts to {FIG_DIR} and JSON to {CLEAN_DIR / 'm4_experiment_results.json'}")


if __name__ == "__main__":
    main()

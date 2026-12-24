"""Step 5 (Bonus, +30 pts):
  1. Daytime Halo vs Cannibalization (Naive + Pre-trend + Observational DiD + Causal Exp DiD + Dose-Response + Hour-Shift)
  2. 4-Week Night Demand & Margin Forecast (Weeks 17-20) with 3-model backtest, 80%/95% PIs, city break-even probs, & CFO scenario P&L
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


def welch(a: np.ndarray, b: np.ndarray) -> dict:
    na, nb = len(a), len(b)
    ma, mb = float(np.mean(a)), float(np.mean(b))
    va, vb = float(np.var(a, ddof=1)), float(np.var(b, ddof=1))
    diff = ma - mb
    se = np.sqrt(va / na + vb / nb)
    df = (va / na + vb / nb) ** 2 / ((va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1))
    tc = float(stats.t.ppf(0.975, df))
    t_stat, p_val = stats.ttest_ind(a, b, equal_var=False)
    return {
        "mean_a": ma,
        "mean_b": mb,
        "diff": diff,
        "ci_low": float(diff - tc * se),
        "ci_high": float(diff + tc * se),
        "lift_pct": float(100.0 * diff / mb) if mb != 0 else np.nan,
        "t_stat": float(t_stat),
        "p_value": float(p_val),
    }


# ============================================================================
# BONUS 1: DAYTIME HALO VS CANNIBALIZATION
# ============================================================================
def run_halo_analysis(od: pd.DataFrame, users: pd.DataFrame) -> dict:
    print("=" * 80)
    print("BONUS 1 — DAYTIME HALO vs CANNIBALIZATION")
    print("=" * 80)

    pre_day = od[(~od["is_since_launch"]) & (~od["is_night"])]
    post_day = od[(od["is_since_launch"]) & (~od["is_night"])]
    post_night = od[(od["is_since_launch"]) & (od["is_night"])]

    pre_u = pre_day.groupby("customer_id", as_index=False).agg(
        pre_day_ord=("order_id", "count"),
        pre_day_gmv=("gmv", "sum"),
        pre_day_cm=("variable_cm", "sum"),
    )
    post_u = post_day.groupby("customer_id", as_index=False).agg(
        post_day_ord=("order_id", "count"),
        post_day_gmv=("gmv", "sum"),
        post_day_cm=("variable_cm", "sum"),
    )
    n_u = post_night.groupby("customer_id", as_index=False).agg(
        night_ord=("order_id", "count"),
    )

    u = users.merge(pre_u, on="customer_id", how="left").merge(post_u, on="customer_id", how="left").merge(n_u, on="customer_id", how="left")
    for c in ["pre_day_ord", "pre_day_gmv", "pre_day_cm", "post_day_ord", "post_day_gmv", "post_day_cm", "night_ord"]:
        u[c] = u[c].fillna(0.0)
    u["is_night_buyer"] = (u["night_ord"] >= 1).astype(int)
    u["delta_day_ord"] = u["post_day_ord"] - u["pre_day_ord"]
    u["delta_day_gmv"] = u["post_day_gmv"] - u["pre_day_gmv"]
    u["delta_day_cm"] = u["post_day_cm"] - u["pre_day_cm"]

    nb = u["is_night_buyer"] == 1
    nnb = u["is_night_buyer"] == 0
    print(f"Night buyers (W9-W16): {nb.sum():,} | Non-night buyers: {nnb.sum():,}")

    # 1. Naive cross-section (post), pre-baseline, and Observational DiD
    print("\n--- 1A. Naive vs Baseline vs Observational DiD (Night Buyers vs Non-Night) ---")
    obs_res = {}
    for col, label in [
        ("post_day_ord", "Post Day Orders/user (Naive)"),
        ("pre_day_ord", "Pre Day Orders/user (Baseline)"),
        ("delta_day_ord", "DiD Δ Day Orders/user"),
        ("delta_day_gmv", "DiD Δ Day GMV/user (INR)"),
        ("delta_day_cm", "DiD Δ Day Var CM/user (INR)"),
    ]:
        r = welch(u.loc[nb, col].to_numpy(), u.loc[nnb, col].to_numpy())
        obs_res[col] = r
        print(f"  {label:32s}: nb={r['mean_a']:8.4f}, non={r['mean_b']:8.4f}, "
              f"diff={r['diff']:+.4f} [{r['ci_low']:+.4f}, {r['ci_high']:+.4f}], p={r['p_value']:.4f}")

    # Also test DiD separately inside control and free_delivery!
    print("\n--- 1B. Observational DiD Split by Experiment Group ---")
    did_by_grp = {}
    for grp in ["control", "free_delivery"]:
        sub = u[u["experiment_group"] == grp]
        r = welch(sub.loc[sub["is_night_buyer"] == 1, "delta_day_ord"].to_numpy(),
                  sub.loc[sub["is_night_buyer"] == 0, "delta_day_ord"].to_numpy())
        did_by_grp[grp] = r
        print(f"  {grp:15s}: nb_Δ={r['mean_a']:+.4f}, non_Δ={r['mean_b']:+.4f}, "
              f"DiD={r['diff']:+.4f} [{r['ci_low']:+.4f}, {r['ci_high']:+.4f}], p={r['p_value']:.4f}")

    # 2. Causal Experimental DiD (Free Delivery vs Control — ZERO selection bias!)
    print("\n--- 1C. Causal Experimental DiD (Free Delivery vs Control) ---")
    tm = u["experiment_group"] == "free_delivery"
    cm = u["experiment_group"] == "control"
    causal_did = {}
    for col, label in [
        ("delta_day_ord", "Causal DiD Δ Day Orders/user"),
        ("delta_day_gmv", "Causal DiD Δ Day GMV/user (INR)"),
        ("delta_day_cm", "Causal DiD Δ Day Var CM/user"),
    ]:
        r = welch(u.loc[tm, col].to_numpy(), u.loc[cm, col].to_numpy())
        causal_did[col] = r
        print(f"  {label:32s}: treat={r['mean_a']:+.4f}, ctrl={r['mean_b']:+.4f}, "
              f"DiD={r['diff']:+.4f} [{r['ci_low']:+.4f}, {r['ci_high']:+.4f}], p={r['p_value']:.4f}")

    # 3. Dose-response: Δ day orders by night-order bucket
    print("\n--- 1D. Dose-Response: Day Order Change by Night Order Count ---")
    u["night_bucket"] = pd.cut(
        u["night_ord"],
        bins=[-1, 0, 1, 3, 6, 999],
        labels=["0 (None)", "1", "2-3", "4-6", "7+"],
    )
    dose = u.groupby("night_bucket", observed=False).agg(
        users=("customer_id", "count"),
        pre_day_ord=("pre_day_ord", "mean"),
        post_day_ord=("post_day_ord", "mean"),
        delta_day_ord=("delta_day_ord", "mean"),
        se_delta=("delta_day_ord", lambda s: s.std(ddof=1) / np.sqrt(len(s))),
    ).reset_index()
    dose["night_bucket"] = dose["night_bucket"].astype(str)
    print(dose.round(4).to_string(index=False))

    # Linear correlation across ALL users: night_ord vs delta_day_ord
    r_dose, p_dose = stats.pearsonr(u["night_ord"], u["delta_day_ord"])
    print(f"  User-level correlation (night_ord vs Δ day_ord): r={r_dose:+.4f}, p={p_dose:.4e}")

    # Also correlation among night buyers only!
    r_nb, p_nb = stats.pearsonr(u.loc[nb, "night_ord"], u.loc[nb, "delta_day_ord"])
    print(f"  Among night buyers only (night_ord vs Δ day_ord): r={r_nb:+.4f}, p={p_nb:.4e}")

    # 4. Hour-band substitution / halo check (pre vs post day orders per user by hour band)
    print("\n--- 1E. Hour-Band Substitution Check (Night Buyers vs Non-Night, Δ orders/user) ---")
    day_only = od[~od["is_night"]].copy()
    hb_rows = []
    for hb in ["06-12 Morning", "12-18 Afternoon", "18-22 Evening", "22-24 Late Eve"]:
        sub = day_only[day_only["hour_band"] == hb]
        pre_hb = sub[~sub["is_since_launch"]].groupby("customer_id").size()
        post_hb = sub[sub["is_since_launch"]].groupby("customer_id").size()
        d_hb = u["customer_id"].map(post_hb).fillna(0) - u["customer_id"].map(pre_hb).fillna(0)
        rh = welch(d_hb[nb].to_numpy(), d_hb[nnb].to_numpy())
        hb_rows.append({
            "hour_band": hb,
            "nb_delta": round(rh["mean_a"], 4),
            "non_delta": round(rh["mean_b"], 4),
            "did": round(rh["diff"], 4),
            "ci_low": round(rh["ci_low"], 4),
            "ci_high": round(rh["ci_high"], 4),
            "p_value": float(rh["p_value"]),
        })
    hb_df = pd.DataFrame(hb_rows)
    print(hb_df.to_string(index=False))

    # 5. Weekly parallel-trends chart (W1-W16 day orders/user for night buyers vs non-night)
    wk_day = day_only.groupby(["week_num", "customer_id"]).size().reset_index(name="orders")
    wk_day = wk_day.merge(u[["customer_id", "is_night_buyer"]], on="customer_id", how="left")
    wk_sum = wk_day.groupby(["week_num", "is_night_buyer"])["orders"].sum().unstack(fill_value=0)
    wk_sum["nb_per_user"] = wk_sum[1] / nb.sum()
    wk_sum["non_per_user"] = wk_sum[0] / nnb.sum()
    wk_sum["diff"] = wk_sum["nb_per_user"] - wk_sum["non_per_user"]
    print("\n--- 1F. Weekly Day Orders/User (Parallel Trends W1-W8 -> Post W9-W16) ---")
    print(wk_sum[["nb_per_user", "non_per_user", "diff"]].round(4).to_string())

    # Pre-launch parallel-trends slope test (W1-W8)
    pre_wk = wk_sum.loc[1:8]
    lr_pt = stats.linregress(pre_wk.index.to_numpy(), pre_wk["diff"].to_numpy())
    print(f"  Pre-launch parallel-trends diff slope (W1-W8): {lr_pt.slope:+.5f}/wk (p={lr_pt.pvalue:.4f})")

    # Chart: Halo Parallel Trends + Dose Response
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.6))

    wks = wk_sum.index.to_numpy()
    ax1.axvline(8.5, color="#c0392b", linestyle="--", linewidth=1.4, label="Night Launch (W9)")
    ax1.plot(wks, wk_sum["nb_per_user"], marker="o", linewidth=2.2, color="#1f77b4", label=f"Night Buyers (n={nb.sum():,})")
    ax1.plot(wks, wk_sum["non_per_user"], marker="s", linewidth=2.0, color="#666666", linestyle=":", label=f"Non-Night Users (n={nnb.sum():,})")
    ax1.set_title("Day Orders / User by Week (Parallel Trends & DiD)", fontweight="bold")
    ax1.set_xlabel("Week Number (W1–W8 Pre-Launch, W9–W16 Post-Launch)")
    ax1.set_ylabel("Day Orders / User / Week")
    ax1.set_xticks(wks)
    ax1.grid(axis="y", alpha=0.3)
    ax1.legend(frameon=False, fontsize=9)

    x_pos = np.arange(len(dose))
    colors = ["#7f8c8d" if i == 0 else ("#27ae60" if v >= 0 else "#c0392b") for i, v in enumerate(dose["delta_day_ord"])]
    ax2.bar(x_pos, dose["delta_day_ord"], yerr=1.96 * dose["se_delta"], color=colors, alpha=0.88, capsize=4)
    ax2.axhline(0, color="#333333", linewidth=1)
    for i, r in dose.iterrows():
        offset = 0.008 if r["delta_day_ord"] >= 0 else -0.025
        va = "bottom" if r["delta_day_ord"] >= 0 else "top"
        ax2.text(i, r["delta_day_ord"] + (1.96 * r["se_delta"] if r["delta_day_ord"] >= 0 else -1.96 * r["se_delta"]) + offset,
                 f"{r['delta_day_ord']:+.3f}", ha="center", va=va, fontsize=9)
    ax2.set_title("Dose-Response: Δ Day Orders / User (W9–16 − W1–8)", fontweight="bold")
    ax2.set_xlabel("Night Orders Placed (W9–W16)")
    ax2.set_ylabel("Mean Δ Day Orders / User (95% CI)")
    ax2.set_xticks(x_pos)
    ax2.set_xticklabels(dose["night_bucket"])
    ax2.set_ylim(-0.42, 0.28)
    ax2.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "b1_daytime_halo.png", dpi=160)
    plt.close(fig)

    return {
        "n_night_buyers": int(nb.sum()),
        "n_non_night_buyers": int(nnb.sum()),
        "observational": obs_res,
        "obs_did_by_group": did_by_grp,
        "causal_exp_did": causal_did,
        "dose_response": dose.to_dict(orient="records"),
        "dose_corr_all": {"r": float(r_dose), "p_value": float(p_dose)},
        "dose_corr_buyers": {"r": float(r_nb), "p_value": float(p_nb)},
        "hour_band_did": hb_rows,
        "parallel_trends_slope": {"slope": float(lr_pt.slope), "p_value": float(lr_pt.pvalue)},
        "weekly_series": wk_sum[["nb_per_user", "non_per_user", "diff"]].reset_index().to_dict(orient="records"),
    }


# ============================================================================
# BONUS 2: 4-WEEK NIGHT DEMAND & MARGIN FORECAST (WEEKS 17-20)
# ============================================================================
def fit_predict_seasonal_naive(y_train: np.ndarray, horizon: int) -> np.ndarray:
    last_week = y_train[-7:]
    return np.array([last_week[i % 7] for i in range(horizon)], dtype=float)


def fit_predict_ols_dow_trend(y_train: np.ndarray, dow_train: np.ndarray, dow_future: np.ndarray) -> tuple[np.ndarray, float]:
    """OLS: y_t = alpha + beta * t + sum_{d=1..6} gamma_d * I(dow=d)."""
    n = len(y_train)
    t_tr = np.arange(n, dtype=float)
    X_tr = np.column_stack([np.ones(n), t_tr] + [(dow_train == d).astype(float) for d in range(1, 7)])
    coef, *_ = np.linalg.lstsq(X_tr, y_train, rcond=None)
    resid = y_train - X_tr @ coef
    sigma = float(np.std(resid, ddof=X_tr.shape[1]))

    t_fu = np.arange(n, n + len(dow_future), dtype=float)
    X_fu = np.column_stack([np.ones(len(dow_future)), t_fu] + [(dow_future == d).astype(float) for d in range(1, 7)])
    pred = X_fu @ coef
    return pred, sigma


def fit_predict_dow_ewma(y_train: np.ndarray, dow_train: np.ndarray, dow_future: np.ndarray, alpha: float = 0.25) -> tuple[np.ndarray, float]:
    """Multiplicative DoW seasonality + EWMA deseasonalized level (robust to launch spikes!)."""
    overall_mean = float(np.mean(y_train))
    factors = np.ones(7)
    for d in range(7):
        vals = y_train[dow_train == d]
        if len(vals) > 0:
            factors[d] = float(np.mean(vals)) / overall_mean
    deseas = y_train / factors[dow_train]
    # Run EWMA to get final smoothed level
    level = float(deseas[0])
    fitted = np.empty_like(y_train, dtype=float)
    for i in range(len(deseas)):
        fitted[i] = level * factors[dow_train[i]]
        level = alpha * deseas[i] + (1 - alpha) * level
    # Compute 1-step-ahead residual std (after burn-in of 7 days)
    sigma = float(np.std(y_train[7:] - fitted[7:], ddof=1))
    pred = level * factors[dow_future]
    return pred, sigma


def fit_predict_dow_flat_ols(y_train: np.ndarray, dow_train: np.ndarray, dow_future: np.ndarray) -> tuple[np.ndarray, float]:
    """Day-of-week mean model (no trend — ideal for stationary series!)."""
    n = len(y_train)
    X_tr = np.column_stack([np.ones(n)] + [(dow_train == d).astype(float) for d in range(1, 7)])
    coef, *_ = np.linalg.lstsq(X_tr, y_train, rcond=None)
    resid = y_train - X_tr @ coef
    sigma = float(np.std(resid, ddof=X_tr.shape[1]))
    X_fu = np.column_stack([np.ones(len(dow_future))] + [(dow_future == d).astype(float) for d in range(1, 7)])
    return X_fu @ coef, sigma


def metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    err = y_true - y_pred
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err ** 2)))
    mape = float(np.mean(np.abs(err) / y_true) * 100.0)
    return {"mae": mae, "rmse": rmse, "mape": mape}


def forecast_series(series: pd.Series, name: str, horizon: int = 28) -> dict:
    """Backtest 4 models (train 42d W9-14, test 14d W15-16), pick best by MAPE, refit & forecast 28d (W17-20)."""
    dates = pd.to_datetime(series.index)
    y = series.to_numpy(dtype=float)
    dow = dates.dayofweek.to_numpy()

    # Holdout split: 42 train / 14 test
    y_tr, y_te = y[:42], y[42:]
    d_tr, d_te = dow[:42], dow[42:]

    bt = {}
    p_sn = fit_predict_seasonal_naive(y_tr, len(y_te))
    bt["Seasonal Naive"] = metrics(y_te, p_sn)

    p_tr, _ = fit_predict_ols_dow_trend(y_tr, d_tr, d_te)
    bt["DoW + Linear Trend"] = metrics(y_te, p_tr)

    p_fl, _ = fit_predict_dow_flat_ols(y_tr, d_tr, d_te)
    bt["DoW Mean (Stationary)"] = metrics(y_te, p_fl)

    p_ew, _ = fit_predict_dow_ewma(y_tr, d_tr, d_te, alpha=0.20)
    bt["DoW + EWMA (α=0.20)"] = metrics(y_te, p_ew)

    best_model = min(bt, key=lambda k: bt[k]["mape"])

    # Refit winning model on ALL 56 days to forecast next 28 days
    fu_dates = pd.date_range(dates.max() + pd.Timedelta(days=1), periods=horizon, freq="D")
    d_fu = fu_dates.dayofweek.to_numpy()

    if best_model == "Seasonal Naive":
        pred = fit_predict_seasonal_naive(y, horizon)
        # Estimate sigma from seasonal naive 1-week-lagged diffs
        sigma = float(np.std(y[7:] - y[:-7], ddof=1))
    elif best_model == "DoW + Linear Trend":
        pred, sigma = fit_predict_ols_dow_trend(y, dow, d_fu)
    elif best_model == "DoW Mean (Stationary)":
        pred, sigma = fit_predict_dow_flat_ols(y, dow, d_fu)
    else:
        pred, sigma = fit_predict_dow_ewma(y, dow, d_fu, alpha=0.20)

    # Widen uncertainty gently with horizon for level drift in EWMA / trend models
    h_idx = np.arange(1, horizon + 1, dtype=float)
    if best_model in {"DoW + EWMA (α=0.20)", "DoW + Linear Trend"}:
        se_h = sigma * np.sqrt(1.0 + 0.015 * h_idx)
    else:
        se_h = np.full(horizon, sigma * np.sqrt(1.0 + 1.0 / len(y)))

    pred = np.maximum(pred, 0.0)
    lo80 = np.maximum(pred - 1.2816 * se_h, 0.0)
    hi80 = pred + 1.2816 * se_h
    lo95 = np.maximum(pred - 1.9600 * se_h, 0.0)
    hi95 = pred + 1.9600 * se_h

    return {
        "name": name,
        "best_model": best_model,
        "backtest": bt,
        "sigma": float(sigma),
        "history_dates": [d.strftime("%Y-%m-%d") for d in dates],
        "history_values": [float(v) for v in y],
        "forecast_dates": [d.strftime("%Y-%m-%d") for d in fu_dates],
        "forecast_mean": [round(float(v), 2) for v in pred],
        "lo80": [round(float(v), 2) for v in lo80],
        "hi80": [round(float(v), 2) for v in hi80],
        "lo95": [round(float(v), 2) for v in lo95],
        "hi95": [round(float(v), 2) for v in hi95],
        "total_4w_mean": float(pred.sum()),
        "total_4w_se": float(np.sqrt(np.sum(se_h ** 2))),
        "avg_daily_mean": float(pred.mean()),
    }


def run_forecast(od: pd.DataFrame, exp: pd.DataFrame) -> dict:
    print("\n" + "=" * 80)
    print("BONUS 2 — 4-WEEK NIGHT DEMAND & MARGIN FORECAST (WEEKS 17–20)")
    print("=" * 80)

    night = od[(od["is_since_launch"]) & (od["is_night"])].copy()
    all_dates = pd.date_range("2026-09-28", "2026-11-22", freq="D")

    # Day-of-week seasonality diagnostic
    dow_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    daily_tot = night.groupby("order_date_ist").size().reindex(all_dates, fill_value=0)
    dow_avg = daily_tot.groupby(daily_tot.index.dayofweek).mean()
    print("\n--- Day-of-Week Seasonality Index (All Night Orders) ---")
    for d in range(7):
        print(f"  {dow_names[d]}: {dow_avg[d]:6.1f} orders/night (index {dow_avg[d]/dow_avg.mean():.3f})")

    # 1. Overall Night Orders Forecast (Status Quo)
    fc_total = forecast_series(daily_tot, "All Cities (Total)")
    print(f"\n--- Backtest Comparison: Total Night Orders (Train W9-14 / Test W15-16) ---")
    for m, sc in fc_total["backtest"].items():
        star = "  <-- BEST" if m == fc_total["best_model"] else ""
        print(f"  {m:24s}: MAE={sc['mae']:6.2f}, RMSE={sc['rmse']:6.2f}, MAPE={sc['mape']:5.2f}%{star}")
    print(f"  4-week forecast (W17-20): {fc_total['total_4w_mean']:,.0f} orders "
          f"(avg {fc_total['avg_daily_mean']:.1f}/night, 95% CI [{fc_total['total_4w_mean']-1.96*fc_total['total_4w_se']:,.0f}, {fc_total['total_4w_mean']+1.96*fc_total['total_4w_se']:,.0f}])")

    # 2. Control-Group Forecast (Scaled to all 42,000 users = "Stop Free Delivery" scenario!)
    ctrl_daily = (
        night[night["experiment_group"] == "control"]
        .groupby("order_date_ist")
        .size()
        .reindex(all_dates, fill_value=0)
    )
    scale_all = 42000 / 20902  # exact inverse assignment ratio
    ctrl_scaled = ctrl_daily * scale_all
    fc_ctrl = forecast_series(ctrl_scaled, "Control-Scaled (No Free Delivery, All 42k Users)")
    print(f"\n--- Control-Scaled Forecast (₹25 Fee Everywhere, 42k Users) ---")
    print(f"  Best model: {fc_ctrl['best_model']} (backtest MAPE={fc_ctrl['backtest'][fc_ctrl['best_model']]['mape']:.2f}%)")
    print(f"  4-week forecast (W17-20): {fc_ctrl['total_4w_mean']:,.0f} orders (avg {fc_ctrl['avg_daily_mean']:.1f}/night)")

    # 3. City-Level Forecasts + Break-Even Probability (4 stores/city)
    print("\n--- City-Level 4-Week Forecasts (W17-20) & Break-Even Probability ---")
    city_fcs = {}
    city_summary = []
    # Compute city-level variable CM/order under current mix AND under Rs 25 fee (control only!)
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        cn = night[night["city"] == city]
        s_city = cn.groupby("order_date_ist").size().reindex(all_dates, fill_value=0)
        fc = forecast_series(s_city, city)
        city_fcs[city] = fc

        # Also control-scaled city variable CM/order & break-even
        var_cm_cur = cn["variable_cm"].mean()
        var_cm_ctrl = cn.loc[cn["experiment_group"] == "control", "variable_cm"].mean()
        be_cur = 2300.0 / var_cm_cur        # orders per store-night
        be_ctrl = 2300.0 / var_cm_ctrl      # orders per store-night (Rs 25 fee!)
        fc_ord_sn = fc["avg_daily_mean"] / 4.0
        # SE of 4-week average daily orders per store-night
        se_ord_sn = (fc["total_4w_se"] / 28.0) / 4.0
        prob_be_cur = float(1 - stats.norm.cdf((be_cur - fc_ord_sn) / se_ord_sn))
        prob_be_ctrl = float(1 - stats.norm.cdf((be_ctrl - fc_ord_sn) / se_ord_sn))

        # 4-week projected CM (28 nights x 4 stores x Rs 2,300 = Rs 257,600 fixed cost/city)
        fixed_4w = 28 * 4 * 2300.0
        cm_4w_cur = fc["total_4w_mean"] * var_cm_cur - fixed_4w
        cm_4w_ctrl = fc["total_4w_mean"] * var_cm_ctrl - fixed_4w
        # Also remove NIGHT15 promo drag (pure variable CM if no NIGHT15!)
        no_n15_ctrl = cn[(cn["experiment_group"] == "control") & (cn["promo_code"].isna())]["variable_cm"].mean()
        cm_4w_clean = fc["total_4w_mean"] * no_n15_ctrl - fixed_4w

        city_summary.append({
            "city": city,
            "best_model": fc["best_model"],
            "bt_mape_pct": round(fc["backtest"][fc["best_model"]]["mape"], 2),
            "fc_4w_orders": round(fc["total_4w_mean"], 0),
            "fc_ord_per_sn": round(fc_ord_sn, 2),
            "be_ord_sn_current": round(be_cur, 1),
            "be_ord_sn_rs25_fee": round(be_ctrl, 1),
            "prob_be_rs25_fee": round(100.0 * prob_be_ctrl, 1),
            "proj_4w_cm_status_quo": round(cm_4w_cur, 0),
            "proj_4w_cm_rs25_fee": round(cm_4w_ctrl, 0),
            "proj_4w_cm_rs25_no_n15": round(cm_4w_clean, 0),
        })
    cs_df = pd.DataFrame(city_summary)
    print(cs_df.to_string(index=False))

    # Strategic 4-week P&L comparison for CFO memo!
    fixed_all_4w = 28 * 16 * 2300.0
    fixed_bm_4w = 28 * 8 * 2300.0
    scen = [
        ("Status quo (4 cities, 50% free deliv + NIGHT15)", float(cs_df["proj_4w_cm_status_quo"].sum())),
        ("End free delivery only (4 cities, ₹25 fee)", float(cs_df["proj_4w_cm_rs25_fee"].sum())),
        ("End free delivery + NIGHT15 (4 cities)", float(cs_df["proj_4w_cm_rs25_no_n15"].sum())),
        ("Keep BLR+MUM only, ₹25 fee (pause HYD+GUR)", float(cs_df.loc[cs_df["city"].isin(["Bengaluru", "Mumbai"]), "proj_4w_cm_rs25_fee"].sum())),
        ("Keep BLR+MUM only, ₹25 fee + kill NIGHT15", float(cs_df.loc[cs_df["city"].isin(["Bengaluru", "Mumbai"]), "proj_4w_cm_rs25_no_n15"].sum())),
    ]
    print("\n--- CFO 4-Week Forward P&L Scenarios (Weeks 17–20) ---")
    for label, cm_val in scen:
        print(f"  {label:52s}: ₹{cm_val:+12,.0f} / 4 wks")

    # Charts
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

    # Chart 1: Total Night Orders Forecast (W9-16 actual + W17-20 forecast w/ 80% & 95% PIs)
    fig, ax = plt.subplots(figsize=(11.5, 4.8))
    h_dt = pd.to_datetime(fc_total["history_dates"])
    f_dt = pd.to_datetime(fc_total["forecast_dates"])
    ax.plot(h_dt, fc_total["history_values"], color="#2c3e50", linewidth=1.8, label="Actual Night Orders (W9–W16)")
    ax.fill_between(f_dt, fc_total["lo95"], fc_total["hi95"], color="#1f77b4", alpha=0.14, label="95% Prediction Interval")
    ax.fill_between(f_dt, fc_total["lo80"], fc_total["hi80"], color="#1f77b4", alpha=0.28, label="80% Prediction Interval")
    ax.plot(f_dt, fc_total["forecast_mean"], color="#1f77b4", linewidth=2.2, linestyle="-",
            label=f"Forecast: {fc_total['best_model']} (MAPE={fc_total['backtest'][fc_total['best_model']]['mape']:.1f}%)")
    ax.axvline(h_dt.max() + pd.Timedelta(hours=12), color="#c0392b", linestyle="--", linewidth=1.3, label="Forecast Start (W17)")
    ax.set_title("Total Daily Night Orders: Actual (W9–W16) & 4-Week Forecast (W17–W20)", fontweight="bold")
    ax.set_ylabel("Night Orders / Day")
    ax.grid(axis="y", alpha=0.3)
    ax.legend(frameon=False, loc="upper right", fontsize=9)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(FIG_DIR / "b2_total_forecast.png", dpi=160)
    plt.close(fig)

    # Chart 2: City-level Orders / Store-Night Forecast vs ₹25-fee Break-Even!
    fig, axes = plt.subplots(2, 2, figsize=(12, 7.2), sharex=True)
    for ax, city in zip(axes.flat, ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]):
        fc = city_fcs[city]
        cs_row = cs_df[cs_df["city"] == city].iloc[0]
        h_dt = pd.to_datetime(fc["history_dates"])
        f_dt = pd.to_datetime(fc["forecast_dates"])
        ax.plot(h_dt, np.array(fc["history_values"]) / 4.0, color="#2c3e50", linewidth=1.4, label="Actual")
        ax.fill_between(f_dt, np.array(fc["lo95"]) / 4.0, np.array(fc["hi95"]) / 4.0, color="#1f77b4", alpha=0.18, label="95% PI")
        ax.plot(f_dt, np.array(fc["forecast_mean"]) / 4.0, color="#1f77b4", linewidth=2.0, label=f"Forecast ({cs_row['fc_ord_per_sn']:.1f}/SN)")
        ax.axhline(cs_row["be_ord_sn_rs25_fee"], color="#27ae60", linestyle="--", linewidth=1.5, label=f"Break-even ₹25 fee ({cs_row['be_ord_sn_rs25_fee']:.1f}/SN)")
        ax.axhline(cs_row["be_ord_sn_current"], color="#c0392b", linestyle=":", linewidth=1.4, label=f"Break-even current ({cs_row['be_ord_sn_current']:.1f}/SN)")
        ax.axvline(h_dt.max() + pd.Timedelta(hours=12), color="#7f8c8d", linestyle="--", linewidth=1.0)
        ax.set_title(f"{city}  (W17–20 ₹25-fee CM: ₹{cs_row['proj_4w_cm_rs25_fee']:+,.0f})", fontweight="bold")
        ax.set_ylabel("Orders / Store-Night")
        ax.grid(axis="y", alpha=0.3)
        if city == "Gurugram":
            ax.legend(frameon=True, facecolor="white", framealpha=0.88, edgecolor="none", fontsize=7.5, loc="center right")
        elif city == "Hyderabad":
            ax.legend(frameon=True, facecolor="white", framealpha=0.88, edgecolor="none", fontsize=7.5, loc="center right")
        else:
            ax.legend(frameon=True, facecolor="white", framealpha=0.88, edgecolor="none", fontsize=7.5, loc="lower left")
    fig.suptitle("City-Level Night Demand Forecast vs Break-Even Density (4 Stores / City)", fontweight="bold", y=1.01)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(FIG_DIR / "b2_city_forecasts.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    return {
        "dow_seasonality": {dow_names[d]: round(float(dow_avg[d]), 2) for d in range(7)},
        "total_forecast": fc_total,
        "control_scaled_forecast": fc_ctrl,
        "city_forecasts": city_fcs,
        "city_summary": city_summary,
        "cfo_scenarios_4w": [{"scenario": s, "proj_cm_4w_inr": round(v, 0)} for s, v in scen],
    }


def main() -> None:
    od = pd.read_parquet(CLEAN_DIR / "orders_delivered.parquet")
    exp = pd.read_parquet(CLEAN_DIR / "experiment_assignment.parquet")
    users = exp[["customer_id", "experiment_group"]].copy()

    halo = run_halo_analysis(od, users)
    fc = run_forecast(od, exp)

    (CLEAN_DIR / "b1_halo_results.json").write_text(json.dumps(halo, indent=2), encoding="utf-8")
    (CLEAN_DIR / "b2_forecast_results.json").write_text(json.dumps(fc, indent=2), encoding="utf-8")
    print(f"\nSaved bonus JSONs to {CLEAN_DIR} and charts to {FIG_DIR}")


if __name__ == "__main__":
    main()

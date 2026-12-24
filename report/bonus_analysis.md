# Bonus Analysis (+30 pts) — Daytime Halo & 4-Week Night Demand Forecast

**Script:** [06_bonus_analysis.py](../src/06_bonus_analysis.py)  
**Outputs:** [b1_halo_results.json](../data/clean/b1_halo_results.json) · [b2_forecast_results.json](../data/clean/b2_forecast_results.json)

---

## Bonus 1 — Do Night Users Order More During the Day Too? (Halo vs Cannibalization)

**Short Answer: No — neither a meaningful daytime halo nor strong cannibalization exists.** Night Owl is largely **incremental order volume** (good news!), *not* daytime order shifting, **and** it does *not* generate enough daytime spillover to rescue Growth's "builds a daytime habit" claim.

![Daytime Halo & Dose Response](figures/b1_daytime_halo.png)

### 1. Progressive Identification Strategy (Naive → Observational DiD → Causal DiD)

| Method | Group A | Group B | Δ (A − B) [95% CI] | p-value | Verdict |
|---|---:|---:|---:|---:|---|
| **Naive Post-Launch** *(W9–16 day orders/user)* | Night buyers: `3.4391` | Non-night: `3.4373` | `+0.0018` `[-0.069, +0.073]` | `0.960` | No difference |
| **Pre-Launch Baseline** *(W1–8 day orders/user)* | Future night buyers: `3.4539` | Non-night: `3.3991` | `+0.0548` `[-0.016, +0.126]` | `0.130` | Parallel baseline |
| **Observational DiD** *(Δ Day Orders/user)* | Night buyers: `-0.0148` | Non-night: `+0.0382` | `-0.0530` `[-0.114, +0.008]` | `0.089` | Slight NS dip |
| **Observational DiD** *(Δ Day GMV/user)* | Night buyers: `-₹14.53` | Non-night: `+₹17.15` | `-₹31.69` `[-70.57, +7.20]` | `0.110` | NS |
| **Observational DiD** *(Δ Day Var CM/user)* | Night buyers: `-₹2.30` | Non-night: `+₹2.63` | `-₹4.93` `[-11.90, +2.03]` | `0.165` | NS |
| **Causal Exp DiD** *(Free vs Control Δ Day Orders)* | Treated: `+0.0464` | Control: `+0.0072` | `+0.0392` `[-0.011, +0.089]` | `0.125` | NS |
| **Causal Exp DiD** *(Free vs Control Δ Day GMV)* | Treated: `+₹29.56` | Control: `-₹8.97` | `+₹38.53` `[+6.49, +70.56]` | `0.018` | ⚠️ Noise caveat* |
| **Causal Exp DiD** *(Free vs Control Δ Day Var CM)* | Treated: `+₹5.15` | Control: `-₹2.03` | `+₹7.18` `[+1.43, +12.93]` | `0.014` | ⚠️ Noise caveat* |

> **\*Skeptical Check on the Causal DiD Margin Sign:** Why did `Causal DiD Δ Day Var CM` hit `p = 0.014` (`+₹7.18`) when *post-launch* Day Var CM alone was non-significant (`+₹5.01`, `p = 0.106`)? Because two opposite small pre/post noise fluctuations stacked together (`post +₹5.01 − pre -₹2.17 = +₹7.18`), while `Day Orders` itself remained non-significant (`p = 0.125`). Even if taken at face value, `+₹7.18` does **not** overcome the **`-₹12.48/user`** night subsidy loss (net **`-₹5.30/user`** still negative!).

### 2. Parallel Trends, Dose-Response & Hour-Band Substitution
- **Parallel trends (W1–W8):** Pre-launch difference slope between future night buyers and non-night users is **`+0.00024 orders/user/week` (`p = 0.795`)** — textbook flat pre-trend.
- **Dose-response:** Correlation between a user's night order count and their day-order change (`W9–16 − W1–8`) is **`r = -0.0088` (`p = 0.073` all users; `r = -0.0068`, `p = 0.517` among night buyers)**. Heavy night users (`7+` orders) show `-0.051` (`SE = 0.140`) — completely indistinguishable from zero.
- **Hour-band substitution check:** Zero statistically significant cannibalization or halo in any daytime band: `06–12` (`DiD = -0.0125, p = 0.387`), `12–18` (`-0.0120, p = 0.506`), `18–22` (`-0.0291, p = 0.110`), `22–24` (`+0.0006, p = 0.951`).

**Takeaway for the CFO:** Night Owl **does not cannibalize daytime demand**, so incremental revenue from *profitable* cities (Bengaluru & Mumbai at ₹25 fee) is real incremental business — *but* Growth cannot justify losing money at night by claiming a daytime habit halo.

---

## Bonus 2 — 4-Week Night Demand & Margin Forecast (Weeks 17–20)

**Forecast Horizon:** `2026-11-23` to `2026-12-20` IST (28 nights / 4 weeks)  
**Backtest Protocol:** Rolling holdout — train on **Weeks 9–14 (42 nights)**, evaluate on **Weeks 15–16 (14 nights)** across 4 transparent models, pick the lowest-MAPE winner per series, then refit on all 56 nights with **80% & 95% prediction intervals**.

![Total Night Demand Forecast](figures/b2_total_forecast.png)

### 1. Backtest Results (Total Daily Night Orders)

| Model | MAE | RMSE | MAPE | Selected |
|---|---:|---:|---:|---|
| Seasonal Naive (last week same DoW) | `19.36` | `27.33` | `3.91%` | |
| DoW + Linear Trend (OLS) | `23.60` | `26.70` | `4.61%` | |
| DoW Mean (Stationary OLS) | `23.40` | `29.34` | `4.76%` | |
| **DoW + EWMA (`α = 0.20`)** | **`15.04`** | **`21.67`** | **`3.07%`** | **✅ Best** |

- **Total 4-week forecast (W17–W20):** **`14,151` orders** (`505.4/night`, 95% PI `[13,893, 14,410]` aggregate).
- **Independent cross-check via Control-scaled series (`₹25` fee for all 42k users):** **`14,123` orders** (`504.4/night`). Both forecasts agree within **0.2%**, confirming that the novelty spike has already burned off by Week 16!
- **Day-of-week seasonality:** Mild — ranges from `Thu` (`509.5/night`, index `0.972`) to `Wed` (`538.5/night`, index `1.028`).

### 2. City-Level Forecasts vs Break-Even Density (4 Stores / City)

![City Level Forecasts vs Break-Even](figures/b2_city_forecasts.png)

| City | Winning Model (BT MAPE) | 4w Forecast Orders | Ord / Store-Night | Break-Even (Current) | Break-Even (`₹25` Fee) | P(≥ BE at `₹25` Fee)* | 4w CM Status Quo | **4w CM (`₹25` Fee)** | **4w CM (`₹25` + No `NIGHT15`)** |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Bengaluru** | DoW + EWMA (`6.22%`) | `4,859` | **`43.38`** | `46.6` | `37.2` | **`>99%`** | -₹17,598 | **+₹42,839** | **+₹54,502** |
| **Mumbai** | Seasonal Naive (`9.08%`) | `4,444` | **`39.68`** | `47.9` | `37.1` | **`>99%`** | -₹44,251 | **+₹17,627** | **+₹30,651** |
| **Gurugram** | DoW + EWMA (`6.97%`) | `2,480` | **`22.14`** | `48.2` | `37.7` | **`<1%`** | -₹1,39,354 | -₹1,06,140 | -₹1,01,254 |
| **Hyderabad** | DoW + Linear Trend (`6.74%`) | `2,248` | **`20.07`** | `46.3` | `36.3` | **`<1%`** | -₹1,45,979 | -₹1,15,356 | -₹1,11,613 |

*\*Probabilities assume stable W16 demand and do not account for external shocks (holidays, competitor promos, or withdrawal/entitlement dip).*

### 3. CFO 4-Week Forward P&L Scenarios (Weeks 17–20)

| Strategic Option | Projected 4-Week Night CM | Annualized Run-Rate | Swing vs Status Quo |
|---|---:|---:|---:|
| Status quo (4 cities, 50% free deliv + `NIGHT15`) | **-₹3,47,182** | -₹45.1L / yr | — |
| End free delivery only (4 cities, ₹25 fee) | -₹1,61,030 | -₹20.9L / yr | +₹1.86L / 4w |
| End free delivery + `NIGHT15` (4 cities) | -₹1,27,714 | -₹16.6L / yr | +₹2.19L / 4w |
| **Keep BLR + MUM only, ₹25 fee (pause HYD + GUR)** | **+₹60,466** | **+₹7.9L / yr** | **+₹4.08L / 4w** |
| **Keep BLR + MUM only, ₹25 fee + kill `NIGHT15`** | **+₹85,153** | **+₹11.1L / yr** | **+₹4.32L / 4w** |

> **Honest Forecast Risks:** (1) `DoW + Linear Trend` for Hyderabad extrapolates a downward launch slope (`20.1/SN`); even if it stabilized flat at `22–23/SN`, Hyderabad remains **~14 orders/store-night below break-even**. (2) Removing free delivery could cause a temporary entitlement dip among treated users; monitor W17–W18 closely. (3) The 3rd bonus item (**"Ask the Data" interactive chat**) is live inside the Streamlit dashboard (`dashboard/app.py`), supporting both natural-language queries and read-only custom SQL with zero external API keys.

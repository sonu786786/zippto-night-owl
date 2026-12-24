# M4 — Experiment Readout: Night Free Delivery vs Control

**Experiment Window:** Weeks 9–16 (`2026-09-28` to `2026-11-22` IST, 8 weeks / 56 nights)  
**Randomization Unit:** `customer_id` (`42,000` assigned users, all assigned `2026-09-28`)  
**Treatment:** `free_delivery` (`₹0` night delivery fee, `n = 21,098`) vs `control` (`₹25` night delivery fee, `n = 20,902`)  
**Compliance:** **100%** (`15,754/15,754` treated night orders paid `₹0`; `13,589/13,589` control night orders paid `₹25`)  
**Script:** [05_experiment_readout.py](../src/05_experiment_readout.py) · **Results JSON:** [m4_experiment_results.json](../data/clean/m4_experiment_results.json)

---

## Executive Verdict

**End free delivery immediately.** While the 8-week average shows a statistically significant **`+14.85%` lift in night orders per assigned user** (`p = 1.7e-10`), **two decisive findings kill the business case**:
1. **Severe Novelty Decay:** Weekly lift collapsed from **`+36.57%` in Week 9** to **`-0.03%` in Week 16** (`p = 0.994`; linear slope **`-4.26 pp/week`**, `R² = 0.814`, `p = 0.0022`).
2. **Severe Margin Destruction:** Even averaged over all 8 weeks (including the launch spike), free delivery reduced **night variable CM per assigned user by `-₹12.48` (`-30.96%`, bootstrap 95% CI `[-34.3%, -27.6%]`, `p = 5.5e-48`)** — and **total Day+Night variable CM per user by `-₹7.47` (`-2.01%`, `p = 0.020`)**. In Week 16 alone, it burned **`-₹2.17/user/week`** for **0% extra orders**.

---

## 1. Randomization, SRM & Pre-Launch Balance Checks

| Check | Treatment (`free_delivery`) | Control | Test Stat | p-value | Status |
|---|---:|---:|---:|---:|---|
| **Sample Ratio (SRM)** | `21,098` (50.23%) | `20,902` (49.77%) | $\chi^2 = 0.9147$ | `0.3389` | ✅ Pass |
| **City Distribution** | 4 cities (`49.97%–50.53%` treated) | 4 cities | $\chi^2 = 2.4062$ | `0.4925` | ✅ Pass |
| **Pre-launch Orders / User (W1–W8)** | `3.4076` | `3.4141` | `diff = -0.0065` | `0.8257` | ✅ Pass |
| **Pre-launch GMV / User (W1–W8)** | `₹1,961.78` | `₹1,972.91` | `diff = -₹11.13` | `0.5337` | ✅ Pass |
| **Pre-launch Variable CM / User** | `₹331.40` | `₹333.57` | `diff = -₹2.17` | `0.4845` | ✅ Pass |
| **Pre-launch Refund GMV / User** | `₹36.49` | `₹34.54` | `diff = +₹1.95` | `0.1363` | ✅ Pass |
| **Account Tenure (days)** | `253.62` | `256.57` | `diff = -2.95 days` | `0.0088` | ⚠️ Small imbalance |
| **Pre-launch Conversion (≥1 order)** | `86.82%` | `85.77%` | `diff = +1.05 pp` | `0.0017` | ⚠️ Small imbalance |

*Honest note on the two flagged covariates:* Testing 8 covariates increases the chance of small false-positive imbalances; both are small in magnitude (`~1%` tenure, `+1.05 pp` pre-launch binary activity). Crucially, pre-launch day orders show **near-zero correlation with night orders** (`CUPED θ = 0.0042`, **0.0% variance reduction**, estimate unchanged at `+0.0966` orders/user, `p = 1.6e-10`), so these imbalances cannot explain either the `-₹12.48/user` loss or the `+36.6% → 0%` decay.

---

## 2. Primary Treatment Effects (User-Level, Weeks 9–16)

All causal metrics use **all assigned users** (`21,098` vs `20,902`) as the denominator.

| Metric | Free Delivery | Control | Abs Δ [95% CI] | % Lift [Bootstrap 95% CI] | p-value |
|---|---:|---:|---:|---:|---:|
| **Night Conversion (≥1 order)** | `21.53%` | `21.18%` | `+0.35 pp` `[-0.43, +1.14]` | `+1.67%` `[-2.07%, +5.40%]*` | `0.377` |
| **Night Orders / User** *(Q12)* | **`0.7467`** | **`0.6501`** | **`+0.0966`** `[+0.0670, +0.1262]` | **`+14.85%`** `[+10.11%, +19.82%]` | `1.66e-10` *(MWU `0.016`)* |
| **Night GMV / User** | `₹355.09` | `₹308.51` | `+₹46.57` `[+32.03, +61.11]` | `+15.10%` | `3.47e-10` |
| **Night Net Rev / User** | `₹76.36` | `₹82.56` | **`-₹6.20`** `[-9.67, -2.73]` | **`-7.51%`** | `4.61e-04` |
| **Night Variable CM / User** | **`₹27.82`** | **`₹40.30`** | **`-₹12.48`** `[-14.16, -10.80]` | **`-30.96%`** `[-34.27%, -27.59%]` | **`5.50e-48`** |
| **Night Var CM (−22% Ref) / User** | `₹25.71` | `₹38.44` | `-₹12.73` `[-14.35, -11.12]` | `-33.13%` | `7.31e-54` |
| **Night Var CM (−100% Ref) / User** | `₹18.22` | `₹31.86` | `-₹13.64` `[-15.38, -11.90]` | `-42.82%` `[-46.93%, -38.36%]` | `3.45e-53` |
| **Day Orders / User (W9–W16)** | `3.4539` | `3.4213` | `+0.0326` `[-0.0260, +0.0912]` | `+0.95%` `[-0.71%, +2.73%]` | `0.275` *(NS)* |
| **Day Variable CM / User (W9–W16)** | `₹336.55` | `₹331.54` | `+₹5.01` `[-1.07, +11.09]` | `+1.51%` | `0.106` *(NS)* |
| **Total Orders / User (Day+Night)** | `4.2006` | `4.0714` | `+0.1292` `[+0.0635, +0.1949]` | `+3.17%` | `1.16e-04` |
| **Total Var CM / User (Day+Night)** | **`₹364.37`** | **`₹371.84`** | **`-₹7.47`** `[-13.77, -1.16]` | **`-2.01%`** `[-3.73%, -0.33%]` | **`0.020`** |

*\*Relative lift CI for conversion uses the delta method.*

**Important behavioral insight:** Free delivery did **not** meaningfully recruit *new* night customers (`+0.35 pp` conversion, `p = 0.377`) or shrink basket size (`order-level AOV: ₹475.54 vs ₹474.54, p = 0.707`). Instead, it **subsidized already-willing night buyers** to order slightly more often during the initial launch weeks (`3.47 vs 3.07` orders/buyer; repeat rate `88.11% vs 83.26%`, diagnostic non-causal).

---

## 3. Novelty / Decay Analysis (Weeks 9–16)

![Weekly Novelty Effect](figures/m4_weekly_novelty.png)

| Week | Treated Orders | Control Orders | Treat Ord/User | Ctrl Ord/User | **% Lift [95% CI]** | p-value | **CM Δ / User** |
|---:|---:|---:|---:|---:|---:|---:|---:|
| **W9** | 2,287 | 1,659 | `0.10840` | `0.07937` | **+36.57%** `[+26.6, +46.5]` | `5.6e-17` | **-₹0.77** |
| **W10** | 2,117 | 1,649 | `0.10034` | `0.07889` | **+27.19%** `[+17.9, +36.5]` | `1.3e-10` | **-₹1.18** |
| **W11** | 2,012 | 1,779 | `0.09536` | `0.08511` | **+12.05%** `[+3.9, +20.3]` | `0.0023` | **-₹1.76** |
| **W12** | 1,908 | 1,652 | `0.09044` | `0.07904` | **+14.42%** `[+5.9, +22.9]` | `0.00038` | **-₹1.50** |
| **W13** | 1,863 | 1,675 | `0.08830` | `0.08014` | **+10.19%** `[+1.9, +18.5]` | `0.0112` | **-₹1.65** |
| **W14** | 1,934 | 1,703 | `0.09167` | `0.08148` | **+12.51%** `[+4.2, +20.8]` | `0.0017` | **-₹1.63** |
| **W15** | 1,856 | 1,711 | `0.08797` | `0.08186` | **+7.47%** `[-0.7, +15.6]` | `0.0620` | **-₹1.83** |
| **W16** | 1,777 | 1,761 | `0.08423` | `0.08425` | **-0.03%** `[-7.5, +7.4]` | **`0.9940`** | **-₹2.17** |

- **Linear decay test (W9 → W16):** **`-4.26 pp / week`** (`R² = 0.814`, `p = 0.0022`).
- **Source of decay:** Treated orders/user fell significantly (`-0.00291/user/wk`, `p = 0.0017`), while control remained flat/slightly rising (`+0.00047/user/wk`, `p = 0.227`).
- **Pooled windows:** Early (W9–W10) **`+31.90%`** → Mid (W11–W12) **`+13.19%`** → Late (W13–W16) **`+7.46%`**, reaching **exact parity (`-0.03%`) in Week 16**.

---

## 4. Segment Heterogeneity (City & Pre-Launch Activity Cohort)

![City Heterogeneity](figures/m4_city_hte.png)

### By City (All 4 Lose Margin!)
| City | Users | Ord/User % Lift | Ord p-val | **CM Δ / User [95% CI]** | CM p-val | Est. 8w CM Hit (if 100% Free) |
|---|---:|---:|---:|---:|---:|---:|
| **Bengaluru** | 14,374 | `+10.74%` | `0.0057` | **-₹12.85** `[-15.73, -9.98]` | `2.0e-18` | -₹1,84,744 |
| **Mumbai** | 12,641 | `+18.12%` | `0.00002` | **-₹12.26** `[-15.31, -9.22]` | `3.3e-15` | -₹1,55,040 |
| **Hyderabad** | 7,458 | `+10.47%` | `0.0558` | **-₹14.23** `[-18.24, -10.22]` | `3.8e-12` | -₹1,06,107 |
| **Gurugram** | 7,527 | `+21.88%` | `0.00015` | **-₹10.43** `[-14.38, -6.47]` | `2.4e-07` | -₹78,475 |

### By Pre-Launch Day Order Cohort (W1–W8)
| Cohort | Users | Ord/User % Lift | Ord p-val | **CM Δ / User** | CM p-val |
|---|---:|---:|---:|---:|---:|
| 0 orders (Dormant) | 5,756 | `+30.09%` | `0.00001` | **-₹8.19** | `2.5e-04` |
| 1–2 orders (Light) | 14,164 | `+10.46%` | `0.0081` | **-₹13.42** | `4.9e-20` |
| 3–5 orders (Medium) | 13,527 | `+11.08%` | `0.0057` | **-₹13.76** | `2.0e-19` |
| 6+ orders (Heavy) | 8,553 | `+18.75%` | `0.00028` | **-₹11.83** | `1.1e-09` |

Every single city and every single customer segment loses statistically significant variable contribution margin under free delivery.

---

## 5. Threats to Validity ("Could the Experiment Result Be Wrong?")

1. **`NIGHT15` promo confounding?** ✅ **No** — promo usage is balanced (`18.25%` control vs `18.01%` treated, `χ² = 0.27, p = 0.602`).
2. **Differential cancellations or refunds?** ✅ **No** — cancellation rates (`3.93%` vs `4.24%`, `p = 0.188`), refund order share (`p = 0.618`), and refund GMV % (`2.73%` vs `2.70%`) are indistinguishable.
3. **Rider congestion / SUTVA interference?** ⚠️ **Mild risk, not significant here** — treated and control users share the same 60 riders/city. Daily city night volume correlates mildly positively with average delivery minutes (`r = +0.06` Gurugram to `+0.21` Mumbai, all `p = 0.12–0.64`). At higher volume spikes (e.g., rolling free delivery to 100% of users), congestion could erode on-time % further.
4. **Why we could still be wrong (strategic caveats):**
   - **Pre-launch balance warning:** `tenure_days` (`p = 0.0088`) and `pre_converted` (`p = 0.0017`) differed slightly between arms (discussed in §1).
   - **Long-term habit beyond 8 weeks?** Unlikely to rescue free delivery *as a standing subsidy* since the lift already converged to `0.0%` by Week 16, though **short-term first-order free delivery for dormant users (`+30.1%` lift)** could be tested separately with a hard cap.
   - **Fixed store cost allocation:** We intentionally evaluated the experiment on **variable CM per assigned user** (not fully loaded CM/order) because fixed store cost (`₹20.61L`) does not vary with user assignment. Including it would only amplify the case against paying subsidies for zero incremental Week 16 orders.
   - **Reversal risk / holdback test:** When removing free delivery for treated users, keep a small 5–10% holdback or run a 2-week switchback test to verify whether treated users drop sharply below control (withdrawal/entitlement effect) or stay at control baseline.

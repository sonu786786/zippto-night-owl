# CFO Memo — Zippto Night Owl: Decision & 30-Day Plan

**To:** CFO & Leadership Team  
**From:** Data Analytics  
**Date:** 24 December 2026  
**Subject:** Night Owl (`00:00–04:00 IST`) — End Free Delivery, Pause Low-Density Cities, Keep High-Density Core

---

## Decision

**Do NOT kill Night Owl across the board — and do NOT continue free delivery.**  
1. **End free night delivery immediately** across all cities (restore the `₹25` fee) and **sunset `NIGHT15`**.  
2. **Keep Night Owl running in Bengaluru and Mumbai** (both profitable once the ₹25 fee is restored).  
3. **Pause Night Owl in Hyderabad and Gurugram** until local order density approaches `~37` orders/store-night (or test a leaner operating model such as 1–2 hub stores instead of 4 per city).

**Expected Financial Impact (Weeks 17–20):** Swings 4-week night contribution margin from **−₹3,47,182 (`−₹45.1L/yr`)** under status quo to **+₹85,153 (`+₹11.1L/yr`)** — a **+₹4.32L / 4-week (+₹56.2L annualized) turnaround**.

---

## 3 Pieces of Evidence

### 1. Losses are driven by thin store density & subsidies — *not* broken order economics
Over Weeks 9–16 (`29,343` night orders; `₹9.51 Cr` total net GMV), Night Owl lost **−₹6,31,513 (`−₹21.52/order`)** on a fully loaded basis (`−₹34.44/order` worst-case if refunded goods are 100% written off). **Yet every city is variable-CM positive (`+₹47.68` to `+₹49.65/order`).** Fixed store cost (`₹2,300/store-night`, `₹20.61L` total) drives the gap:

- **Hyderabad (`22.6` ord/SN)** & **Gurugram (`23.4` ord/SN)** lose **`−₹52.14`** and **`−₹50.65/order`** — **83.8% (`₹5.29L`) of total night losses**.
- **Bengaluru (`45.0` ord/SN)** & **Mumbai (`40.1` ord/SN)** sit at **`−₹1.77`** and **`−₹9.41/order`** — clearing their ₹25-fee break-even (`~37` ord/SN) with forecast 4-week CM of **`+₹54.5k`** (BLR) and **`+₹30.7k`** (MUM) once free delivery and `NIGHT15` (`₹3.18L` drag) end.

### 2. Free delivery failed commercially *and* financially (novelty collapse to zero)
In the randomized experiment (`21,098` free delivery vs `20,902` control; SRM `p = 0.339`, 100% compliance), the headline **`+14.85%` order lift** masks a sharp novelty decay:

- Weekly lift plunged from **`+36.57%` (W9)** to **`−0.03%` (W16, `p = 0.994`)** — slope **`−4.26 pp/week`** (`R² = 0.814`, `p = 0.0022`).
- It did **not** recruit new night buyers (`+0.35 pp` conversion, `p = 0.377`), and **destroyed −₹12.48/assigned user (`−30.96%`, bootstrap 95% CI `[-34.3%, -27.6%]`, `p = 5.5e-48`)** — **−₹7.47/user** even summing Day + Night. By W16, it burned **`−₹2.17/user/week`** for **0% incremental orders**.

### 3. Night Owl is incremental — but does *not* create a daytime habit halo
Growth's "builds a daytime habit" hypothesis is **not supported**: Difference-in-Differences (W9–16 vs W1–8; flat pre-trend `p = 0.795`) shows **`−0.053` day orders/user (`p = 0.089`)** for night buyers vs non-night, zero dose-response (`r = −0.009`), and no significant daytime lift from free delivery (`+0.95%`, `p = 0.275`). Good news: **there is no daytime cannibalization either** — so Bengaluru & Mumbai profits are true incremental margin. *(Bright spot: **85.72%** night repeat rate proves strong core demand where density exists.)*

---

## Key Risks & Mitigations

| Risk | Why It Matters | Mitigation / Kill-Switch |
|---|---|---|
| **Entitlement dip on fee restoration** | Treated users may churn temporarily in W17–W18 when `₹25` returns. | Keep a 10% holdback or run a 2-week phased rollout; review retention if W17–18 orders drop `>15%` below control baseline (`~37` ord/SN). |
| **Higher night refunds & slower actual delivery** | Night refund rate is **2.72%** vs **1.81%** day (+50%); `80.31%` on-time % relies on a **15-min SLA** vs 10-min day (actual `12.5 min` vs `9.1 min`). | Audit night picker QC & cold-chain errors in BLR/MUM; monitor rider congestion (`r = +0.21` hint in Mumbai, `p = 0.12`). |
| **Forecast & hub-store opportunity** | Pausing HYD/GUR exits demand prematurely if 1–2 hub stores could serve those cities profitably. | Re-test **1 hub store/city** in HYD/GUR (breakeven `~37` orders across the whole city — current demand is `90–94/night`!) after stabilizing BLR/MUM. |
| **Pre-launch covariate blip** | Slight tenure (`−3 days, p = 0.009`) & pre-conversion (`+1.05 pp, p = 0.002`) imbalances in experiment. | CUPED verified `0.0%` variance link to night orders; cannot alter the `+36.6% → 0%` decay or `−₹12.48/user` loss. |

---

## 30-Day Execution Plan
- **Week 17:** Turn off free delivery & `NIGHT15` in all 4 cities; announce pause in Hyderabad & Gurugram (or pilot 1-hub consolidation test).
- **Weeks 18–19:** Track BLR/MUM orders/store-night vs **`37.2` break-even floor**, refund rate (`target <2.0%`), and actual delivery time.
- **Week 20:** Re-evaluate **1-hub night test** for Hyderabad & Gurugram only if BLR/MUM stay **CM-positive (`>₹5/order`)** for 3 consecutive weeks.

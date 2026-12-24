# M2 — Unit Economics & Contribution Margin Waterfall

**Period:** Since launch (`2026-09-28` to `2026-11-22` IST, Weeks 9–16, exact 56 nights)  
**SQL:** [02_unit_economics.sql](../sql/02_unit_economics.sql) · **Runner & Cross-Check:** [04_run_step2_step3.py](../src/04_run_step2_step3.py)  
**Formula (`cost_sheet.json`):**
$$\text{Net Revenue} = 0.22 \times (\text{GMV} - \text{Discount}) + \text{Delivery Fee}$$
$$\text{Contribution Margin} = \text{Net Revenue} - \text{Rider Cost} - \text{Packaging (₹7)} - \text{Night Store Cost (₹2,300 / store-night)}$$

> Fixed night store cost applies to all **16 night-enabled stores × 56 nights = 896 store-nights = ₹2,060,800.00**, built from a full `store × date` spine (`store_nights_spine`, which guarantees zero-order nights are never dropped; actual min orders/store-night = `10`).

---

## 1. Executive Answer: Are Night Orders Making or Losing Money?

**On a fully loaded basis, night orders lose money (`-₹21.52/order`, `-₹6,31,513` over 8 weeks).**  
**On a variable (marginal) basis, every single city is positive (`+₹47.68` to `+₹49.65/order`).**  
The losses are driven by **two compounding causes**:
1. **Insufficient order density to absorb the ₹2,300 fixed store-night cost** in Gurugram (`23.4` ord/store-night) and Hyderabad (`22.6` ord/store-night) — which account for **83.8%** (`₹5.29L` of `₹6.32L`) of total night losses.
2. **Delivery fee waiver & promos** cutting variable CM from **`₹61.99/order`** (full ₹25 fee, control) to **`₹37.26/order`** (free delivery), while `NIGHT15` discounts add another `₹3.18L` (`₹59.82/promo order`).

---

## 2. Day vs Night Waterfall (Since Launch, Per Order)

| Metric | Night (`00:00–04:00 IST`) | Day (All Other Hours IST) | Night vs Day Δ |
|---|---:|---:|---:|
| Delivered Orders | **29,343** | **144,383** | 16.89% share |
| Gross GMV (AOV) | ₹475.08 | ₹575.30 | -₹100.22 (-17.4%) |
| − Discounts | -₹10.84 | -₹11.73 | +₹0.89 |
| Gross Margin on Goods (22%) | ₹102.13 | ₹123.99 | -₹21.86 |
| + Delivery Fee | +₹11.58 | +₹15.00 | -₹3.42 |
| **= Net Revenue / Order** | **₹113.71** | **₹138.99** | **-₹25.28** |
| − Rider Cost / Order | -₹58.00 | -₹34.81 | -₹23.19 |
| − Packaging Cost / Order | -₹7.00 | -₹7.00 | ₹0.00 |
| **= Variable CM / Order** | **+₹48.71** | **+₹97.17** | **-₹48.46** |
| − Fixed Night Store Cost / Order | -₹70.23 | ₹0.00 | -₹70.23 |
| **= Fully Loaded CM / Order** | **-₹21.52** | **+₹97.17** | **-₹118.69** |
| **Total CM (8 weeks)** | **-₹6,31,513.43** | **+₹1,40,30,313.76** | **-4.53% of Night GMV** |

*Note on rounding:* component figures are rounded to 2 decimals independently.

---

## 3. Contribution Margin by Hour Band (Since Launch)

| Hour Band (IST) | Orders | AOV (GMV) | Net Rev / Ord | Rider / Ord | Pkg / Ord | Store / Ord | CM / Order | Total CM (INR) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **00–04 Night** | 29,343 | ₹475.08 | ₹113.71 | ₹58.00 | ₹7.00 | ₹70.23 | **-₹21.52** | **-₹6,31,513.43** |
| 06–12 Morning | 30,545 | ₹573.51 | ₹138.61 | ₹34.00 | ₹7.00 | ₹0.00 | **+₹97.61** | +₹29,81,613.32 |
| 12–18 Afternoon | 49,634 | ₹577.25 | ₹139.42 | ₹34.00 | ₹7.00 | ₹0.00 | **+₹98.42** | +₹48,84,796.40 |
| 18–22 Evening | 49,548 | ₹574.40 | ₹138.77 | ₹34.00 | ₹7.00 | ₹0.00 | **+₹97.77** | +₹48,44,531.53 |
| 22–24 Late Eve | 14,656 | ₹575.48 | ₹139.02 | ₹42.00 | ₹7.00 | ₹0.00 | **+₹90.02** | +₹13,19,372.51 |

*(No orders exist in `04:00–06:00 IST` — stores are closed during that window.)*

---

## 4. City-Level Night Unit Economics & Break-Even Density (Since Launch)

Each city has **4 night-enabled stores × 56 nights = 224 store-nights = ₹5,15,200 fixed cost**.

| City | Night Orders | Orders / Store-Night | Variable CM / Ord | Fixed Store / Ord | **Base CM / Ord** | Total Night CM | Break-Even Ord / SN (Current) | **CM / Ord if Full ₹25 Fee** | Break-Even Ord / SN (₹25 Fee) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Hyderabad** | 5,061 | 22.59 | +₹49.65 | ₹101.80 | **-₹52.14** | -₹2,63,896.17 | 46.3 | -₹39.03 | 36.6 |
| **Gurugram** | 5,239 | 23.39 | +₹47.68 | ₹98.34 | **-₹50.65** | -₹2,65,379.95 | 48.2 | -₹37.04 | 37.5 |
| **Mumbai** | 8,973 | 40.06 | +₹48.01 | ₹57.42 | **-₹9.41** | -₹84,421.58 | 47.9 | **+₹4.26** | 37.3 |
| **Bengaluru** | 10,070 | 44.96 | +₹49.39 | ₹51.16 | **-₹1.77** | -₹17,815.72 | 46.6 | **+₹11.49** | 36.7 |

**Key takeaway:** Removing the free-delivery subsidy drops break-even density by ~10 orders/store-night (`~47 → ~37`). Without assuming any demand drop, **Bengaluru and Mumbai both cross into positive unit economics**, while **Hyderabad and Gurugram still remain deeply unprofitable (`-₹37` to `-₹39/order`)** because they sit ~14 orders/store-night *below* even the ₹25-fee break-even threshold! *(Note: Removing free delivery WILL reduce orders somewhat — Step 4 quantifies that exact causal lift so we don't overstate post-subsidy profits.)*

---

## 5. Weekly Night Trend (Weeks 9–16)

| Week | Night Orders | Ord / Store-Night | AOV (GMV) | Avg Delivery Fee | Variable CM / Ord | Fixed Store / Ord | CM / Order | Total CM (INR) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| W9 | 3,946 | 35.23 | ₹468.94 | ₹10.51 | ₹46.32 | ₹65.28 | **-₹18.96** | -₹74,807.40 |
| W10 | 3,766 | 33.63 | ₹480.76 | ₹10.95 | ₹49.31 | ₹68.40 | **-₹19.09** | -₹71,907.15 |
| W11 | 3,791 | 33.85 | ₹473.86 | ₹11.73 | ₹48.53 | ₹67.95 | **-₹19.42** | -₹73,619.05 |
| W12 | 3,560 | 31.79 | ₹473.79 | ₹11.60 | ₹48.54 | ₹72.36 | **-₹23.82** | -₹84,807.77 |
| W13 | 3,538 | 31.59 | ₹475.65 | ₹11.84 | ₹49.09 | ₹72.81 | **-₹23.72** | -₹83,929.26 |
| W14 | 3,637 | 32.47 | ₹477.81 | ₹11.71 | ₹49.42 | ₹70.83 | **-₹21.40** | -₹77,843.32 |
| W15 | 3,567 | 31.85 | ₹472.87 | ₹11.99 | ₹48.62 | ₹72.22 | **-₹23.60** | -₹84,179.62 |
| W16 | 3,538 | 31.59 | ₹477.31 | ₹12.44 | ₹50.08 | ₹72.81 | **-₹22.73** | -₹80,419.86 |

*Early warning:* Night order volume **declined 10.3%** from W9 (`3,946`) to W16 (`3,538`) while **average delivery fee rose from `₹10.51` to `₹12.44`** — a strong clue that the `free_delivery` boost decayed over time (tested rigorously in Step 4).

---

## 6. Refund-Adjusted Margin Sensitivity

`cost_sheet.json` defines net revenue *before* refunds. Because night refund rate (`2.72%`) is higher than day (`1.81%`), we test two refund treatments:

| Segment | Base CM / Ord | Less 22% Margin on Refunds | Less 100% Refund GMV (Worst-Case Write-Off) | Base Total CM | Worst-Case Total CM |
|---|---:|---:|---:|---:|---:|
| **Night** | -₹21.52 | -₹24.36 | **-₹34.44** | -₹6,31,513.43 | -₹10,10,511.71 |
| **Day** | +₹97.17 | +₹94.88 | +₹86.76 | +₹1,40,30,313.76 | +₹1,25,26,531.01 |

**City-level worst-case (100% refund write-off):** Hyderabad `-₹63.64`, Gurugram `-₹63.53`, Mumbai `-₹22.73`, Bengaluru `-₹15.06`. The ranking and strategic conclusion hold under every refund assumption.

---

## 7. Promo Drag (`NIGHT15`) & Ops Note

- **`NIGHT15` promo:** used on `5,317` night orders (`18.1%`), average discount **`₹59.82`**, total discount **`₹3,18,078.94`**, cutting variable CM from **`₹51.21`** (no promo) to **`₹37.41`**.
- **On-time % caveat:** Night on-time % (`80.31%`) looks better than Day (`66.58%`) **only because night orders have a 15-minute SLA promise vs 10 minutes during the day**. Actual delivery time is slower at night (`12.51 min` avg vs `9.12 min` day).

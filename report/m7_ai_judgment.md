# M7 — AI Judgment Log

> **Purpose:** Honest, specific record of where AI accelerated this build, how every output was verified independently, and concrete mistakes AI actually made (and how they were caught).

---

## 1. Where AI Helped
- **Rapid, structured data profiling & pipeline scaffolding:** Generated the raw-string audit script ([01_profile_raw.py](../src/01_profile_raw.py)), reproducible Parquet + SQLite cleaning pipeline ([03_clean_pipeline.py](../src/03_clean_pipeline.py)), and standalone SQL deliverables ([02_unit_economics.sql](../sql/02_unit_economics.sql), [03_12_questions.sql](../sql/03_12_questions.sql)).
- **Statistical depth & speed:** Vectorized the 5,000-resample Poisson bootstrap CIs for user-level experiment metrics, CUPED variance reduction, DiD parallel-trends checks, and the 4-model rolling-holdout forecast backtest ([05_experiment_readout.py](../src/05_experiment_readout.py), [06_bonus_analysis.py](../src/06_bonus_analysis.py)).
- **End-to-end dashboard engineering:** Built the self-contained Streamlit + Altair dashboard ([dashboard/app.py](../dashboard/app.py)) with pre-aggregated `1.0 MB` Parquet cubes and an in-memory read-only SQLite "Ask the Data" tab.

---

## 2. How Every AI Output Was Verified
1. **Raw-to-clean conservation invariants (automated assertions):** Verified zero unmapped cities, zero duplicate `order_id`s, zero conflicting business fields inside all `3,702` duplicate pairs *after* normalization, zero orphan refunds (`10,005/10,005` matched via `-R` suffix), zero test orders left, and exact `896` store-nights (`16 × 56`).
2. **Dual-engine SQL ↔ pandas cross-check:** Executed all 12 questions in SQLite (`sql/03_12_questions.sql`) and independently recomputed Q1, Q3, Q4, Q5, Q6, Q8, Q9, and Q12 in pandas (`src/04_run_step2_step3.py`) — **0 discrepancies down to ₹0.01**.
3. **Dashboard KPI reconciliation:** Recomputed Q1–Q9 directly from the compressed `dashboard/data/` Parquet files (`cube`, `store_nights`, `cust_slice`) and confirmed exact match to SQLite, plus verified live rendering and filter interactions using `streamlit.testing.v1.AppTest`.
4. **Visual inspection of every chart:** Opened every generated PNG chart (`m4_*.png`, `b1_*.png`, `b2_*.png`) before finalizing — catching clipped labels (`-0.051` on `b1_daytime_halo.png`) and legend overlap (`b2_city_forecasts.png` Mumbai panel), then fixing both and re-inspecting.
5. **Statistical skepticism & assumption checks:** Checked `cost_sheet.json` formulas under 3 refund treatments (`base`, `-22%` margin, `-100%` write-off) and checked **multiple covariates + week-by-week novelty** rather than trusting the single headline Q12 `+14.85%` lift.

---

## 3. Concrete Places AI Was Wrong (or Nearly Misled Us)

| # | Real Mistake / Subtle Bug | How It Was Caught | Fix Applied |
|---:|---|---|---|
| **1** | **Streamlit `KeyError: 'store_nights'`** — AI wrote `d["store_nights"].to_sql(...)` in `build_ask_db()`, even though `load_data()` returned the key `"spine"`. | Automated `AppTest` smoke test immediately crashed with `KeyError` on first run. | Fixed key to `d["spine"]` and expanded `AppTest` to exercise every interactive flow (filters, NL Ask-the-Data, Custom SQL). |
| **2** | **Streamlit `Period Shortcut` did not update `Hour Band` multiselect after initial load** — AI used `default=default_hb`, which Streamlit ignores once a widget already exists in session state. | While testing `Night (00–04 IST)` programmatically in `AppTest`, the `Hour Band` filter stayed on all hours instead of switching to `00-04 Night`. | Replaced with `st.session_state["hb_select"]` + `on_change=_sync_period_shortcut`, then added an assertion confirming 1-click sync yields `29,343` orders and `₹-21.52` CM/order. |
| **3** | **Order-dependent naive duplicate comparison** — In `02_deep_dive_issues.py`, calling `.drop_duplicates(subset=["order_id"])` *before* deterministic sorting gave `23,837` naive night orders (`12,164` misclassified), whereas sorting `app` ahead of `legacy_pos` in `03_clean_pipeline.py` gave `23,876` (`12,071` misclassified). | Cross-comparing the exploratory script output against `m1_audit_summary.json` flagged the 39-row gap. | Enforced deterministic tie-breaking (`app` before `legacy_pos`) in the production pipeline — and verified `0` difference on *cleaned* IST timestamps. |
| **4** | **Near-trap in interpreting `p = 0.014` Causal DiD Day CM** — Naive reading of the script's output (`Causal DiD Δ Day Var CM = +₹7.18, p = 0.014`) would falsely claim *"free delivery caused a daytime margin halo!"* | Manual inspection showed *post-only* Day Var CM was non-significant (`+₹5.01, p = 0.106`), *pre-launch* was `-₹2.17 (p = 0.485)`, and `Day Orders` were flat (`p = 0.125`) — two opposite random noise swings stacked together. | Explicitly flagged it as a noise caveat in both the Bonus Report and CFO Memo instead of overclaiming a halo. |
| **5** | **Overconfident forecast probability (`100.0%` / `0.0%`)** — Normal-approx `prob_be_rs25_fee` printed `100.0%` for Bengaluru and `0.0%` for Gurugram/Hyderabad, treating model residual SE as capturing *all* real-world uncertainty. | Human sanity check: no 4-week demand forecast is literally 100.0% certain (holidays, fee-restoration churn, competitor promos). | Reframed in all reports as **`>99%` / `<1%` under stable W16 demand**, with explicit external-shock caveats. |

*Personal takeaway:* AI is fastest when treated like a sharp junior engineer who needs strict unit tests, reconciliation assertions, and skeptical statistical review — especially around tie-breaking, widget state, and reading p-values in context.

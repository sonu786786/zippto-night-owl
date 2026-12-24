# Zippto Night Owl: Are Late-Night Orders Making or Losing Money?

End-to-end data quality audit, unit economics, randomized experiment readout, demand forecast, and live dashboard analyzing Zippto's midnight–4 AM IST grocery delivery launch across 4 Indian cities (16 weeks, 340,249 raw order rows).

> **Decision:** **End free night delivery immediately** (Week 16 lift decayed to **−0.03%** while burning **−₹12.48/assigned user** over 8 weeks), **pause Hyderabad & Gurugram** (83.8% of night losses), and **operate Bengaluru & Mumbai at the ₹25 fee** (sunset `NIGHT15`) — projected **+₹4.32L / 4-week (+₹56.2L annualized) margin turnaround**.

---

## Live Links
- **Live Dashboard (Streamlit Community Cloud, public, no login):** https://zippto-night-owl-4xq85q5bsvpnrb9fjbqczv.streamlit.app/
- **Full Report PDF (CFO Memo on Page 1):** [report/zippto_night_owl_report.pdf](https://github.com/sonu786786/zippto-night-owl/blob/main/report/zippto_night_owl_report.pdf)
- **Dataset Overview (original):** [DATASET_README.md](DATASET_README.md) · [questions.md](questions.md)

---

## "What You Built, in 3 Lines" *(≤ 600 chars — copy straight into submission form)*
> Cleaned 340,249 raw rows into 316,981 delivered orders (fixing 3,702 post-norm duplicates, 102,224 UTC→IST timestamps, 13→4 city spellings, 900 test orders, and 10,005 refunds stamped +6h later) and answered all 12 SQL questions with zero pandas discrepancies. Found night loses −₹21.52/order (−₹6.32L total) driven by thin density in Hyderabad (−₹52.14) & Gurugram (−₹50.65), while free delivery's +14.85% lift collapsed to −0.03% by W16 (−₹12.48/user). Delivered a CFO memo, DiD halo check, 4-week forecast (+₹4.32L/4w swing), and public Streamlit dashboard with Ask-the-Data SQL.

*(Character count: 582 characters)*

---

## Key Headline Results

| Area | Headline Result | Report |
|---|---|---|
| **M1 Data Quality** | `340,249` raw → **`316,981`** delivered (`3,702` dupes removed, `102,224` UTC rows → IST, `10,005` `-R` refunds linked) | [m1_data_quality.md](report/m1_data_quality.md) |
| **M2 Unit Economics** | Night CM **`−₹21.52/order`** (`−₹6.32L`) vs Day **`+₹97.17/order`**; variable CM is positive in all 4 cities (`+₹48–50`) | [m2_unit_economics.md](report/m2_unit_economics.md) |
| **M3 12 Questions** | All 12 answers + exact reproducible SQLite SQL, cross-checked 100% against pandas | [m3_12_questions.md](report/m3_12_questions.md) |
| **M4 Experiment** | `+14.85%` order lift collapsed **`+36.6% (W9) → −0.03% (W16)`**; destroys **`−₹12.48/user`** (`p = 5.5e-48`) | [m4_experiment_readout.md](report/m4_experiment_readout.md) |
| **M5 Dashboard** | Interactive Streamlit + Altair dashboard (`1.0 MB` self-contained bundle) + **Ask the Data** SQL chat | [dashboard/app.py](dashboard/app.py) |
| **M6 CFO Memo** | Strictly 1-page executive memo: decision, 3 quantified pillars, risks & 30-day plan | [m6_cfo_memo.md](report/m6_cfo_memo.md) |
| **M7 AI Judgment** | Real session log: where AI helped, verification checks, and 5 real bugs/traps caught | [m7_ai_judgment.md](report/m7_ai_judgment.md) |
| **Bonus (+30 pts)** | DiD halo check (no halo / no cannibalization) + 4-week backtested forecast (`3.07% MAPE`) + Ask-the-Data | [bonus_analysis.md](report/bonus_analysis.md) |

---

## Repository Structure

```text
├── sql/
│   ├── 01_verify_m1.sql             # Independent SQL checks for M1 cleaning
│   ├── 02_unit_economics.sql        # M2 waterfalls, hour bands, city break-even, weekly trend
│   └── 03_12_questions.sql          # Exact standalone SQL for Q1–Q12
├── src/
│   ├── 01_profile_raw.py            # Raw profiling across all 7 source files
│   ├── 02_deep_dive_issues.py       # Root-cause audit (dupes, -R refunds +6h lag, UTC shifts)
│   ├── 03_clean_pipeline.py         # Reproducible cleaning → Parquet + SQLite DB + assertions
│   ├── 04_run_step2_step3.py        # Runs M2/M3 SQL + pandas cross-checks + sensitivities
│   ├── 05_experiment_readout.py     # SRM, A/A balance, bootstrap CIs, CUPED, novelty slope, charts
│   ├── 06_bonus_analysis.py         # DiD halo/cannibalization + 4-model backtested forecast
│   ├── 07_build_dashboard_data.py   # Exports compact 1.0 MB bundle for Streamlit deployment
│   └── 08_build_pdf_report.py       # Builds executive PDF report via Edge headless
├── dashboard/
│   ├── app.py                       # Streamlit + Altair dashboard (+ Ask the Data chat)
│   ├── requirements.txt             # Lightweight Cloud deployment dependencies
│   └── data/                        # Pre-aggregated Parquet cubes & JSON results (1.0 MB)
├── report/
│   ├── zippto_night_owl_report.pdf  # Final combined report (Page 1 = 1-page CFO Memo)
│   ├── m1_data_quality.md ... m7_ai_judgment.md, bonus_analysis.md
│   └── figures/                     # Publication-grade charts (m4_*, b1_*, b2_*)
└── cost_sheet.json, cost_rider_by_hour.csv, stores.csv, riders.csv, questions.md
```

---

## Reproducing Locally

1. Place the downloaded raw `orders.csv`, `customers.csv`, and `experiment_assignment.csv` in the repo root (excluded from Git via `.gitignore` due to size).
2. Run the pipeline end-to-end:
   ```bash
   pip install -r dashboard/requirements.txt scipy matplotlib seaborn markdown
   python src/03_clean_pipeline.py
   python src/04_run_step2_step3.py
   python src/05_experiment_readout.py
   python src/06_bonus_analysis.py
   python src/07_build_dashboard_data.py
   python src/08_build_pdf_report.py
   ```
3. Launch the interactive dashboard (works standalone using the committed `dashboard/data/` bundle — no raw CSV needed!):
   ```bash
   streamlit run dashboard/app.py
   ```

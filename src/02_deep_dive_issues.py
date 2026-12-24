"""Deep dive into specific data quality traps found in 01_profile_raw.py."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
raw = pd.read_csv(ROOT / "orders.csv", dtype=str, keep_default_na=False)
stores = pd.read_csv(ROOT / "stores.csv")
riders = pd.read_csv(ROOT / "riders.csv")
customers = pd.read_csv(ROOT / "customers.csv")

# Map raw cities to canonical
CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}
raw["city_clean"] = raw["city"].str.strip().str.lower().map(CITY_MAP)
print("Unmapped cities:", raw["city_clean"].isna().sum())

# Parse timestamps cleanly
is_utc = raw["source_system"] == "legacy_pos"
ts_utc = pd.to_datetime(raw.loc[is_utc, "created_at"], utc=True)
ts_ist_from_utc = ts_utc.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
ts_ist_from_app = pd.to_datetime(raw.loc[~is_utc, "created_at"])

raw["created_at_ist"] = pd.NaT
raw.loc[is_utc, "created_at_ist"] = ts_ist_from_utc
raw.loc[~is_utc, "created_at_ist"] = ts_ist_from_app

# Also naive parsed timestamp (what someone gets if they forget UTC->IST!)
raw["created_at_naive"] = pd.to_datetime(raw["created_at"].str.replace("T", " ", regex=False).str.replace("Z", "", regex=False))

print("\n=== 1. DUPLICATE order_id PAIRS INSPECTION ===")
dup_mask = raw.duplicated(subset=["order_id"], keep=False)
dups = raw[dup_mask].sort_values(["order_id", "source_system"])
print(f"Total rows in duplicate order_id pairs: {len(dups)} ({dups['order_id'].nunique()} unique order_ids)")

# Check if canonical city and IST timestamp are identical within every dup pair
grp = dups.groupby("order_id")
diff_city_clean = (grp["city_clean"].nunique() > 1).sum()
diff_ts_ist = (grp["created_at_ist"].nunique() > 1).sum()
diff_gmv = (grp["gmv"].nunique() > 1).sum()
diff_discount = (grp["discount"].nunique() > 1).sum()
diff_fee = (grp["delivery_fee"].nunique() > 1).sum()
diff_cust = (grp["customer_id"].nunique() > 1).sum()
diff_store = (grp["store_id"].nunique() > 1).sum()
diff_rider = (grp["rider_id"].nunique() > 1).sum()
diff_status = (grp["status"].nunique() > 1).sum()
diff_test = (grp["is_test"].nunique() > 1).sum()
diff_promo = (grp["promo_code"].nunique() > 1).sum()
diff_pm = (grp["promised_minutes"].nunique() > 1).sum()
diff_dm = (grp["delivered_minutes"].nunique() > 1).sum()

print("Differences inside dup order_id pairs AFTER city/tz cleaning:")
for name, val in [
    ("city_clean", diff_city_clean),
    ("created_at_ist", diff_ts_ist),
    ("customer_id", diff_cust),
    ("store_id", diff_store),
    ("rider_id", diff_rider),
    ("status", diff_status),
    ("gmv", diff_gmv),
    ("discount", diff_discount),
    ("delivery_fee", diff_fee),
    ("promo_code", diff_promo),
    ("promised_minutes", diff_pm),
    ("delivered_minutes", diff_dm),
    ("is_test", diff_test),
]:
    print(f"  {name}: {val}")

print("\nDuplicate order_id pairs by is_test:")
print(dups.groupby(["is_test", "status"]).size().div(2).astype(int).to_string())

print("\nSample 3 duplicate order_id pairs where raw created_at differs:")
diff_ts_oids = dups.groupby("order_id")["created_at"].nunique()
sample_oids = diff_ts_oids[diff_ts_oids > 1].head(3).index
print(dups[dups["order_id"].isin(sample_oids)][["order_id", "city", "city_clean", "source_system", "created_at", "created_at_ist", "status", "gmv"]].to_string(index=False))

print("\n=== 2. REFUNDED ROWS INSPECTION ===")
ref = raw[raw["status"] == "REFUNDED"].copy()
print(f"Refunded raw rows: {len(ref)}, unique order_id: {ref['order_id'].nunique()}")
print("Sample 10 REFUNDED rows:")
print(ref[["order_id", "customer_id", "store_id", "city_clean", "created_at_ist", "gmv", "discount", "delivery_fee", "promo_code", "promised_minutes", "delivered_minutes"]].head(10).to_string(index=False))

print("\norder_id prefix/length patterns by status:")
for st, g in raw.groupby("status"):
    lens = g["order_id"].str.len().value_counts().to_dict()
    prefixes = g["order_id"].str[0:2].value_counts().head(5).to_dict()
    print(f"  {st}: lengths={lens}, prefixes={prefixes}")

# Check if refund order_ids match delivered order_ids when stripping a suffix/prefix or matching customer+store+gmv
deliv = raw[raw["status"] == "DELIVERED"].drop_duplicates(subset=["order_id"]).copy()
deliv["gmv_num"] = pd.to_numeric(deliv["gmv"])
ref_dedup = ref.drop_duplicates(subset=["order_id"]).copy()
ref_dedup["abs_gmv"] = pd.to_numeric(ref_dedup["gmv"]).abs()

print("\nCheck if refund order_id contains or starts with a delivered order_id:")
print("  REFUNDED order_ids ending with non-digit:", (~ref_dedup["order_id"].str[-1].str.isdigit()).sum())
print("  REFUNDED order_ids starting with 'R':", ref_dedup["order_id"].str.startswith("R").sum())
print("  Sample REFUNDED order_ids stripped -> in DELIVERED?:", ref_dedup["order_id"].head(5).tolist())

# Try matching ref_dedup to deliv on (customer_id, abs_gmv)
m_cust_gmv = ref_dedup.merge(
    deliv[["order_id", "customer_id", "store_id", "gmv_num", "created_at_ist"]],
    left_on=["customer_id", "abs_gmv"],
    right_on=["customer_id", "gmv_num"],
    suffixes=("_ref", "_deliv"),
    how="left"
)
print(f"\nRefund rows matching a DELIVERED order on (customer_id, abs(gmv)): {m_cust_gmv['order_id_deliv'].notna().sum()} / {len(ref_dedup)}")
m_matched = m_cust_gmv[m_cust_gmv["order_id_deliv"].notna()].copy()
if len(m_matched) > 0:
    m_matched["dt_min"] = (m_matched["created_at_ist_ref"] - m_matched["created_at_ist_deliv"]).dt.total_seconds() / 60
    print("  Time diff (ref - deliv) minutes summary:", m_matched["dt_min"].describe().to_dict())
    print(m_matched[["order_id_ref", "order_id_deliv", "customer_id", "abs_gmv", "created_at_ist_ref", "created_at_ist_deliv", "dt_min"]].head(8).to_string(index=False))

# Check min/max order_id numbers by status
deliv_num = deliv["order_id"].str[1:].astype(int)
ref_num = ref_dedup["order_id"].str.extract(r"(\d+)")[0].astype(int)
print(f"\nDELIVERED order_id numeric range: {deliv_num.min()} .. {deliv_num.max()}")
print(f"REFUNDED  order_id numeric range: {ref_num.min()} .. {ref_num.max()}")

# Check if exact same order_id prefix 'O' vs 'R' matches!
ref_as_o = ref_dedup["order_id"].str.replace(r"^R", "O", regex=True)
print("REFUNDED order_ids with R->O found in DELIVERED:", ref_as_o.isin(deliv["order_id"]).sum())

# Check if REFUNDED matches any order by order_id stripping suffix
ref_base = ref_dedup["order_id"].str.replace(r"[-_]?R\w*$", "", regex=True)
print("REFUNDED order_ids with suffix stripped found in DELIVERED:", ref_base.isin(deliv["order_id"]).sum())

print("\n=== 3. IS_TEST VS UNKNOWN CUSTOMER ===")
is_test_bool = raw["is_test"] == "True"
unk_cust = ~raw["customer_id"].isin(customers["customer_id"])
print(pd.crosstab(is_test_bool, unk_cust, rownames=["is_test"], colnames=["unknown_cust"], margins=True))
print("Sample test customer_ids:", raw.loc[is_test_bool, "customer_id"].value_counts().head(10).to_dict())

print("\n=== 4. CITY CONSISTENCY ACROSS TABLES ===")
m_store = raw.merge(stores, on="store_id", suffixes=("", "_store"))
m_rider = raw.merge(riders, on="rider_id", suffixes=("", "_rider"))
m_cust = raw[~unk_cust].merge(customers, on="customer_id", suffixes=("", "_cust"))
print("orders.city_clean != stores.city:", (m_store["city_clean"] != m_store["city_store"]).sum())
print("orders.city_clean != riders.city:", (m_rider["city_clean"] != m_rider["city_rider"]).sum())
print("orders.city_clean != customers.city (non-test):", (m_cust["city_clean"] != m_cust["city_cust"]).sum())

print("\n=== 5. TIMESTAMP RANGE & MIDNIGHT BOUNDARY IMPACT ===")
print("IST min:", raw["created_at_ist"].min(), "max:", raw["created_at_ist"].max())
# Week count
min_date = raw["created_at_ist"].min().normalize()
max_date = raw["created_at_ist"].max().normalize()
print(f"Date span: {min_date.date()} to {max_date.date()} ({(max_date - min_date).days + 1} calendar days)")

# Check boundary shift for delivered non-test deduped
clean_deliv = raw[(~is_test_bool) & (raw["status"] == "DELIVERED")].drop_duplicates(subset=["order_id"]).copy()
clean_deliv["hour_ist"] = clean_deliv["created_at_ist"].dt.hour
clean_deliv["hour_naive"] = clean_deliv["created_at_naive"].dt.hour
launch = pd.Timestamp("2026-09-28 00:00:00")
clean_deliv["launch_ist"] = clean_deliv["created_at_ist"] >= launch
clean_deliv["launch_naive"] = clean_deliv["created_at_naive"] >= launch

post_ist = clean_deliv[clean_deliv["launch_ist"]]
print(f"\nCleaned delivered total (16w): {len(clean_deliv)}")
print(f"Cleaned delivered since launch (IST): {len(post_ist)}")
print(f"Night orders (IST) before launch: {((~clean_deliv['launch_ist']) & (clean_deliv['hour_ist'] < 4)).sum()}")
print(f"Night orders (IST) since launch:  {((clean_deliv['launch_ist']) & (clean_deliv['hour_ist'] < 4)).sum()}")
print(f"Night orders (NAIVE, forgetting UTC!) since launch: {((clean_deliv['launch_naive']) & (clean_deliv['hour_naive'] < 4)).sum()}")

# Cross-tab of night classification: naive vs IST (since launch in either)
either_post = clean_deliv["launch_ist"] | clean_deliv["launch_naive"]
sub = clean_deliv[either_post]
print("\nMisclassified Day/Night if you forget UTC->IST (since launch):")
print(pd.crosstab(sub["hour_naive"] < 4, sub["hour_ist"] < 4, rownames=["naive_is_night"], colnames=["ist_is_night"], margins=True))

print("\nPre-launch vs Post-launch order counts by hour_ist:")
print(pd.crosstab(clean_deliv["hour_ist"], clean_deliv["launch_ist"], colnames=["since_launch"]).to_string())
print("\nExact 04:00:00 rows in clean_deliv:", ((clean_deliv["created_at_ist"].dt.hour == 4) & (clean_deliv["created_at_ist"].dt.minute == 0) & (clean_deliv["created_at_ist"].dt.second == 0)).sum())

print("\n=== 6. CHECK PROMO CODE, DISCOUNT, DELIVERY FEE ANOMALIES ===")
clean_deliv["gmv_num"] = pd.to_numeric(clean_deliv["gmv"])
clean_deliv["disc_num"] = pd.to_numeric(clean_deliv["discount"])
clean_deliv["fee_num"] = pd.to_numeric(clean_deliv["delivery_fee"])
print("discount > gmv:", (clean_deliv["disc_num"] > clean_deliv["gmv_num"]).sum())
print("promo_code vs discount > 0:")
print(pd.crosstab(clean_deliv["promo_code"].replace("", "(none)"), clean_deliv["disc_num"] > 0))
print("\ndelivery_fee values by (since_launch, is_night):")
clean_deliv["is_night"] = clean_deliv["hour_ist"] < 4
print(pd.crosstab([clean_deliv["launch_ist"], clean_deliv["is_night"]], clean_deliv["fee_num"]))
print("\nstore night_enabled vs (since_launch, is_night):")
cd_s = clean_deliv.merge(stores[["store_id", "night_enabled"]], on="store_id")
print(pd.crosstab([cd_s["launch_ist"], cd_s["is_night"]], cd_s["night_enabled"]))

print("\n=== 7. CHECK REFUND DATES & NIGHT/DAY ===")
ref_clean = ref_dedup[ref_dedup["is_test"] == "False"].copy()
ref_clean["hour_ist"] = ref_clean["created_at_ist"].dt.hour
ref_clean["launch_ist"] = ref_clean["created_at_ist"] >= launch
print("Refunded deduped non-test rows:", len(ref_clean))
print("Refunded by (launch_ist, hour_ist < 4):")
print(pd.crosstab(ref_clean["launch_ist"], ref_clean["hour_ist"] < 4, margins=True))
print("Sample refunded order_id + night check:")
print(ref_clean.groupby("city_clean").size().to_string())
print("Refunded from non-night stores at night:", ((ref_clean["hour_ist"] < 4) & (~ref_clean["store_id"].isin(stores.loc[stores["night_enabled"], "store_id"]))).sum())

"""Comprehensive profiling of all raw Zippto Night Owl CSV/JSON files."""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent

print("=" * 80)
print("ZIPPTO NIGHT OWL — RAW DATA PROFILING")
print("=" * 80)

# Load dimension & cost files
cost_sheet = json.loads((ROOT / "cost_sheet.json").read_text(encoding="utf-8"))
print("\n[cost_sheet.json]")
print(json.dumps(cost_sheet, indent=2))

cost_rider = pd.read_csv(ROOT / "cost_rider_by_hour.csv")
print(f"\n[cost_rider_by_hour.csv] shape={cost_rider.shape}, nulls={cost_rider.isna().sum().to_dict()}")
print("hours covered:", sorted(cost_rider["hour"].tolist()))
print("unique rates:", cost_rider.groupby("rider_cost_per_order")["hour"].apply(list).to_dict())

stores = pd.read_csv(ROOT / "stores.csv")
print(f"\n[stores.csv] shape={stores.shape}, nulls={stores.isna().sum().to_dict()}")
print("dup store_id:", stores["store_id"].duplicated().sum())
print(stores.groupby(["city", "night_enabled"]).size().unstack(fill_value=0))

riders = pd.read_csv(ROOT / "riders.csv")
print(f"\n[riders.csv] shape={riders.shape}, nulls={riders.isna().sum().to_dict()}")
print("dup rider_id:", riders["rider_id"].duplicated().sum())
print(riders["city"].value_counts(dropna=False).to_dict())

customers = pd.read_csv(ROOT / "customers.csv")
print(f"\n[customers.csv] shape={customers.shape}, nulls={customers.isna().sum().to_dict()}")
print("dup customer_id:", customers["customer_id"].duplicated().sum())
print("cities:", customers["city"].value_counts(dropna=False).to_dict())
print("signup_date min/max:", customers["signup_date"].min(), customers["signup_date"].max())

exp = pd.read_csv(ROOT / "experiment_assignment.csv")
print(f"\n[experiment_assignment.csv] shape={exp.shape}, nulls={exp.isna().sum().to_dict()}")
print("dup customer_id:", exp["customer_id"].duplicated().sum())
print("groups:", exp["experiment_group"].value_counts(dropna=False).to_dict())
print("assigned_at:", exp["assigned_at"].value_counts(dropna=False).to_dict())
print("customers in exp but not customers.csv:", (~exp["customer_id"].isin(customers["customer_id"])).sum())
print("customers in customers.csv but not exp:", (~customers["customer_id"].isin(exp["customer_id"])).sum())

# Load orders as strings first for exact raw inspection (no silent type coercion)
orders_raw = pd.read_csv(ROOT / "orders.csv", dtype=str, keep_default_na=False)
print(f"\n[orders.csv] raw shape={orders_raw.shape}")
print("columns:", list(orders_raw.columns))

print("\n--- Empty/blank string counts per column ---")
for col in orders_raw.columns:
    n_blank = (orders_raw[col].str.strip() == "").sum()
    n_null_lit = orders_raw[col].str.lower().isin(["null", "none", "nan", "na"]).sum()
    if n_blank > 0 or n_null_lit > 0:
        print(f"  {col}: blank={n_blank}, null_literal={n_null_lit}")

print("\n--- status value_counts ---")
print(orders_raw["status"].value_counts(dropna=False).to_string())

print("\n--- source_system value_counts ---")
print(orders_raw["source_system"].value_counts(dropna=False).to_string())

print("\n--- is_test value_counts ---")
print(orders_raw["is_test"].value_counts(dropna=False).to_string())

print("\n--- city value_counts (RAW, exact repr) ---")
for val, cnt in orders_raw["city"].value_counts(dropna=False).items():
    print(f"  {val!r}: {cnt}")

print("\n--- promo_code value_counts ---")
print(orders_raw["promo_code"].value_counts(dropna=False).to_string())

print("\n--- created_at timestamp pattern check ---")
has_z = orders_raw["created_at"].str.endswith("Z")
has_t = orders_raw["created_at"].str.contains("T", regex=False)
has_plus = orders_raw["created_at"].str.contains("+", regex=False)
print(f"  ends with 'Z': {has_z.sum()}")
print(f"  contains 'T':  {has_t.sum()}")
print(f"  contains '+':  {has_plus.sum()}")
print("\nCross-tab: source_system vs ends_with_Z:")
print(pd.crosstab(orders_raw["source_system"], has_z, margins=True))
print("\nCross-tab: source_system vs contains_T:")
print(pd.crosstab(orders_raw["source_system"], has_t, margins=True))
print("\nSample created_at by source_system & ends_with_Z:")
for (ss, z), grp in orders_raw.groupby(["source_system", has_z]):
    print(f"  ({ss!r}, Z={z}): n={len(grp)}, samples={grp['created_at'].head(3).tolist()}")

print("\n--- Regex check on created_at formats ---")
fmt_iso_z = orders_raw["created_at"].str.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
fmt_space = orders_raw["created_at"].str.match(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
print(f"  ISO Z format:   {fmt_iso_z.sum()}")
print(f"  Space format:   {fmt_space.sum()}")
other = orders_raw[~(fmt_iso_z | fmt_space)]
print(f"  Other formats:  {len(other)}")
if len(other) > 0:
    print("  Sample other formats:", other["created_at"].head(10).tolist())

print("\n--- Exact row duplicates ---")
print("Exact full-row duplicates (keep='first'):", orders_raw.duplicated(keep="first").sum())
print("Exact full-row duplicates ignoring nothing, count of rows involved:", orders_raw.duplicated(keep=False).sum())

print("\n--- order_id duplicates breakdown ---")
print("Total rows:", len(orders_raw))
print("Unique order_id:", orders_raw["order_id"].nunique())
print("Duplicate order_id rows (keep='first'):", orders_raw["order_id"].duplicated(keep="first").sum())

oid_counts = orders_raw.groupby("order_id").size()
print("\nDistribution of row count per order_id:")
print(oid_counts.value_counts().sort_index().to_string())

dup_oids = oid_counts[oid_counts > 1].index
dup_df = orders_raw[orders_raw["order_id"].isin(dup_oids)]
status_combo = dup_df.groupby("order_id")["status"].apply(lambda s: tuple(sorted(s)))
print("\nStatus combinations among order_ids with >1 row:")
print(status_combo.value_counts().to_string())

print("\nExact duplicates by (order_id, status) (keep='first'):", orders_raw.duplicated(subset=["order_id", "status"], keep="first").sum())
print("Exact duplicates by all cols except nothing, grouped by status:")
print(orders_raw[orders_raw.duplicated(keep="first")]["status"].value_counts().to_string())

# Check if any (order_id, status) duplicate has differing field values
dup_os = orders_raw[orders_raw.duplicated(subset=["order_id", "status"], keep=False)]
if len(dup_os) > 0:
    nunique_per_os = dup_os.groupby(["order_id", "status"]).nunique()
    diff_cols = (nunique_per_os > 1).sum()
    print("\nAmong duplicate (order_id, status) groups, how many groups differ in each column:")
    print(diff_cols[diff_cols > 0].to_string())

print("\n--- Numeric checks ---")
for col in ["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]:
    s = pd.to_numeric(orders_raw[col], errors="coerce")
    bad = s.isna() & (orders_raw[col].str.strip() != "")
    print(f"  {col}: non_numeric={bad.sum()}, blank={(orders_raw[col].str.strip()=='').sum()}, "
          f"min={s.min()}, p50={s.median()}, max={s.max()}, neg={(s<0).sum()}, zero={(s==0).sum()}")

print("\n--- Negative GMV vs status ---")
gmv_num = pd.to_numeric(orders_raw["gmv"], errors="coerce")
print(pd.crosstab(orders_raw["status"], gmv_num < 0, margins=True))

print("\n--- is_test vs status ---")
print(pd.crosstab(orders_raw["is_test"], orders_raw["status"], margins=True))

print("\n--- Foreign key integrity ---")
print("unknown customer_id rows:", (~orders_raw["customer_id"].isin(customers["customer_id"])).sum())
print("unknown store_id rows:   ", (~orders_raw["store_id"].isin(stores["store_id"])).sum())
print("unknown rider_id rows:   ", (~orders_raw["rider_id"].isin(riders["rider_id"])).sum())
print("unassigned exp customer rows:", (~orders_raw["customer_id"].isin(exp["customer_id"])).sum())

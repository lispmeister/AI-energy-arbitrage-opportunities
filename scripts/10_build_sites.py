"""Build the v0 candidate-site dataset from bulk sources.

Outputs (data/processed/):
  sites.csv / sites.geojson   one row per candidate site (wide)
  provenance.csv              per-field provenance: site_id, field, value, source, source_id, retrieved, confidence
Rules follow docs/METHODOLOGY.md (v1). No value is invented: unknown fields stay blank.
"""
import json, math, csv, datetime, pathlib, re
import numpy as np, pandas as pd
from scipy.spatial import cKDTree
from grid import add_grid_context, add_nearby_eia_matches, add_ba_proxies
from record_helpers import exact_capacity_sum
from revisions import write_stage10_snapshot

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data/raw", ROOT / "data/processed"
OUT.mkdir(parents=True, exist_ok=True)
man = pd.read_csv(RAW / "MANIFEST.csv").set_index("path")
def retrieved(rel):
    paths = str(rel).split(";")
    manifest_paths = []
    for p in paths:
        if p in man.index:
            manifest_paths.append(p)
        elif p.startswith("data/raw/eia860/extracted/"):
            manifest_paths.append("data/raw/eia860/eia8602025.zip")
        elif p.startswith("data/raw/eia923/extracted/"):
            manifest_paths.append("data/raw/eia923/f923_2025.zip")
        elif p.startswith("data/raw/ghgrp/extracted/"):
            manifest_paths.append("data/raw/ghgrp/2023_data_summary_spreadsheets.zip")
    values = [man.loc[p, "retrieved_utc"][:10] for p in manifest_paths if p in man.index]
    return max(values) if values else ""

SRC = {
    "860M": ("EIA-860M Oct 2026", "data/raw/eia860m/october_generator2026.xlsx"),
    "860": ("EIA-860 2025 plant file", "data/raw/eia860/eia8602025.zip"),
    "923": ("EIA-923 2025", "data/raw/eia923/f923_2025.zip"),
    "GHGRP": ("EPA GHGRP 2010-2023 summary", "data/raw/ghgrp/2023_data_summary_spreadsheets.zip"),
    "HSUB": ("HIFLD substations (2018 copy)", "data/raw/hifld/hifld_substations_2018.json"),
    "HTX": ("HIFLD transmission lines", "data/raw/hifld/hifld_transmission_lines.json"),
    "KYPSC": ("Kentucky PSC case 2026-00115 / ENR 2026-08-25", ""),
}

BA_TO_ISO = {"ERCO": "ERCOT", "PJM": "PJM", "MISO": "MISO", "SWPP": "SPP", "CISO": "CAISO",
             "NYIS": "NYISO", "ISNE": "ISO-NE"}
def iso_of(ba):
    if not isinstance(ba, str) or not ba.strip():
        return ""
    return BA_TO_ISO.get(ba.strip(), "Non-RTO")

FUEL = {**{k: "coal" for k in ["BIT", "SUB", "LIG", "RC", "WC", "ANT", "SGC", "SC"]},
        **{k: "gas" for k in ["NG", "OG", "BFG", "SGP"]},
        **{k: "oil" for k in ["DFO", "RFO", "JF", "KER", "PC", "WO"]},
        "NUC": "nuclear"}
TYPE_OF_FUEL = {"coal": "1_coal_plant", "gas": "4_gas_oil_plant", "oil": "4_gas_oil_plant", "nuclear": "5_nuclear_plant"}

# ---------------- EIA-860M ----------------
x = pd.ExcelFile(RAW / "eia860m/october_generator2026.xlsx")
op = pd.read_excel(x, "Operating", header=2)
ret = pd.read_excel(x, "Retired", header=2)
pl = pd.read_excel(x, "Planned", header=2)
for d in (op, ret, pl):
    d.drop(d.index[d["Plant ID"].isna()], inplace=True)
    d["Plant ID"] = d["Plant ID"].astype(int)
    d["fuel"] = d["Energy Source Code"].map(FUEL).fillna("other")
    # Unknown capacity must remain unknown. Presence in the status sheet is
    # independent of whether the unit's reported nameplate parses.
    d["mw"] = pd.to_numeric(d["Nameplate Capacity (MW)"], errors="coerce")

op["plan_ret_year"] = pd.to_numeric(op["Planned Retirement Year"], errors="coerce")
op_thermal = op[op.fuel != "other"]
op_mw = exact_capacity_sum(op, "Plant ID")
op_unit_count = op.groupby("Plant ID").size()
retiring = op_thermal[(op_thermal.plan_ret_year >= 2026) & (op_thermal.plan_ret_year <= 2030)]
retiring_mw = exact_capacity_sum(retiring, "Plant ID")
retiring_yr = retiring.groupby("Plant ID").plan_ret_year.min()
retiring_last_yr = retiring.groupby("Plant ID").plan_ret_year.max()
planned_mw = exact_capacity_sum(pl, "Plant ID")  # capacity only; unit presence is separate
planned_unit_count = pl.groupby("Plant ID").size()

ret_th = ret[ret.fuel != "other"].copy()
ret_th["Retirement Year"] = pd.to_numeric(ret_th["Retirement Year"], errors="coerce")
ret_th["Operating Year"] = pd.to_numeric(ret_th["Operating Year"], errors="coerce")
ret_mw = exact_capacity_sum(ret_th, "Plant ID")
ret_unit_count = ret_th.groupby("Plant ID").size()
ret_last_year = ret_th.groupby("Plant ID")["Retirement Year"].max()
ret_fuel = ret_th.groupby(["Plant ID", "fuel"], sort=True).size().unstack(fill_value=0).idxmax(axis=1)

plant_meta = pd.concat([
    ret[["Plant ID", "Plant Name", "Entity Name", "Entity ID", "Plant State", "County", "Balancing Authority Code", "Latitude", "Longitude"]],
    op[["Plant ID", "Plant Name", "Entity Name", "Entity ID", "Plant State", "County", "Balancing Authority Code", "Latitude", "Longitude"]],
]).drop_duplicates("Plant ID").set_index("Plant ID")

# EIA-860 2025 plant file: grid voltage, transmission owner
p860 = pd.read_excel(RAW / "eia860/extracted/2___Plant_Y2025.xlsx", header=1)
p860 = p860.dropna(subset=["Plant Code"]).assign(**{"Plant Code": lambda d: d["Plant Code"].astype(int)}).set_index("Plant Code")

rows = []
def add(rec, prov):
    rows.append((rec, prov))

ids = set(ret_mw[ret_mw >= 50].index) | set(retiring_mw[retiring_mw >= 50].index)
for pid in sorted(ids):
    m = plant_meta.loc[pid]
    rmw = ret_mw.get(pid, 0.0); omw = op_mw.get(pid, 0.0); rtmw = retiring_mw.get(pid, 0.0)
    rmw = float(rmw) if pd.notna(rmw) else np.nan
    omw = float(omw) if pd.notna(omw) else np.nan
    rtmw = float(rtmw) if pd.notna(rtmw) else np.nan
    has_operating_units = op_unit_count.get(pid, 0) > 0
    has_retired_units = ret_unit_count.get(pid, 0) > 0
    if has_retired_units and not has_operating_units:
        status = "retired_full"
    elif has_retired_units and has_operating_units:
        status = "retired_partial"
    else:
        status = "retiring_planned"
    if status == "retiring_planned":
        fuel = retiring[retiring["Plant ID"] == pid].groupby("fuel", sort=True).size().idxmax()
        cap = rtmw
        yrs = retiring[retiring["Plant ID"] == pid]
        built = yrs["Operating Year"].min() if "Operating Year" in yrs else np.nan
        closure = np.nan; plan_close = retiring_yr.get(pid)
    else:
        fuel = ret_fuel.get(pid); cap = rmw
        rr = ret_th[ret_th["Plant ID"] == pid]
        built = rr["Operating Year"].min(); closure = np.nan; plan_close = retiring_yr.get(pid, np.nan)
    kv = p860["Grid Voltage (kV)"].get(pid, np.nan) if pid in p860.index else np.nan
    tx_owner = p860["Transmission or Distribution System Owner"].get(pid, "") if pid in p860.index else ""
    rec = dict(site_id=f"EIA-{pid}", name=m["Plant Name"], asset_type=TYPE_OF_FUEL.get(fuel, "4_gas_oil_plant"),
               status=status, lat=m["Latitude"], lon=m["Longitude"], state=m["Plant State"], county=m["County"],
               ba_code=m["Balancing Authority Code"], iso_rto=iso_of(m["Balancing Authority Code"]),
               capacity_mw_best=round(cap, 1) if pd.notna(cap) else np.nan, capacity_basis="retired_plant_nameplate" if status != "retiring_planned" else "planned_retirement_nameplate",
               retired_mw=round(rmw, 1) if pd.notna(rmw) else np.nan, operating_mw_remaining=round(omw, 1) if pd.notna(omw) else np.nan, retiring_mw_2026_2030=round(rtmw, 1) if pd.notna(rtmw) else np.nan,
               planned_new_mw_same_plant=round(float(planned_mw.get(pid)), 1) if pd.notna(planned_mw.get(pid, np.nan)) else np.nan,
               built_year=built, closure_year=closure, last_unit_retirement_year=ret_last_year.get(pid, np.nan), planned_retirement_year=plan_close, planned_retirement_last_year=retiring_last_yr.get(pid, np.nan),
               verified_load_mw=np.nan, physical_site_id="",
               operator=m["Entity Name"], owner_current="", grid_voltage_kv_eia=kv, tx_owner_eia=tx_owner,
               eia_plant_id=pid, ghgrp_id="", frs_id="", peak_ghg_tco2e="", ghgrp_last_year="")
    s860m = SRC["860M"]
    prov = {f: s860m for f in ["name", "lat", "lon", "state", "county", "ba_code", "capacity_mw_best", "retired_mw",
                               "operating_mw_remaining", "retiring_mw_2026_2030", "planned_new_mw_same_plant", "built_year",
                               "closure_year", "planned_retirement_year", "operator", "status", "asset_type"]}
    prov.update({"grid_voltage_kv_eia": SRC["860"], "tx_owner_eia": SRC["860"]})
    add(rec, prov)

# ---------------- EPA GHGRP heavy industry closure signal ----------------
g = pd.read_excel(RAW / "ghgrp/extracted/ghgp_data_by_year_2023.xlsx", "Direct Point Emitters", header=3)
yrcols = {int(c[:4]): c for c in g.columns if c[:4].isdigit() and "Total reported" in c}
em = g[list(yrcols.values())].apply(pd.to_numeric, errors="coerce")
g["last_year"] = em.notna().apply(lambda r: max([y for y, c in yrcols.items() if r[c]] or [0]), axis=1)
g["peak"] = em.max(axis=1)
NAICS = [("331313", "2_aluminum_smelter"), ("3311", "3_steel_mill"), ("3221", "6_pulp_paper_mill"),
         ("32518", "7_chemical_chlor_alkali"), ("324110", "8_refinery"), ("327310", "9_cement_plant"),
         ("3361", "10_auto_heavy_mfg"), ("3362", "10_auto_heavy_mfg"), ("3363", "10_auto_heavy_mfg"),
         ("3315", "10_auto_heavy_mfg"), ("3314", "10_auto_heavy_mfg"), ("331", "10_auto_heavy_mfg")]
def ind_type(n):
    n = str(n).split(".")[0]
    for pre, t in NAICS:
        if n.startswith(pre):
            return t
    return None
g["itype"] = g["Primary NAICS Code"].map(ind_type)
gi = g[g.itype.notna()].copy()
# closure signal: stopped reporting before 2023 (could also be an off-ramp below threshold -> grade D)
# operating aluminum facilities are dropped, except the two smelters USGS MCS 2026 lists as temporarily shut
USGS_IDLED = {"CENTURY ALUMINUM OF KENTUCKY": "Hawesville, KY: shut since 2022 (USGS MCS 2026)",
              "MAGNITUDE 7 METALS LLC": "New Madrid, MO: shut since 2024 (USGS MCS 2026)"}
gi = gi[(gi.last_year < 2023) | gi["Facility Name"].str.upper().isin(USGS_IDLED.keys())]
for _, r in gi.iterrows():
    stopped = int(r.last_year) < 2023
    rec = dict(site_id=f"GHGRP-{int(r['Facility Id'])}", name=r["Facility Name"], asset_type=r.itype,
               status="closure_signal_stopped_reporting" if stopped else "idled_per_usgs",
               lat=r["Latitude"], lon=r["Longitude"], state=r["State"], county=str(r["County"]).replace(" COUNTY", "").title(),
               ba_code="", iso_rto="", capacity_mw_best=np.nan, capacity_basis="", retired_mw=np.nan, operating_mw_remaining=np.nan,
               retiring_mw_2026_2030=np.nan, planned_new_mw_same_plant=np.nan, built_year=np.nan,
               closure_year=np.nan, last_unit_retirement_year=np.nan, planned_retirement_year=np.nan, planned_retirement_last_year=np.nan,
               verified_load_mw=np.nan, physical_site_id="",
               operator="", owner_current="", grid_voltage_kv_eia=np.nan, tx_owner_eia="", eia_plant_id="",
               ghgrp_id=int(r["Facility Id"]), frs_id=r["FRS Id"], peak_ghg_tco2e=round(r.peak) if pd.notna(r.peak) else "",
               ghgrp_last_year=int(r.last_year))
    prov = {f: SRC["GHGRP"] for f in ["name", "lat", "lon", "state", "county", "closure_year", "status", "asset_type", "peak_ghg_tco2e", "ghgrp_last_year"]}
    add(rec, prov)

# Hawesville: published deliverable transmission capability (Kentucky PSC, via ENR / Big Rivers filing)
for rec, prov in rows:
    if rec["status"] == "idled_per_usgs":
        prov["status"] = ("USGS Mineral Commodity Summaries 2026, aluminum", "data/raw/usgs_mcs2026_aluminum.pdf")
haw = [i for i, (rec, _) in enumerate(rows) if str(rec["name"]).upper() == "CENTURY ALUMINUM OF KENTUCKY"]
for i in haw:
    rec, prov = rows[i]
    rec.update(capacity_mw_best=482.0, capacity_basis="psc_filing", status="acquired_in_redevelopment",
               owner_current="")
    prov.update({k: SRC["KYPSC"] for k in ["capacity_mw_best"]})

# ---------------- Intermittent: low capacity factor proxy for curtailment ----------------
g923 = pd.read_excel(RAW / "eia923/extracted/EIA923_Schedules_2_3_4_5_M_12_2025_Final.xlsx", "Page 1 Generation and Fuel Data", header=5)
g923 = g923.rename(columns=lambda c: c.replace("\n", " "))
g923["Net Generation (Megawatthours)"] = pd.to_numeric(g923["Net Generation (Megawatthours)"], errors="coerce")
gen = g923[g923["Reported Fuel Type Code"].isin(["WND", "SUN"])].groupby(["Plant Id", "Reported Fuel Type Code"])["Net Generation (Megawatthours)"].sum()
# Align renewable capacity and generation to the same calendar year: EIA-860
# annual 2025 operable generators + EIA-923 annual 2025 plant/fuel generation.
g860 = pd.read_excel(RAW / "eia860/extracted/3_1_Generator_Y2025.xlsx", "Operable", header=1)
g860["Plant Code"] = pd.to_numeric(g860["Plant Code"], errors="coerce")
g860["Nameplate Capacity (MW)"] = pd.to_numeric(g860["Nameplate Capacity (MW)"], errors="coerce")
g860["Operating Year"] = pd.to_numeric(g860["Operating Year"], errors="coerce")
# Only include plants whose generating cohort existed for the full measurement
# year and had no declared in-year capacity change. This avoids comparing a
# full-year energy numerator to a year-end nameplate snapshot after expansion.
change_col = "Uprate or Derate Completed During Year"
no_change = ~g860[change_col].astype(str).str.strip().str.lower().isin(["y", "yes", "true", "1"])
g860 = g860[g860["Energy Source 1"].isin(["WND", "SUN"]) & (g860["Operating Year"] <= 2024) & no_change]
retired_2025 = pd.read_excel(RAW / "eia860/extracted/3_1_Generator_Y2025.xlsx", "Retired and Canceled", header=1)
retired_2025["Plant Code"] = pd.to_numeric(retired_2025["Plant Code"], errors="coerce")
retired_2025["Retirement Year"] = pd.to_numeric(retired_2025["Retirement Year"], errors="coerce")
retired_pids_2025 = set(retired_2025.loc[retired_2025["Retirement Year"].eq(2025), "Plant Code"].dropna().astype(int))
g860 = g860[~g860["Plant Code"].isin(retired_pids_2025)]
cap = g860.groupby(["Plant Code", "Energy Source 1"])["Nameplate Capacity (MW)"].sum(min_count=1)
cap.index = cap.index.set_names(["Plant ID", "Energy Source Code"])
ren = pd.DataFrame({"mw": cap}).join(pd.DataFrame({"gen": gen}).rename_axis(["Plant ID", "Energy Source Code"]), how="inner")
ren["cf"] = ren.gen / (ren.mw * 8760)
ren = ren.reset_index()
ren["ba"] = ren["Plant ID"].map(plant_meta["Balancing Authority Code"])
ren["iso"] = ren.ba.map(iso_of)
ren = ren[(ren.mw >= 100) & (ren.cf > 0.02)]
ren["cf_rank_pct"] = ren.groupby(["iso", "Energy Source Code"]).cf.rank(pct=True)
focus = ren[((ren["Energy Source Code"] == "WND") & ren.iso.isin(["ERCOT", "SPP"])) |
            ((ren["Energy Source Code"] == "SUN") & ren.iso.isin(["CAISO", "ERCOT"]))]
focus = focus[focus.cf_rank_pct <= 0.25]
for _, r in focus.iterrows():
    pid = int(r["Plant ID"]); m = plant_meta.loc[pid]
    t = "18_wind_congested" if r["Energy Source Code"] == "WND" else "19_solar_curtailed"
    rec = dict(site_id=f"EIA-{pid}-{r['Energy Source Code']}", name=m["Plant Name"], asset_type=t,
               status="operating_low_cf_proxy", lat=m["Latitude"], lon=m["Longitude"], state=m["Plant State"], county=m["County"],
               ba_code=r.ba, iso_rto=r.iso, capacity_mw_best=round(r.mw, 1), capacity_basis="operating_nameplate",
               retired_mw=np.nan, operating_mw_remaining=round(r.mw, 1), retiring_mw_2026_2030=np.nan,
               planned_new_mw_same_plant=round(float(planned_mw.get(pid, 0)), 1), built_year=np.nan, closure_year=np.nan,
               planned_retirement_year=np.nan, operator=m["Entity Name"], owner_current="",
               grid_voltage_kv_eia=p860["Grid Voltage (kV)"].get(pid, np.nan) if pid in p860.index else np.nan,
               tx_owner_eia="", eia_plant_id=pid, ghgrp_id="", frs_id="", peak_ghg_tco2e="", ghgrp_last_year="",
               capacity_factor_2025=round(r.cf, 3), cf_percentile_in_iso=round(r.cf_rank_pct, 2))
    prov = {f: SRC["860M"] for f in ["name", "lat", "lon", "state", "county", "ba_code", "capacity_mw_best", "operator"]}
    prov.update({"capacity_factor_2025": SRC["923"], "cf_percentile_in_iso": SRC["923"]})
    # 2025 capacity-factor numerator and denominator use aligned annual cohorts.
    prov["capacity_factor_2025"] = ("EIA-923 2025 generation / EIA-860 2025 operable generator nameplate", SRC["923"][1] + ";data/raw/eia860/extracted/3_1_Generator_Y2025.xlsx")
    prov["capacity_mw_best"] = ("EIA-860 2025 operable generator nameplate", "data/raw/eia860/extracted/3_1_Generator_Y2025.xlsx")
    prov["operating_mw_remaining"] = prov["capacity_mw_best"]
    prov["status"] = ("EIA-860M operating source record; low capacity-factor screen is derived", SRC["860M"][1])
    prov["asset_type"] = ("EIA-860 2025 Energy Source 1", "data/raw/eia860/extracted/3_1_Generator_Y2025.xlsx")
    prov["grid_voltage_kv_eia"] = SRC["860"]
    prov["planned_new_mw_same_plant"] = SRC["860M"]
    prov["cf_percentile_in_iso"] = ("EIA-923 2025 generation / EIA-860 2025 operable generator nameplate; percentile by ISO and fuel", SRC["923"][1] + ";data/raw/eia860/extracted/3_1_Generator_Y2025.xlsx")
    add(rec, prov)

df = pd.DataFrame([r for r, _ in rows])
provs = [p for _, p in rows]
df["lat"] = pd.to_numeric(df.lat, errors="coerce"); df["lon"] = pd.to_numeric(df.lon, errors="coerce")

# Reviewed manual facts are joined by stable source ID and retain source-level
# evidence. Empty deal-check files never override a known/manual result.
MANUAL = ROOT / "data/curated"
curation_register = pd.read_csv(MANUAL / "curation_register.csv", dtype=str).fillna("")
deal_snapshot_date = curation_register.loc[curation_register.source_file.eq("deal_checks.csv"), "reviewed_utc"].iloc[0]
manual_facts = pd.read_csv(MANUAL / "site_facts.csv", dtype=str).fillna("")
fact_missing_columns = {"site_id", "field", "value", "source_url", "source_title", "reviewed_utc", "confidence", "notes"} - set(manual_facts.columns)
if fact_missing_columns:
    raise ValueError(f"Curated site facts missing columns: {sorted(fact_missing_columns)}")
if manual_facts.site_id.str.strip().eq("").any() or manual_facts.duplicated(["site_id", "field"]).any():
    raise ValueError("Curated site facts require unique, nonblank (site_id, field) keys")
if manual_facts.reviewed_utc.str.strip().eq("").any() or manual_facts.source_url.str.strip().eq("").any():
    raise ValueError("Curated site facts require source URLs and reviewed_utc dates")
unknown_fact_ids = sorted(set(manual_facts.site_id) - set(df.site_id))
if unknown_fact_ids:
    raise ValueError(f"Curated site facts refer to unknown site IDs: {unknown_fact_ids}")
manual_source_by_site_field = {}
for _, fact in manual_facts.iterrows():
    match = df.site_id == fact.site_id
    field = fact.field
    val = fact.value
    if field in df.columns:
        if field in ("capacity_mw_best", "verified_load_mw", "closure_year", "built_year"):
            val = pd.to_numeric(val, errors="coerce")
        df.loc[match, field] = val
        manual_source_by_site_field[(fact.site_id, field)] = fact
crosswalk = pd.read_csv(MANUAL / "physical_site_crosswalk.csv", dtype=str).fillna("")
cross_cols = {"site_id", "physical_site_id", "review_status", "source_url", "source_title", "reviewed_utc", "notes"}
if cross_cols - set(crosswalk.columns):
    raise ValueError(f"Curated crosswalk missing columns: {sorted(cross_cols - set(crosswalk.columns))}")
if crosswalk.site_id.str.strip().eq("").any() or crosswalk.site_id.duplicated().any():
    raise ValueError("Curated crosswalk requires unique, nonblank site IDs")
if crosswalk.reviewed_utc.str.strip().eq("").any() or crosswalk.source_url.str.strip().eq("").any():
    raise ValueError("Curated crosswalk requires source URLs and reviewed_utc dates")
if crosswalk.physical_site_id.str.strip().eq("").any():
    raise ValueError("Curated crosswalk rows require a reviewed physical_site_id")
unknown_crosswalk_ids = sorted(set(crosswalk.site_id) - set(df.site_id))
if unknown_crosswalk_ids:
    raise ValueError(f"Curated crosswalk refers to unknown site IDs: {unknown_crosswalk_ids}")
crosswalk = crosswalk[crosswalk.review_status.eq("reviewed")]
df["physical_site_id"] = df.site_id.map(crosswalk.set_index("site_id").physical_site_id).fillna("")

# Merge the base deal-check file with any reviewed evidence rows. Multiple
# sources for one site are retained; conflicting status conclusions resolve
# conservatively to "unresolved" rather than silently selecting one.
deal_files = [MANUAL / "deal_checks.csv", *sorted((MANUAL / "reviews").glob("*.csv"))]
deal_parts = []
deal_columns = ["site_id", "deal_status", "reviewed_utc", "source_url", "source_title", "notes"]
for path in deal_files:
    part = pd.read_csv(path, dtype=str).fillna("")
    missing_columns = set(deal_columns) - set(part.columns)
    if missing_columns:
        raise ValueError(f"{path.relative_to(ROOT)} missing deal-check columns: {sorted(missing_columns)}")
    part = part[deal_columns].copy()
    part["source_file"] = str(path.relative_to(ROOT))
    deal_parts.append(part)
deal_raw = pd.concat(deal_parts, ignore_index=True).sort_values(["site_id", "reviewed_utc", "source_file", "source_url"], kind="stable")
if deal_raw.site_id.str.strip().eq("").any():
    raise ValueError("Deal-check evidence contains a blank site_id")
if deal_raw.reviewed_utc.str.strip().eq("").any() or deal_raw.source_url.str.strip().eq("").any() or deal_raw.source_title.str.strip().eq("").any():
    raise ValueError("Deal-check evidence requires source URL, title and reviewed_utc")
allowed_deal_statuses = {"acquired", "redevelopment", "operating", "retired_confirmed", "unresolved", "not_checked"}
bad_status = set(deal_raw.deal_status) - allowed_deal_statuses
if bad_status:
    raise ValueError(f"Unsupported deal-check statuses: {sorted(bad_status)}")
unknown_deal_ids = sorted(set(deal_raw.site_id) - set(df.site_id))
if unknown_deal_ids:
    raise ValueError(f"Deal-check IDs missing from current site records: {unknown_deal_ids}")

def join_unique(values):
    return "; ".join(sorted({str(v).strip() for v in values if str(v).strip()}))

deal_checks = deal_raw.groupby("site_id", as_index=False, sort=True).agg(
    deal_status=("deal_status", lambda values: next(iter(set(values))) if len(set(values)) == 1 else "unresolved"),
    reviewed_utc=("reviewed_utc", "max"), source_url=("source_url", join_unique),
    source_title=("source_title", join_unique), notes=("notes", join_unique), source_file=("source_file", join_unique),
    source_date=("source_date", join_unique) if "source_date" in deal_raw.columns else ("reviewed_utc", lambda _: ""),
)

# The full EIA-860M population drives proximity checks; it is deliberately not
# reduced to shortlist candidate plants. Each source row remains a source ID.
eia_source_rows = pd.concat([
    ret.assign(source_status="Retired"), op.assign(source_status="Operating"), pl.assign(source_status="Planned")
], ignore_index=True)
eia_source_rows = eia_source_rows.rename(columns={"Plant ID": "plant_id", "Plant Name": "name", "Latitude": "lat", "Longitude": "lon", "Balancing Authority Code": "ba_code"})
eia_source_rows = eia_source_rows[["plant_id", "name", "lat", "lon", "ba_code", "source_status"]].drop_duplicates(["plant_id", "source_status"])
eia_source_rows = eia_source_rows.rename(columns={"source_status": "status"})
eia_source_rows["site_id"] = "EIA-" + eia_source_rows.plant_id.astype(int).astype(str)

# ---------------- Grid context joins ----------------
def xyz(lat, lon):
    la, lo = np.radians(lat), np.radians(lon)
    return np.c_[np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)] * 6371.0
sub = json.load(open(RAW / "hifld/hifld_substations_2018.json"))["features"]
S = pd.DataFrame([f["properties"] for f in sub])
S["lat"] = pd.to_numeric(S.LATITUDE, errors="coerce"); S["lon"] = pd.to_numeric(S.LONGITUDE, errors="coerce")
S["kv"] = pd.to_numeric(S.MAX_VOLTAG, errors="coerce"); S.loc[S.kv <= 0, "kv"] = np.nan
S = S.dropna(subset=["lat", "lon"])
stree = cKDTree(xyz(S.lat.values, S.lon.values))
txf = json.load(open(RAW / "hifld/hifld_transmission_lines.json"))["features"]
pts, kvs = [], []
for f in txf:
    kv = f["properties"].get("VOLTAGE"); kv = kv if (kv is not None and kv > 0) else np.nan
    geom = f.get("geometry") or {}
    lines = geom.get("coordinates", []) if geom.get("type") == "MultiLineString" else [geom.get("coordinates", [])]
    for ln in lines:
        for lon, lat in ln:
            pts.append((lat, lon)); kvs.append(kv)
P = np.array(pts); KV = np.array(kvs, dtype=float)
ttree = cKDTree(xyz(P[:, 0], P[:, 1]))
ok = df.lat.notna() & df.lon.notna()
X = xyz(df.loc[ok, "lat"].values, df.loc[ok, "lon"].values)
d, i = stree.query(X)
df.loc[ok, "nearest_sub_km"] = np.round(d, 2)
df.loc[ok, "nearest_sub_name"] = S.NAME.values[i]
df.loc[ok, "nearest_sub_max_kv"] = S.kv.values[i]
# highest-voltage substation within 5 km
near = stree.query_ball_point(X, r=5.0)
df.loc[ok, "max_sub_kv_5km"] = [np.nanmax(S.kv.values[n]) if len(n) and np.isfinite(S.kv.values[n]).any() else np.nan for n in near]
d2, i2 = ttree.query(X)
df.loc[ok, "nearest_line_km"] = np.round(d2, 2)
df.loc[ok, "nearest_line_kv"] = KV[i2]
nearl = ttree.query_ball_point(X, r=2.0)
df.loc[ok, "max_line_kv_2km"] = [np.nanmax(KV[n]) if len(n) and np.isfinite(KV[n]).any() else np.nan for n in nearl]

# ISO/RTO for industrial sites: nearest EIA plant's BA within 40 km (proxy, flagged)
pm = plant_meta.dropna(subset=["Latitude", "Longitude"])
pm = pm.assign(Latitude=pd.to_numeric(pm.Latitude, errors="coerce"), Longitude=pd.to_numeric(pm.Longitude, errors="coerce")).dropna(subset=["Latitude", "Longitude"])
ptree = cKDTree(xyz(pm.Latitude.astype(float).values, pm.Longitude.astype(float).values))
need = ok & (df.ba_code.fillna("") == "")
dd, ii = ptree.query(xyz(df.loc[need, "lat"].values, df.loc[need, "lon"].values))
bas = pm["Balancing Authority Code"].values[ii]
df.loc[need, "ba_code"] = np.where(dd <= 40, bas, "")
df.loc[need, "iso_rto"] = [iso_of(b) if di <= 40 else "" for b, di in zip(bas, dd)]
df["ba_is_proxy"] = need

# Replace the coarse vertex-only joins with deterministic point-to-line and
# reviewed-context helpers. Retain legacy output column names alongside IDs.
df = add_grid_context(df, sub, txf)
df["nearest_line_kv"] = df["nearest_line_voltage_kv"]
df["max_line_kv_2km"] = df["max_line_kv_2km"]
# Clear legacy unqualified BA matches and recompute only eligible industrial
# proxies from source EIA rows with nonblank codes and valid coordinates.
legacy_proxy = df.ba_is_proxy.fillna(False).astype(bool)
df.loc[legacy_proxy, "ba_code"] = ""
df.loc[legacy_proxy, "iso_rto"] = ""
df.loc[legacy_proxy, "ba_is_proxy"] = False
df = add_ba_proxies(df, eia_source_rows)
matched_proxy = df.ba_proxy_outcome.eq("matched")
df.loc[matched_proxy, "ba_code"] = df.loc[matched_proxy, "ba_proxy_code"]
df.loc[matched_proxy, "iso_rto"] = df.loc[matched_proxy, "ba_proxy_code"].map(iso_of)
df["ba_is_proxy"] = matched_proxy
df = add_nearby_eia_matches(df, eia_source_rows)
df["nearest_other_eia_id"] = df.get("nearby_other_eia_nearest_eia_id", "")
df["nearest_other_eia_distance_m"] = df.get("nearby_other_eia_distance_m", np.nan)

# ---------------- Confidence grades (methodology v1, adapted for v0) ----------------
df["grid_corroborated"] = (df.nearest_sub_km <= 2.0) | (df.nearest_line_km <= 1.0)
def grade(r):
    if r.capacity_basis == "psc_filing":
        return "A"
    if r.asset_type.startswith(("18_", "19_")):
        return "D"  # curtailment inferred from low capacity factor only
    if r.status == "retired_full":
        return "B" if r.grid_corroborated else "C"
    if r.status in ("retired_partial", "retiring_planned"):
        return "C"
    return "D"   # industrial closure inferred from GHGRP reporting stop; MW unknown
df["confidence"] = df.apply(grade, axis=1)
REASON = {"A": "MW from regulator filing; location and status from primary sources",
          "B": "EIA location + independent HIFLD grid evidence within 2 km; MW = retired nameplate (proxy for transmission capability)",
          "C": "Single primary source or site still partly operating / retirement only planned; MW = nameplate proxy",
          "D": "Closure or curtailment inferred indirectly; MW unknown or not a load measure"}
df["confidence_reason"] = df.confidence.map(REASON)
df["mw_confidence"] = np.where(df.capacity_basis == "psc_filing", "A",
                        np.where(df.capacity_mw_best.notna() & df.asset_type.str.match(r"^(1|4|5)_"), np.where(df.grid_corroborated, "B", "C"),
                        np.where(df.capacity_mw_best.notna(), "D", "")))
df["needs_paper_check"] = df.capacity_mw_best.isna() | df.asset_type.str.match(r"^(2|3|6|7|8|9|10)_")
df["deal_status"] = "not_checked"
for _, check in deal_checks.iterrows():
    if check.site_id in set(df.site_id):
        df.loc[df.site_id.eq(check.site_id), "deal_status"] = check.deal_status
for field, source_field in [("deal_source_url", "source_url"), ("deal_source_title", "source_title"),
                            ("deal_reviewed_utc", "reviewed_utc"), ("deal_notes", "notes")]:
    df[field] = df.site_id.map(deal_checks.set_index("site_id")[source_field]).fillna("")
df["repower_signal"] = pd.Series(pd.NA, index=df.index, dtype="boolean")
plant_ids = pd.to_numeric(df.eia_plant_id, errors="coerce")
df.loc[plant_ids.isin(planned_unit_count.index), "repower_signal"] = True
df.loc[plant_ids.notna() & ~plant_ids.isin(planned_unit_count.index), "repower_signal"] = False
df["retired_eligible"] = (df.status.eq("retired_full") & pd.to_numeric(df.retired_mw, errors="coerce").ge(100)).astype("boolean")
df["watchlist_eligible"] = pd.to_numeric(df.retiring_mw_2026_2030, errors="coerce").ge(100).astype("boolean")
df["retrieval_date"] = max(man.retrieved_utc.astype(str).str[:10])

cols = ["site_id", "name", "asset_type", "status", "confidence", "mw_confidence", "capacity_mw_best", "capacity_basis",
        "lat", "lon", "state", "county", "iso_rto", "ba_code", "ba_is_proxy", "operator", "owner_current",
        "built_year", "closure_year", "last_unit_retirement_year", "planned_retirement_year", "planned_retirement_last_year", "retired_mw", "operating_mw_remaining",
        "retiring_mw_2026_2030", "planned_new_mw_same_plant", "repower_signal", "grid_voltage_kv_eia", "tx_owner_eia",
        "nearest_sub_km", "nearest_sub_name", "nearest_sub_feature_id", "nearest_sub_voltage_ambiguous", "substation_feature_ids_5km", "nearest_sub_max_kv", "max_sub_kv_5km",
        "nearest_line_km", "nearest_line_feature_id", "nearest_line_status", "nearest_line_source_date", "nearest_line_voltage_ambiguous", "line_feature_ids_2km", "line_feature_ids_5km", "nearest_line_kv", "max_line_kv_2km", "max_line_kv_5km", "grid_corroborated", "geo_coordinates_valid", "capacity_factor_2025", "cf_percentile_in_iso", "peak_ghg_tco2e",
        "ghgrp_last_year", "eia_plant_id", "ghgrp_id", "frs_id", "deal_status", "deal_source_url", "deal_source_title", "deal_reviewed_utc", "deal_notes", "verified_load_mw", "retired_eligible", "watchlist_eligible", "physical_site_id", "nearby_other_eia_ids", "nearby_other_eia_count", "nearest_other_eia_id", "nearest_other_eia_distance_m", "nearby_other_eia_statuses", "ba_proxy_code", "ba_proxy_donor_site_id", "ba_proxy_distance_km", "ba_proxy_outcome", "needs_paper_check", "confidence_reason", "retrieval_date"]
for c in cols:
    if c not in df.columns: df[c] = np.nan
df = df[cols]
for c in ["built_year", "closure_year", "last_unit_retirement_year", "planned_retirement_year", "planned_retirement_last_year"]:
    df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
df.to_csv(OUT / "sites.csv", index=False)

# Exact, per-cell evidence with rule versions and all input fields for derived
# facts. Build date is separate from original source retrieval/publication date.
RULES = {
    "site_id": ("identity.stable_id.v1", "eia_plant_id|ghgrp_id"),
    "iso_rto": ("geo.iso_from_ba.v1", "ba_code"),
    "capacity_mw_best": ("capacity.primary_or_eia_nameplate.v1", "retired_mw|retiring_mw_2026_2030|manual_facts"),
    "retired_mw": ("capacity.sum_retired_units.v1", "EIA-860M Retired.Nameplate Capacity (MW)"),
    "operating_mw_remaining": ("capacity.sum_operating_units.v1", "EIA-860M Operating.Nameplate Capacity (MW)"),
    "retiring_mw_2026_2030": ("capacity.sum_planned_retirement_units_2026_2030.v1", "EIA-860M Operating.Nameplate Capacity (MW)|Planned Retirement Year"),
    "planned_new_mw_same_plant": ("capacity.sum_planned_units.v1", "EIA-860M Planned.Nameplate Capacity (MW)"),
    "last_unit_retirement_year": ("activity.max_unit_retirement_year.v1", "EIA-860M Retired.Retirement Year"),
    "planned_retirement_year": ("activity.min_planned_retirement_year_2026_2030.v1", "EIA-860M Operating.Planned Retirement Year"),
    "planned_retirement_last_year": ("activity.max_planned_retirement_year_2026_2030.v1", "EIA-860M Operating.Planned Retirement Year"),
    "retired_eligible": ("eligibility.retired_full_at_least_100mw.v1", "status|retired_mw"),
    "watchlist_eligible": ("eligibility.scheduled_at_least_100mw_2026_2030.v1", "retiring_mw_2026_2030"),
    "repower_signal": ("activity.planned_unit_presence.v1", "EIA-860M Planned.Plant ID"),
    "closure_year": ("closure.explicit_attestation_only.v1", "curated site_facts.csv"),
    "verified_load_mw": ("load.direct_evidence_only.v1", "curated load-service evidence"),
    "capacity_factor_2025": ("renewables.generation_divided_by_annual_capacity.v1", "EIA-923 2025 net generation|EIA-860 2025 operable nameplate|exclude 2025 commissioning, in-year uprate/derate, explicit 2025 retirement"),
    "cf_percentile_in_iso": ("renewables.percentile_by_iso_fuel.v1", "capacity_factor_2025|iso_rto|asset_type"),
    "physical_site_id": ("crosswalk.reviewed_association_only.v1", "curated physical_site_crosswalk.csv"),
    "deal_status": ("deal_checks.explicit_status_or_not_checked.v1", "curated deal_checks.csv"),
    "deal_source_url": ("deal_checks.source_urls.v1", "curated deal evidence source_url"),
    "deal_source_title": ("deal_checks.source_titles.v1", "curated deal evidence source_title"),
    "deal_reviewed_utc": ("deal_checks.latest_reviewed_date.v1", "curated deal evidence reviewed_utc"),
    "deal_notes": ("deal_checks.evidence_notes.v1", "curated deal evidence notes"),
    "grid_corroborated": ("grid.proximity_threshold.v1", "nearest_sub_km|nearest_line_km"),
    "geo_coordinates_valid": ("geo.finite_paired_in_range.v1", "lat|lon"),
    "confidence": ("confidence.grade_rules.v1", "capacity_basis|asset_type|status|grid_corroborated"),
    "mw_confidence": ("confidence.mw_grade_rules.v1", "capacity_mw_best|capacity_basis|grid_corroborated"),
    "confidence_reason": ("confidence.explanation_map.v1", "confidence"),
    "capacity_basis": ("capacity.basis_definition.v1", "capacity_mw_best"),
    "eia_plant_id": ("identity.eia_plant_id.v1", "EIA-860M Plant ID"),
    "ghgrp_id": ("identity.ghgrp_id.v1", "GHGRP Facility Id"),
    "frs_id": ("identity.facility_registry_id.v1", "GHGRP FRS Id"),
    "ba_code": ("geo.ba_proxy.v1", "EIA-860M source BA|site coordinate|ba_proxy_distance_km"),
    "needs_paper_check": ("review.paper_check_flags.v1", "capacity_mw_best|asset_type"),
    "retrieval_date": ("source.retrieval_date_from_manifest.v1", "data/raw/MANIFEST.csv"),
    "name": ("source.eia_plant_name.v1", "EIA-860M Plant Name|GHGRP Facility Name"),
    "lat": ("source.reported_latitude.v1", "EIA-860M Latitude|GHGRP Latitude"),
    "lon": ("source.reported_longitude.v1", "EIA-860M Longitude|GHGRP Longitude"),
    "state": ("source.reported_state.v1", "EIA-860M Plant State|GHGRP State"),
    "county": ("source.reported_county.v1", "EIA-860M County|GHGRP County"),
    "operator": ("source.last_reported_operator.v1", "EIA-860M Entity Name"),
    "built_year": ("activity.earliest_operating_year.v1", "EIA-860M Operating Year"),
    "grid_voltage_kv_eia": ("grid.eia_plant_voltage.v1", "EIA-860 Plant.Grid Voltage (kV)"),
    "tx_owner_eia": ("grid.eia_transmission_owner.v1", "EIA-860 Plant.Transmission or Distribution System Owner"),
    "peak_ghg_tco2e": ("emissions.max_reported_year.v1", "GHGRP annual reported CO2e fields"),
    "ghgrp_last_year": ("activity.last_ghgrp_reporting_year.v1", "GHGRP annual reported fields"),
    "asset_type": ("taxonomy.fuel_or_naics_mapping.v1", "EIA-860M Energy Source Code|GHGRP Primary NAICS Code"),
    "status": ("activity.status_sheet_or_manual_attestation.v1", "EIA-860M status sheet|curated site_facts.csv"),
    "ba_is_proxy": ("geo.proxy_marker.v1", "ba_proxy_outcome"),
    "nearest_sub_km": ("grid.point_to_substation_distance.v2", "site lat/lon|HIFLD substation point geometry"),
    "nearest_sub_name": ("grid.stable_nearest_substation.v2", "site lat/lon|HIFLD feature ID/name"),
    "nearest_sub_feature_id": ("grid.stable_nearest_substation.v2", "site lat/lon|HIFLD feature ID"),
    "nearest_sub_max_kv": ("grid.nearest_substation_voltage.v2", "site lat/lon|HIFLD feature voltage"),
    "nearest_sub_voltage_ambiguous": ("grid.nearest_voltage_tie_check.v2", "nearest tied HIFLD feature voltages"),
    "substation_feature_ids_5km": ("grid.substations_within_5km.v2", "site lat/lon|HIFLD substation geometries"),
    "max_sub_kv_5km": ("grid.max_substation_voltage_within_5km.v2", "site lat/lon|HIFLD feature voltage"),
    "nearest_line_km": ("grid.point_to_line_distance.v2", "site lat/lon|HIFLD transmission line segments"),
    "nearest_line_kv": ("grid.nearest_line_voltage.v2", "site lat/lon|HIFLD feature voltage"),
    "nearest_line_feature_id": ("grid.stable_nearest_line.v2", "site lat/lon|HIFLD feature ID"),
    "nearest_line_status": ("grid.nearest_line_reported_status.v2", "nearest HIFLD feature STATUS"),
    "nearest_line_source_date": ("grid.nearest_line_source_date.v2", "nearest HIFLD feature source date"),
    "nearest_line_voltage_ambiguous": ("grid.nearest_voltage_tie_check.v2", "nearest tied HIFLD feature voltages"),
    "line_feature_ids_2km": ("grid.lines_within_2km.v2", "site lat/lon|HIFLD transmission line segments"),
    "line_feature_ids_5km": ("grid.lines_within_5km.v2", "site lat/lon|HIFLD transmission line segments"),
    "max_line_kv_2km": ("grid.max_line_voltage_within_2km.v2", "site lat/lon|HIFLD feature voltage"),
    "max_line_kv_5km": ("grid.max_line_voltage_within_5km.v2", "site lat/lon|HIFLD feature voltage"),
    "nearby_other_eia_ids": ("crosswalk.nearby_operating_or_planned_screen.v1", "EIA-860M all Plant IDs/statuses|reported coordinates"),
    "nearby_other_eia_count": ("crosswalk.nearby_operating_or_planned_distinct_id_count.v1", "nearby_other_eia_ids"),
    "nearest_other_eia_id": ("crosswalk.nearest_other_operating_or_planned_id.v1", "EIA-860M all Plant IDs/statuses|reported coordinates"),
    "nearest_other_eia_distance_m": ("crosswalk.nearest_other_eia_distance.v1", "EIA-860M all reported coordinates"),
    "nearby_other_eia_statuses": ("crosswalk.nearby_source_statuses.v1", "EIA-860M Operating|Planned|Retired sheet presence"),
    "ba_proxy_code": ("geo.nearest_valid_eia_ba_proxy.v1", "EIA-860M BA code|coordinates|40 km threshold"),
    "ba_proxy_donor_site_id": ("geo.nearest_valid_eia_ba_donor.v1", "EIA-860M Plant ID|coordinates|BA code"),
    "ba_proxy_distance_km": ("geo.nearest_valid_eia_ba_distance.v1", "site lat/lon|donor lat/lon"),
    "ba_proxy_outcome": ("geo.ba_proxy_eligibility_outcome.v1", "asset_type|ba_code|coordinates|donor availability"),
}
GRID_FIELDS = {"nearest_sub_km": "HSUB", "nearest_sub_name": "HSUB", "nearest_sub_max_kv": "HSUB", "max_sub_kv_5km": "HSUB",
               "nearest_sub_feature_id": "HSUB", "nearest_sub_voltage_ambiguous": "HSUB", "substation_feature_ids_5km": "HSUB",
               "nearest_line_km": "HTX", "nearest_line_kv": "HTX", "nearest_line_voltage_kv": "HTX", "max_line_kv_2km": "HTX",
               "max_line_kv_5km": "HTX", "nearest_line_feature_id": "HTX", "nearest_line_status": "HTX", "nearest_line_source_date": "HTX",
               "nearest_line_voltage_ambiguous": "HTX", "line_feature_ids_2km": "HTX", "line_feature_ids_5km": "HTX"}
GRID_FIELDS["nearest_sub_feature_id"] = "HSUB"
SOURCE_PATHS = {
    "site_id": SRC["860M"][1] + ";" + SRC["GHGRP"][1], "capacity_factor_2025": SRC["923"][1] + ";data/raw/eia860/extracted/3_1_Generator_Y2025.xlsx",
    "cf_percentile_in_iso": SRC["923"][1] + ";data/raw/eia860/extracted/3_1_Generator_Y2025.xlsx",
    "retired_eligible": SRC["860M"][1], "watchlist_eligible": SRC["860M"][1], "repower_signal": SRC["860M"][1],
    "ba_proxy_code": SRC["860M"][1], "ba_proxy_donor_site_id": SRC["860M"][1], "ba_proxy_distance_km": SRC["860M"][1],
    "ba_proxy_outcome": SRC["860M"][1], "nearby_other_eia_ids": SRC["860M"][1], "nearby_other_eia_count": SRC["860M"][1],
    "nearest_other_eia_id": SRC["860M"][1], "nearest_other_eia_distance_m": SRC["860M"][1], "nearby_other_eia_statuses": SRC["860M"][1],
    "grid_corroborated": SRC["HSUB"][1] + ";" + SRC["HTX"][1],
    "confidence": SRC["860M"][1] + ";" + SRC["HSUB"][1] + ";" + SRC["HTX"][1],
    "mw_confidence": SRC["860M"][1] + ";" + SRC["HSUB"][1] + ";" + SRC["HTX"][1],
    "confidence_reason": SRC["860M"][1] + ";" + SRC["HSUB"][1] + ";" + SRC["HTX"][1],
    "ba_code": SRC["860M"][1],
    "ba_is_proxy": SRC["860M"][1], "needs_paper_check": SRC["860M"][1] + ";" + SRC["GHGRP"][1],
    "retrieval_date": SRC["860M"][1] + ";" + SRC["GHGRP"][1],
    "last_unit_retirement_year": SRC["860M"][1], "planned_retirement_year": SRC["860M"][1],
    "planned_retirement_last_year": SRC["860M"][1], "status": SRC["860M"][1],
    "capacity_mw_best": SRC["860M"][1], "operating_mw_remaining": SRC["860M"][1],
    "planned_new_mw_same_plant": SRC["860M"][1],
    "geo_coordinates_valid": SRC["860M"][1] + ";" + SRC["GHGRP"][1],
    "eia_plant_id": SRC["860M"][1], "ghgrp_id": SRC["GHGRP"][1], "frs_id": SRC["GHGRP"][1],
    "closure_year": "data/curated/site_facts.csv", "verified_load_mw": "data/curated/load_service_evidence.csv",
    "physical_site_id": "data/curated/physical_site_crosswalk.csv", "deal_status": "data/curated/curation_register.csv",
    "deal_source_url": "data/curated/deal_checks.csv;data/curated/reviews/*.csv",
    "deal_source_title": "data/curated/deal_checks.csv;data/curated/reviews/*.csv",
    "deal_reviewed_utc": "data/curated/deal_checks.csv;data/curated/reviews/*.csv",
    "deal_notes": "data/curated/deal_checks.csv;data/curated/reviews/*.csv",
    "capacity_basis": SRC["860M"][1], "asset_type": SRC["860M"][1],
    "grid_voltage_kv_eia": SRC["860"][1], "tx_owner_eia": SRC["860"][1],
}
for fld in GRID_FIELDS:
    SOURCE_PATHS[fld] = SRC[GRID_FIELDS[fld]][1]
for fld in ("iso_rto",):
    SOURCE_PATHS[fld] = SRC["860M"][1]
prov_by_id = {r["site_id"]: p for r, p in rows}
with open(OUT / "provenance.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["site_id", "field", "value", "source", "source_file", "retrieved", "confidence", "rule_id", "input_fields", "source_url", "source_date", "notes"])
    for _, r in df.iterrows():
        for fld in df.columns:
            v = r[fld]
            if pd.isna(v) or (isinstance(v, str) and not v.strip()):
                continue
            source = path = source_url = source_date = manual_retrieved = notes = ""
            fact = manual_source_by_site_field.get((r.site_id, fld))
            if fact is not None:
                source, path, source_url, source_date = fact.source_title, fact.source_file, fact.source_url, fact.source_date
                manual_retrieved = fact.reviewed_utc
            elif fld == "physical_site_id" and r.physical_site_id:
                cross = crosswalk[crosswalk.site_id.eq(r.site_id)].iloc[0]
                source, path, source_url, source_date = cross.source_title, "data/curated/physical_site_crosswalk.csv", cross.source_url, cross.source_date
                manual_retrieved = cross.reviewed_utc
            elif fld == "deal_status" and r.deal_status != "not_checked":
                check = deal_checks[deal_checks.site_id.eq(r.site_id)].iloc[0]
                source, path, source_url, source_date = check.source_title, check.source_file, check.source_url, check.source_date
                manual_retrieved, notes = check.reviewed_utc, check.notes
            elif fld.startswith("deal_") and fld != "deal_status":
                check = deal_checks[deal_checks.site_id.eq(r.site_id)].iloc[0]
                source, path, source_url, source_date = check.source_title, check.source_file, check.source_url, check.source_date
                manual_retrieved, notes = check.reviewed_utc, check.notes
            elif fld == "deal_status":
                source = "No deal-check evidence recorded in curated review snapshot"
                path = "data/curated/curation_register.csv"
                manual_retrieved = deal_snapshot_date
                notes = "not_checked is the absence of a reviewed deal-check row as of this curated snapshot"
            elif fld in prov_by_id.get(r.site_id, {}):
                source, path = prov_by_id[r.site_id][fld]
                if source == SRC["KYPSC"][0]:
                    source = "Kentucky PSC case 2026-00115 / primary filing"
                    source_url = "https://psc.ky.gov/pscscf/2026%20cases/2026-00115/20260414_Big%20Rivers%20Electric%20Corporation%20Contract%20Filing.pdf#page=1"
                    source_date = "2026-04-14"
            elif fld in GRID_FIELDS:
                key = GRID_FIELDS[fld]; source, path = SRC[key]
            elif fld in RULES:
                source, path = "Derived field; rule version recorded", SOURCE_PATHS.get(fld, "")
            else:
                raise ValueError(f"No lineage definition for populated output: {r.site_id}.{fld}")
            rule, inputs = RULES.get(fld, ("source.field.v1", fld))
            confidence = r.mw_confidence if fld in ("capacity_mw_best", "verified_load_mw") else r.confidence
            if fact is not None:
                notes = fact.notes
            elif fld == "physical_site_id" and r.physical_site_id:
                notes = cross.notes
            w.writerow([r.site_id, fld, v, source, path, manual_retrieved or retrieved(path), confidence, rule, inputs, source_url, source_date, notes])

# Strict GeoJSON emits one feature per row, retaining unmappable records with
# null geometry. RFC 8259 JSON rejects NaN and Infinity.
def json_value(v):
    if v is pd.NA or v is None:
        return None
    if isinstance(v, (np.bool_, bool)):
        return bool(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return float(v) if math.isfinite(float(v)) else None
    if pd.isna(v):
        return None
    return v

feats = []
for _, r in df.iterrows():
    lat, lon = json_value(r.lat), json_value(r.lon)
    valid = lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180
    props = {k: json_value(v) for k, v in r.items() if k not in ("lat", "lon")}
    feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]} if valid else None, "properties": props})
with open(OUT / "sites.geojson", "w") as f:
    json.dump({"type": "FeatureCollection", "features": feats}, f, allow_nan=False, separators=(",", ":"))
write_stage10_snapshot(ROOT)
print(len(df), df.groupby(["asset_type", "status"]).size())

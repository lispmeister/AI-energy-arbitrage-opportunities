"""Build the v0 candidate-site dataset from bulk sources.

Outputs (data/processed/):
  sites.csv / sites.geojson   one row per candidate site (wide)
  provenance.csv              per-field provenance: site_id, field, value, source, source_id, retrieved, confidence
Rules follow docs/METHODOLOGY.md (v1). No value is invented: unknown fields stay blank.
"""
import json, math, csv, datetime, pathlib
import numpy as np, pandas as pd
from scipy.spatial import cKDTree

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data/raw", ROOT / "data/processed"
OUT.mkdir(parents=True, exist_ok=True)
man = pd.read_csv(RAW / "MANIFEST.csv").set_index("path")
def retrieved(rel):
    return man.loc[rel, "retrieved_utc"][:10] if rel in man.index else ""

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
    d["mw"] = pd.to_numeric(d["Nameplate Capacity (MW)"], errors="coerce").fillna(0)

op["plan_ret_year"] = pd.to_numeric(op["Planned Retirement Year"], errors="coerce")
op_thermal = op[op.fuel != "other"]
op_mw = op.groupby("Plant ID").mw.sum()
retiring = op_thermal[(op_thermal.plan_ret_year >= 2026) & (op_thermal.plan_ret_year <= 2030)]
retiring_mw = retiring.groupby("Plant ID").mw.sum()
retiring_yr = retiring.groupby("Plant ID").plan_ret_year.min()
planned_mw = pl.groupby("Plant ID").mw.sum()  # new units planned at same plant = repower signal

ret_th = ret[ret.fuel != "other"].copy()
ret_th["Retirement Year"] = pd.to_numeric(ret_th["Retirement Year"], errors="coerce")
ret_th["Operating Year"] = pd.to_numeric(ret_th["Operating Year"], errors="coerce")
ret_mw = ret_th.groupby("Plant ID").mw.sum()
ret_fuel = ret_th.groupby(["Plant ID", "fuel"]).mw.sum().unstack(fill_value=0).idxmax(axis=1)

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
    rmw = float(ret_mw.get(pid, 0)); omw = float(op_mw.get(pid, 0)); rtmw = float(retiring_mw.get(pid, 0))
    if rmw >= 50 and omw == 0:
        status = "retired_full"
    elif rmw >= 50 and omw > 0:
        status = "retired_partial"
    else:
        status = "retiring_planned"
    if status == "retiring_planned":
        fuel = retiring[retiring["Plant ID"] == pid].groupby("fuel").mw.sum().idxmax()
        cap = rtmw
        yrs = retiring[retiring["Plant ID"] == pid]
        built = yrs["Operating Year"].min() if "Operating Year" in yrs else np.nan
        closure = np.nan; plan_close = retiring_yr.get(pid)
    else:
        fuel = ret_fuel.get(pid); cap = rmw
        rr = ret_th[ret_th["Plant ID"] == pid]
        built = rr["Operating Year"].min(); closure = rr["Retirement Year"].max(); plan_close = retiring_yr.get(pid, np.nan)
    kv = p860["Grid Voltage (kV)"].get(pid, np.nan) if pid in p860.index else np.nan
    tx_owner = p860["Transmission or Distribution System Owner"].get(pid, "") if pid in p860.index else ""
    rec = dict(site_id=f"EIA-{pid}", name=m["Plant Name"], asset_type=TYPE_OF_FUEL.get(fuel, "4_gas_oil_plant"),
               status=status, lat=m["Latitude"], lon=m["Longitude"], state=m["Plant State"], county=m["County"],
               ba_code=m["Balancing Authority Code"], iso_rto=iso_of(m["Balancing Authority Code"]),
               capacity_mw_best=round(cap, 1), capacity_basis="retired_plant_nameplate" if status != "retiring_planned" else "planned_retirement_nameplate",
               retired_mw=round(rmw, 1), operating_mw_remaining=round(omw, 1), retiring_mw_2026_2030=round(rtmw, 1),
               planned_new_mw_same_plant=round(float(planned_mw.get(pid, 0)), 1),
               built_year=built, closure_year=closure, planned_retirement_year=plan_close,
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
               closure_year=(int(r.last_year) + 1) if stopped else np.nan, planned_retirement_year=np.nan,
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
               owner_current="TeraWulf Inc. (acquired 2026-02-02 per ENR)", closure_year=2022)
    prov.update({k: SRC["KYPSC"] for k in ["capacity_mw_best", "status", "owner_current", "closure_year"]})

# ---------------- Intermittent: low capacity factor proxy for curtailment ----------------
g923 = pd.read_excel(RAW / "eia923/extracted/EIA923_Schedules_2_3_4_5_M_12_2025_Final.xlsx", "Page 1 Generation and Fuel Data", header=5)
g923 = g923.rename(columns=lambda c: c.replace("\n", " "))
g923["Net Generation (Megawatthours)"] = pd.to_numeric(g923["Net Generation (Megawatthours)"], errors="coerce")
gen = g923[g923["Reported Fuel Type Code"].isin(["WND", "SUN"])].groupby(["Plant Id", "Reported Fuel Type Code"])["Net Generation (Megawatthours)"].sum()
opr = op[op["Energy Source Code"].isin(["WND", "SUN"])]
opr = opr[pd.to_numeric(opr["Operating Year"], errors="coerce") <= 2024]  # full-year 2025 operation
cap = opr.groupby(["Plant ID", "Energy Source Code"]).mw.sum()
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
    add(rec, prov)

df = pd.DataFrame([r for r, _ in rows])
provs = [p for _, p in rows]
df["lat"] = pd.to_numeric(df.lat, errors="coerce"); df["lon"] = pd.to_numeric(df.lon, errors="coerce")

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
df["deal_status"] = np.where(df.status == "acquired_in_redevelopment", "acquired", "not_checked")
df["repower_signal"] = df.planned_new_mw_same_plant.fillna(0) > 0
df["retrieval_date"] = datetime.date.today().isoformat()

cols = ["site_id", "name", "asset_type", "status", "confidence", "mw_confidence", "capacity_mw_best", "capacity_basis",
        "lat", "lon", "state", "county", "iso_rto", "ba_code", "ba_is_proxy", "operator", "owner_current",
        "built_year", "closure_year", "planned_retirement_year", "retired_mw", "operating_mw_remaining",
        "retiring_mw_2026_2030", "planned_new_mw_same_plant", "repower_signal", "grid_voltage_kv_eia", "tx_owner_eia",
        "nearest_sub_km", "nearest_sub_name", "nearest_sub_max_kv", "max_sub_kv_5km", "nearest_line_km", "nearest_line_kv",
        "max_line_kv_2km", "grid_corroborated", "capacity_factor_2025", "cf_percentile_in_iso", "peak_ghg_tco2e",
        "ghgrp_last_year", "eia_plant_id", "ghgrp_id", "frs_id", "deal_status", "needs_paper_check", "confidence_reason", "retrieval_date"]
for c in cols:
    if c not in df.columns: df[c] = np.nan
df = df[cols]
for c in ["built_year", "closure_year", "planned_retirement_year"]:
    df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
df.to_csv(OUT / "sites.csv", index=False)

# per-field provenance (long)
with open(OUT / "provenance.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["site_id", "field", "value", "source", "source_file", "retrieved", "confidence"])
    grid = {"nearest_sub_km": "HSUB", "nearest_sub_name": "HSUB", "nearest_sub_max_kv": "HSUB", "max_sub_kv_5km": "HSUB",
            "nearest_line_km": "HTX", "nearest_line_kv": "HTX", "max_line_kv_2km": "HTX"}
    for (idx, r), prov in zip(df.iterrows(), provs):
        for fld, (src, path) in prov.items():
            v = r.get(fld)
            if pd.isna(v) or v == "": continue
            conf = r.mw_confidence if fld == "capacity_mw_best" else r.confidence
            w.writerow([r.site_id, fld, v, src, path, retrieved(path), conf])
        for fld, key in grid.items():
            v = r.get(fld)
            if pd.isna(v): continue
            src, path = SRC[key]; w.writerow([r.site_id, fld, v, src, path, retrieved(path), "C" if key == "HSUB" else "B"])
        if r.ba_is_proxy and r.ba_code:
            w.writerow([r.site_id, "ba_code", r.ba_code, "nearest EIA plant BA within 40 km (proxy)", SRC["860M"][1], retrieved(SRC["860M"][1]), "D"])

# GeoJSON
feats = []
for _, r in df[df.lat.notna()].iterrows():
    props = {k: (None if (isinstance(v, float) and math.isnan(v)) or v is pd.NA else (v.item() if hasattr(v, "item") else v)) for k, v in r.items() if k not in ("lat", "lon")}
    feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [float(r.lon), float(r.lat)]}, "properties": props})
json.dump({"type": "FeatureCollection", "features": feats}, open(OUT / "sites.geojson", "w"), default=str)
print(len(df), df.groupby(["asset_type", "status"]).size())

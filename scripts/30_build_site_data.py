"""Slim data/processed into compact JSON for the static site (site/data/).

Run after 10_build_sites.py and 20_summarize.py. No network access.
Outputs: site/data/sites.json, bundles.json, meta.json, plus downloadable copies of the CSV/GeoJSON files.
"""
import json, math, shutil, subprocess, datetime, pathlib
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
P, S, OUT = ROOT / "data/processed", ROOT / "data/processed/summary", ROOT / "site/data"
OUT.mkdir(parents=True, exist_ok=True)

d = pd.read_csv(P / "sites.csv")
prov = pd.read_csv(P / "provenance.csv")
sources = sorted(prov.source.unique())
src_idx = {s: i for i, s in enumerate(sources)}
site_sources = prov.groupby("site_id").source.apply(lambda s: sorted({src_idx[x] for x in s})).to_dict()

def clean(v):
    if v is None or (isinstance(v, float) and math.isnan(v)) or v is pd.NA:
        return None
    if hasattr(v, "item"):
        v = v.item()
    return v

KEYS = {  # compact key -> column, rounding digits
    "id": ("site_id", None), "n": ("name", None), "t": ("asset_type", None), "s": ("status", None), "g": ("confidence", None),
    "mc": ("mw_confidence", None), "mw": ("capacity_mw_best", 1), "mb": ("capacity_basis", None),
    "la": ("lat", 4), "lo": ("lon", 4), "st": ("state", None), "co": ("county", None), "iso": ("iso_rto", None),
    "ba": ("ba_code", None), "op": ("operator", None), "ow": ("owner_current", None),
    "by": ("built_year", 0), "cy": ("closure_year", 0), "pr": ("planned_retirement_year", 0),
    "rmw": ("retired_mw", 1), "omw": ("operating_mw_remaining", 1), "tmw": ("retiring_mw_2026_2030", 1),
    "nmw": ("planned_new_mw_same_plant", 1), "rp": ("repower_signal", None),
    "kv": ("grid_voltage_kv_eia", 0), "sk": ("nearest_sub_km", 1), "sn": ("nearest_sub_name", None), "skv": ("max_sub_kv_5km", 0),
    "lk": ("nearest_line_km", 1), "lkv": ("max_line_kv_2km", 0), "gc": ("grid_corroborated", None),
    "cf": ("capacity_factor_2025", 3), "cfp": ("cf_percentile_in_iso", 2), "ghg": ("peak_ghg_tco2e", 0), "gy": ("ghgrp_last_year", 0),
    "ds": ("deal_status", None), "pp": ("needs_paper_check", None), "why": ("confidence_reason", None), "bp": ("ba_is_proxy", None),
}
rows = []
for _, r in d.iterrows():
    o = {}
    for k, (col, nd) in KEYS.items():
        v = clean(r[col])
        if v is None or v == "":
            continue
        if nd is not None and isinstance(v, (int, float)):
            v = round(v, nd) if nd else int(v)
        if isinstance(v, bool) and not v and k in ("rp", "pp", "bp", "gc"):
            continue
        o[k] = v
    o["src"] = site_sources.get(r.site_id, [])
    rows.append(o)
json.dump({"sources": sources, "sites": rows}, open(OUT / "sites.json", "w"), separators=(",", ":"))

# bundles: the zone clusters assembled from 50-300 MW sites (first group in bundles_500mw.csv)
b = pd.read_csv(S / "bundles_500mw.csv")
b = b[b.bundle.str.startswith("small")]
zone_names = {"BA:FPC": "Duke Energy Florida (BA FPC, non-RTO)"}
bund = []
byid = d.set_index("site_id")
for _, r in b.iterrows():
    members = []
    for sid in r.site_ids.split(";"):
        m = byid.loc[sid]
        members.append({"id": sid, "n": m["name"], "st": m.state, "mw": round(float(m.capacity_mw_best)), "g": m.confidence,
                        "la": round(float(m.lat), 4), "lo": round(float(m.lon), 4)})
    bund.append({"zone": zone_names.get(r.zone, r.zone), "mw": int(r.total_mw), "spread_km": int(r.max_spread_km),
                 "grades": r.grades, "members": members})
bund.sort(key=lambda x: -x["mw"])
json.dump(bund, open(OUT / "bundles.json", "w"), separators=(",", ":"))

def git(*a):
    try:
        return subprocess.check_output(["git", *a], cwd=ROOT, text=True).strip()
    except Exception:
        return ""
stats = json.load(open(S / "stats.json"))
retr = prov.retrieved.dropna().max() if "retrieved" in prov else ""
meta = {"built_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "data_retrieved": str(retr), "data_commit": git("log", "-1", "--format=%h", "--", "data/processed", "scripts"),
        "repo": "https://github.com/lispmeister/AI-energy-arbitrage-opportunities",
        "total_sites": stats["total_sites"], "sites_with_mw": stats["sites_with_mw"], "total_mw": stats["total_mw"],
        "firm_sites": stats["retired_full_clean_sites"], "firm_mw": stats["retired_full_clean_mw"],
        "singles_ge_500": stats["singles_ge_500"], "singles_ge_100": stats["singles_ge_100"]}
json.dump(meta, open(OUT / "meta.json", "w"), indent=1)

for f in ["sites.csv", "sites.geojson"]:
    shutil.copy(P / f, OUT / f)
for f in ["top_candidates_100mw.csv", "bundles_500mw.csv"]:
    shutil.copy(S / f, OUT / f)
sz = sum(p.stat().st_size for p in OUT.iterdir())
print(f"site/data: {len(rows)} sites, {len(bund)} bundles, {sz/1e6:.2f} MB total")

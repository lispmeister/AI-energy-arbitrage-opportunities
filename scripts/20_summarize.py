"""Summary stats, top candidates and 500 MW bundle options from data/processed/sites.csv."""
import json, pathlib
import numpy as np, pandas as pd
ROOT = pathlib.Path(__file__).resolve().parents[1]
P = ROOT / "data/processed"; S = P / "summary"; S.mkdir(exist_ok=True)
d = pd.read_csv(P / "sites.csv")
d["mw"] = d.capacity_mw_best

def agg(by):
    return d.groupby(by).agg(sites=("site_id", "count"), sites_with_mw=("mw", "count"), mw=("mw", "sum")).round(0).sort_values("mw", ascending=False)
for by in ["asset_type", "state", "iso_rto", "confidence", "status"]:
    agg(by).to_csv(S / f"by_{by}.csv")
agg(["iso_rto", "asset_type"]).to_csv(S / "by_iso_asset_type.csv")

# Pool of firm "powered land" candidates: fully retired thermal plants (A-C), plus planned retirements as a watch list
firm = d[d.status.isin(["retired_full", "retiring_planned"]) & d.confidence.isin(["A", "B", "C"]) & (d.mw >= 50)].copy()
firm["zone"] = np.where(firm.iso_rto.isin(["", np.nan]) | firm.iso_rto.isna(), firm.ba_code, np.where(firm.iso_rto == "Non-RTO", "BA:" + firm.ba_code.fillna(""), firm.iso_rto))
top = firm[(firm.mw >= 100)].sort_values(["confidence", "mw"], ascending=[True, False])
top.to_csv(S / "top_candidates_100mw.csv", index=False)

def km(lat1, lon1, lat2, lon2):
    la1, la2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))

def bundles(pool, radius=150, target=500, label=""):
    pool = pool[pool.status == "retired_full"].reset_index(drop=True)
    out, seen = [], set()
    for i, a in pool.sort_values("mw", ascending=False).iterrows():
        cand = pool[(pool.zone == a.zone)].copy()
        cand["dist"] = km(a.lat, a.lon, cand.lat.values, cand.lon.values)
        cand = cand[cand.dist <= radius].sort_values(["confidence", "mw"], ascending=[True, False])
        tot, members = 0, []
        for _, c in cand.iterrows():
            members.append(c); tot += c.mw
            if tot >= target: break
        if tot < target: continue
        key = frozenset(m.site_id for m in members)
        if key in seen: continue
        seen.add(key)
        out.append(dict(bundle=label, zone=a.zone, anchor=a["name"], anchor_state=a.state, n_sites=len(members), total_mw=round(tot),
                        grades="".join(sorted(m.confidence for m in members)), max_spread_km=round(max(m.dist for m in members)),
                        sites="; ".join(f"{m['name']} ({m.state}, {m.mw:.0f} MW, {m.confidence})" for m in members),
                        site_ids=";".join(m.site_id for m in members)))
    return pd.DataFrame(out)

clean = firm[~firm.repower_signal.astype(bool)]
small = clean[clean.mw <= 300]
b_small = bundles(small, label="small sites (50-300 MW), no repower signal")
b_small = b_small.sort_values(["n_sites", "grades"]).drop_duplicates("zone", keep="first") if len(b_small) else b_small
b_any = bundles(clean, label="any size, no repower signal")
singles = clean[(clean.status == "retired_full") & (clean.mw >= 500)].sort_values("mw", ascending=False)
pd.concat([b_small, b_any.sort_values("n_sites").head(30)]).to_csv(S / "bundles_500mw.csv", index=False)

zone_tot = clean[clean.status == "retired_full"].groupby("zone").agg(sites=("site_id", "count"), mw=("mw", "sum"),
            sites_100=("mw", lambda s: (s >= 100).sum()), sites_small=("mw", lambda s: ((s >= 50) & (s <= 300)).sum()),
            mw_small=("mw", lambda s: s[(s <= 300)].sum())).sort_values("mw", ascending=False).round(0)
zone_tot.to_csv(S / "zone_totals_retired_full.csv")

stats = {
    "total_sites": int(len(d)), "sites_with_mw": int(d.mw.notna().sum()), "total_mw": round(float(d.mw.sum())),
    "by_grade": agg("confidence").reset_index().to_dict("records"),
    "by_asset_type": agg("asset_type").reset_index().to_dict("records"),
    "by_iso": agg("iso_rto").reset_index().fillna("").to_dict("records"),
    "by_status": agg("status").reset_index().to_dict("records"),
    "firm_pool_sites": int(len(firm)), "firm_pool_mw": round(float(firm.mw.sum())),
    "retired_full_clean_sites": int((clean.status == "retired_full").sum()),
    "retired_full_clean_mw": round(float(clean[clean.status == "retired_full"].mw.sum())),
    "singles_ge_500": int(len(singles)), "singles_ge_100": int(((clean.status == "retired_full") & (clean.mw >= 100)).sum()),
    "small_bundle_zones": b_small.zone.tolist() if len(b_small) else [],
    "repower_signal_sites": int(firm.repower_signal.astype(bool).sum()),
}
json.dump(stats, open(S / "stats.json", "w"), indent=1, default=str)
print(json.dumps({k: v for k, v in stats.items() if not isinstance(v, list)}, indent=1, default=str))
print(agg("confidence")); print(agg("asset_type")); print(agg("iso_rto"))
print(zone_tot.head(15))
print(b_small[["zone", "n_sites", "total_mw", "grades", "max_spread_km", "sites"]].to_string() if len(b_small) else "no small bundles")

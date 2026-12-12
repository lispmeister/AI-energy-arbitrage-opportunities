"""Build deterministic, capacity-basis-aware summaries and illustrative bundles."""
from __future__ import annotations

import hashlib
import json
import math
import pathlib
import re

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data/processed"
SUMMARY = PROCESSED / "summary"
CONTRACT_VERSION = "summary-v2"

CAPACITY_COLUMNS = {
    "capacity_mw_best": "capacity_basis",
    "retired_mw": "retired_nameplate",
    "retiring_mw_2026_2030": "planned_retirement_nameplate_2026_2030",
    "operating_mw_remaining": "operating_nameplate_remaining",
    "planned_new_mw_same_plant": "planned_new_nameplate",
    "verified_load_mw": "verified_load_service",
}
STRING_COLUMNS = {
    "site_id", "eia_plant_id", "ghgrp_id", "frs_id", "physical_site_id",
    "built_year", "closure_year", "planned_retirement_year",
    "planned_retirement_last_year", "last_unit_retirement_year",
}
BOOL_COLUMNS = {"retired_eligible", "watchlist_eligible", "repower_signal", "ba_is_proxy"}
REVIEWED_DEAL_STATUSES = {"unresolved", "retired_confirmed"}
GENERATED_SUMMARY_FILES = {
    "artifact_manifest.json", "stats.json", "retired_candidates_100mw.csv", "watchlist_100mw.csv",
    "top_candidates_100mw.csv", "bundles_500mw.csv", "bundles_singles_500mw.csv",
    "bundles_multisite_500mw.csv", "zone_totals_all.csv", "zone_totals_retired_full.csv",
}


def read_sites(path: pathlib.Path) -> pd.DataFrame:
    """Keep identifiers and calendar years exact; coerce measures only where used."""
    d = pd.read_csv(path, dtype={c: "string" for c in STRING_COLUMNS}, keep_default_na=False)
    for col in CAPACITY_COLUMNS:
        if col in d:
            d[col] = pd.to_numeric(d[col].replace("", pd.NA), errors="coerce")
    for col in BOOL_COLUMNS:
        if col in d:
            d[col] = d[col].map(_nullable_bool if col == "repower_signal" else _as_bool)
    if "site_id" not in d:
        raise ValueError("sites.csv must contain site_id")
    if d.site_id.eq("").any() or d.site_id.duplicated().any():
        raise ValueError("sites.csv must have unique, nonblank site_id values")
    return d


def _as_bool(value):
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if value is None or pd.isna(value) or str(value).strip() == "":
        return False
    return str(value).strip().lower() in {"true", "1", "yes", "y"}


def _nullable_bool(value):
    if value is None or pd.isna(value) or str(value).strip() == "":
        return pd.NA
    val = str(value).strip().lower()
    if val in {"true", "1", "yes", "y"}:
        return True
    if val in {"false", "0", "no", "n"}:
        return False
    return pd.NA


def _text(series: pd.Series) -> pd.Series:
    return series.astype("string").fillna("").str.strip()


def _safe_key(value) -> str:
    key = re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")
    return key or "unknown"


def _known(series: pd.Series) -> pd.Series:
    return series.notna() & np.isfinite(series)


def aggregate(d: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Counts and known MW columns split by declared capacity basis."""
    x = d.copy()
    for key in keys:
        x[key] = _text(x[key]).replace("", "Unmapped")
    rows = []
    grouped = x.groupby(keys, sort=True, dropna=False)
    for group_key, part in grouped:
        group_key = group_key if isinstance(group_key, tuple) else (group_key,)
        row = dict(zip(keys, (str(v) for v in group_key)))
        row["group"] = " × ".join(row[key] for key in keys)
        row["sites"] = int(len(part))
        for value_col, basis_col in CAPACITY_COLUMNS.items():
            if value_col not in part:
                continue
            vals = part[value_col]
            known = _known(vals)
            row[f"{_safe_key(value_col)}_known_sites"] = int(known.sum())
            # Capacity figures with different meanings are never combined.
            if value_col == "capacity_mw_best" and "capacity_basis" in part:
                bases = _text(part.capacity_basis)
                for basis in sorted(set(bases[known & bases.ne("")])):
                    pick = known & bases.eq(basis)
                    row[f"mw__{_safe_key(basis)}"] = round(float(vals[pick].sum()), 3)
                row["mw_unknown_basis_sites"] = int((known & bases.eq("")).sum())
            else:
                row[f"mw__{_safe_key(basis_col)}"] = round(float(vals[known].sum()), 3) if known.any() else None
        rows.append(row)
    result = pd.DataFrame(rows)
    if result.empty:
        empty_columns = list(keys) + ["group", "sites"]
        for value_col in CAPACITY_COLUMNS:
            if value_col in d:
                empty_columns.append(f"{_safe_key(value_col)}_known_sites")
        empty_columns.append("mw_unknown_basis_sites")
        return pd.DataFrame(columns=empty_columns)
    return result.astype(object).where(pd.notna(result), "")


def _zone_column(d: pd.DataFrame) -> pd.Series:
    iso = _text(d.get("iso_rto", pd.Series("", index=d.index)))
    ba = _text(d.get("ba_code", pd.Series("", index=d.index)))
    proxy_code = _text(d.get("ba_proxy_code", pd.Series("", index=d.index)))
    proxy = d.get("ba_is_proxy", pd.Series(False, index=d.index)).map(_as_bool)
    code = ba.where(ba.ne(""), proxy_code)
    ba_name = np.where(proxy, "Proxy BA:" + code, "BA:" + code)
    return pd.Series(np.where(iso.ne(""), iso, np.where(code.ne(""), ba_name, "Unmapped")), index=d.index)


def _write_csv(frame: pd.DataFrame, path: pathlib.Path) -> None:
    frame.to_csv(path, index=False, lineterminator="\n", na_rep="")


def _write_artifact_manifest(summary: pathlib.Path, input_rev: str, build_rev: str) -> None:
    """Stamp every generated summary so stage 30 cannot mix generations."""
    files = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(summary.iterdir(), key=lambda p: p.name)
        if path.is_file() and path.name != "artifact_manifest.json"
    }
    manifest = {"input_revision": input_rev, "build_revision": build_rev, "files": files}
    (summary / "artifact_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )


def _number(row, field, default=0.0):
    v = row.get(field)
    return default if pd.isna(v) or v == "" else float(v)


def haversine_km(lat1, lon1, lat2, lon2):
    la1, la2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return float(6371 * 2 * np.arcsin(np.sqrt(a)))


def bundle_candidates(d: pd.DataFrame, radius_km=150.0, target_mw=500.0) -> pd.DataFrame:
    """Greedy, reproducible examples; excludes unlocated, proxy, duplicate, or conflicting sites."""
    columns = ["kind", "bundle", "zone", "target_mw", "total_mw", "n_sites", "anchor_id", "anchor_name",
               "anchor_state", "radius_km", "max_spread_km", "grades", "deal_statuses", "illustrative",
               "site_ids", "sites"]
    x = d.copy()
    x["zone"] = _zone_column(x)
    x["lat"] = pd.to_numeric(x.get("lat", pd.Series(index=x.index, dtype=float)).replace("", pd.NA), errors="coerce")
    x["lon"] = pd.to_numeric(x.get("lon", pd.Series(index=x.index, dtype=float)).replace("", pd.NA), errors="coerce")
    x["_mw"] = pd.to_numeric(x.get("retired_mw", pd.Series(index=x.index, dtype=float)), errors="coerce")
    # Historical single-site examples are >=500 MW. Multi-site examples are only
    # 50-300 MW retired sites, with unknown/positive same-ID repower signals excluded.
    full_retirement = x.get("status", pd.Series("", index=x.index)).eq("retired_full")
    repower = x.get("repower_signal", pd.Series(pd.NA, index=x.index)).map(_nullable_bool)
    size_ok = (x._mw.ge(50) & x._mw.le(300)) | x._mw.ge(500)
    eligible = full_retirement & size_ok & repower.eq(False)
    proxy = x.get("ba_is_proxy", pd.Series(False, index=x.index)).map(_as_bool)
    deal_status = _text(x.get("deal_status", pd.Series("", index=x.index))).str.strip().str.lower()
    review_url = _text(x.get("deal_source_url", pd.Series("", index=x.index))).str.strip()
    review_date = pd.to_datetime(_text(x.get("deal_reviewed_utc", pd.Series("", index=x.index))), errors="coerce", utc=True)
    documented_review = (
        deal_status.isin(REVIEWED_DEAL_STATUSES)
        & review_url.str.match(r"^https?://[^/\s]+", case=False)
        & review_date.notna()
    )
    nearby = pd.to_numeric(x.get("nearby_other_eia_count", pd.Series(0, index=x.index)), errors="coerce").fillna(0).gt(0)
    x = x[eligible & documented_review & ~proxy & ~nearby & x.zone.ne("Unmapped") & x.lat.between(-90, 90) & x.lon.between(-180, 180) & x._mw.notna()]
    # If multiple records have a reviewed physical-site ID, retain one stable representative.
    x["_physical"] = _text(x.get("physical_site_id", pd.Series("", index=x.index)))
    reviewed = x[x._physical.ne("")].sort_values("site_id").drop_duplicates("_physical", keep="first")
    unreviewed = x[x._physical.eq("")]
    x = pd.concat([reviewed, unreviewed]).sort_values("site_id").reset_index(drop=True)
    if x.empty:
        return pd.DataFrame(columns=columns)

    rows, seen = [], set()
    # Singles have a direct member anchor and a true zero spread.
    for _, site in x[x._mw.ge(target_mw)].sort_values(["_mw", "site_id"], ascending=[False, True]).iterrows():
        sid = str(site.site_id)
        rows.append(_bundle_row("single", site.zone, target_mw, [site], {sid: 0.0}, radius_km))
        seen.add((sid,))

    # Greedy multisite examples use only 50-300 MW members; >=500 MW sites remain singles.
    small = x[x._mw.le(300)].copy()
    for _, anchor in small.sort_values(["_mw", "site_id"], ascending=[False, True]).iterrows():
        cand = small[small.zone.eq(anchor.zone)].copy()
        cand["_dist"] = [haversine_km(anchor.lat, anchor.lon, r.lat, r.lon) for _, r in cand.iterrows()]
        cand = cand[cand._dist.le(radius_km)].sort_values(["_mw", "site_id"], ascending=[False, True])
        # Anchor must be a selected member. It is considered first to make this invariant explicit.
        anchor_row = cand[cand.site_id.eq(anchor.site_id)]
        cand = pd.concat([anchor_row, cand[~cand.site_id.eq(anchor.site_id)]])
        chosen, total = [], 0.0
        used_physical = set()
        for _, member in cand.iterrows():
            physical = str(member["_physical"])
            if physical and physical in used_physical:
                continue
            chosen.append(member)
            total += float(member["_mw"])
            if physical:
                used_physical.add(physical)
            if total >= target_mw:
                break
        if total < target_mw or len(chosen) < 2:
            continue
        ids = tuple(sorted(str(m.site_id) for m in chosen))
        if ids in seen:
            continue
        seen.add(ids)
        distances = {str(m.site_id): float(m["_dist"]) for _, m in cand.iterrows() if str(m.site_id) in ids}
        rows.append(_bundle_row("multisite", anchor.zone, target_mw, chosen, distances, radius_km, anchor=anchor))
    rows.sort(key=lambda r: (r["kind"], r["zone"], r["n_sites"], r["site_ids"]))
    return pd.DataFrame(rows, columns=columns)


def _bundle_row(kind, zone, target, members, distances, radius, anchor=None):
    if anchor is None:
        anchor = members[0]
    ids = [str(m.site_id) for m in members]
    grades = "".join(sorted(str(m.get("confidence", "")) for m in members))
    status = lambda m: str(m.get("deal_status", "not_checked") or "not_checked")
    return {
        "kind": kind, "bundle": "Illustrative greedy search", "zone": str(zone), "target_mw": target,
        "total_mw": round(sum(float(m["_mw"]) for m in members), 3), "n_sites": len(members),
        "anchor_id": str(anchor.site_id), "anchor_name": str(anchor.get("name", "")),
        "anchor_state": str(anchor.get("state", "")), "radius_km": radius,
        "max_spread_km": round(max(distances.get(sid, 0.0) for sid in ids), 3), "grades": grades,
        "deal_statuses": "; ".join(f"{sid}:{status(m)}" for sid, m in sorted(zip(ids, members))),
        "illustrative": True, "site_ids": ";".join(ids),
        "sites": "; ".join(f"{m.get('name', '')} ({m.get('state', '')}, {float(m['_mw']):g} MW, {m.get('confidence', '')})" for m in members),
    }


def _input_revision(paths: list[pathlib.Path]) -> str:
    h = hashlib.sha256()
    for path in sorted(paths, key=lambda p: p.name):
        rel = path.name
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        h.update(f"{rel}\0{digest}\n".encode())
    return h.hexdigest()


def _build_revision() -> str:
    h = hashlib.sha256(CONTRACT_VERSION.encode())
    for path in [pathlib.Path(__file__)]:
        h.update(path.read_bytes())
    return h.hexdigest()


def _stats(d: pd.DataFrame, bundles: pd.DataFrame, input_rev: str, build_rev: str) -> dict:
    mw = pd.to_numeric(d.get("capacity_mw_best", pd.Series(index=d.index, dtype=float)), errors="coerce")
    basis = _text(d.get("capacity_basis", pd.Series("", index=d.index)))
    by_basis = []
    for value in sorted(set(basis[mw.notna() & basis.ne("")])):
        mask = mw.notna() & basis.eq(value)
        by_basis.append({"basis": value, "sites": int(mask.sum()), "mw": round(float(mw[mask].sum()), 3)})
    unclassified = int((mw.notna() & basis.eq("")).sum())
    retired = d.get("retired_eligible", pd.Series(False, index=d.index)).map(_as_bool)
    watch = d.get("watchlist_eligible", pd.Series(False, index=d.index)).map(_as_bool)
    physical = _text(d.get("physical_site_id", pd.Series("", index=d.index)))
    mapped = pd.to_numeric(d.get("lat", pd.Series(index=d.index, dtype=float)), errors="coerce").between(-90, 90) & pd.to_numeric(d.get("lon", pd.Series(index=d.index, dtype=float)), errors="coerce").between(-180, 180)
    def cohort(mask, value_col):
        v = pd.to_numeric(d.get(value_col, pd.Series(index=d.index, dtype=float)), errors="coerce")
        return {"sites": int(mask.sum()), "sites_with_mw": int((mask & v.notna()).sum()),
                "mw": round(float(v[mask & v.notna()].sum()), 3) if (mask & v.notna()).any() else None,
                "mw_unknown_sites": int((mask & v.isna()).sum())}
    return {
        "schema_version": CONTRACT_VERSION, "input_revision": input_rev, "build_revision": build_rev,
        "total_sites": int(len(d)), "sites_with_capacity_mw": int(mw.notna().sum()),
        "sites_with_unknown_capacity_mw": int(mw.isna().sum()), "mapped_sites": int(mapped.sum()),
        "unmapped_sites": int((~mapped).sum()), "capacity_by_basis": by_basis,
        "capacity_sites_with_unknown_basis": unclassified,
        "retired_candidates": cohort(retired, "retired_mw"),
        "watchlist_candidates": cohort(watch, "retiring_mw_2026_2030"),
        "verified_load_service": cohort(pd.Series(True, index=d.index), "verified_load_mw"),
        "confirmed_physical_site_count": int(physical[physical.ne("")].nunique()),
        "nearby_operating_or_planned_conflict_sites": int(pd.to_numeric(d.get("nearby_other_eia_count", pd.Series(0, index=d.index)), errors="coerce").fillna(0).gt(0).sum()),
        "bundle_examples": {"single_count": int((bundles.kind == "single").sum()) if len(bundles) else 0,
                            "multisite_count": int((bundles.kind == "multisite").sum()) if len(bundles) else 0,
                            "illustrative_only": True, "available_power_claim": False},
        "by_asset_type": aggregate(d.assign(asset_type=_text(d.get("asset_type", pd.Series("", index=d.index))).replace("", "Unmapped")), ["asset_type"]).to_dict("records"),
        "by_state": aggregate(d.assign(state=_text(d.get("state", pd.Series("", index=d.index))).replace("", "Unmapped")), ["state"]).to_dict("records"),
        "by_iso": aggregate(d.assign(iso_rto=_text(d.get("iso_rto", pd.Series("", index=d.index))).replace("", "Unmapped")), ["iso_rto"]).to_dict("records"),
        "by_zone": aggregate(d.assign(zone=_zone_column(d)), ["zone"]).to_dict("records"),
        "by_confidence": aggregate(d.assign(confidence=_text(d.get("confidence", pd.Series("", index=d.index))).replace("", "Unmapped")), ["confidence"]).to_dict("records"),
        "by_status": aggregate(d.assign(status=_text(d.get("status", pd.Series("", index=d.index))).replace("", "Unmapped")), ["status"]).to_dict("records"),
    }


def build(processed=PROCESSED, summary=SUMMARY):
    processed, summary = pathlib.Path(processed), pathlib.Path(summary)
    summary.mkdir(parents=True, exist_ok=True)
    # Clear only prior stage-20 products, so a failed/incomplete rerun cannot
    # leave an older table beside freshly computed outputs.
    for path in summary.iterdir():
        if path.is_file() and (path.name in GENERATED_SUMMARY_FILES or (path.name.startswith("by_") and path.suffix == ".csv")):
            path.unlink()
    sites_path = processed / "sites.csv"
    if not sites_path.exists():
        raise FileNotFoundError(f"Missing stage 10 input: {sites_path}")
    d = read_sites(sites_path)
    if "capacity_basis" not in d:
        d["capacity_basis"] = ""
    d["zone"] = _zone_column(d)
    candidates = d.copy()
    retired_flag = candidates.get("retired_eligible", pd.Series(False, index=d.index)).map(_as_bool)
    watch_flag = candidates.get("watchlist_eligible", pd.Series(False, index=d.index)).map(_as_bool)
    retired_measure = pd.to_numeric(candidates.get("retired_mw", pd.Series(index=d.index, dtype=float)), errors="coerce")
    watch_measure = pd.to_numeric(candidates.get("retiring_mw_2026_2030", pd.Series(index=d.index, dtype=float)), errors="coerce")
    retired_csv = candidates[retired_flag & retired_measure.ge(100)].copy()
    retired_csv["candidate_type"] = "retired"
    retired_csv["candidate_mw"] = retired_measure.loc[retired_csv.index]
    watch_csv = candidates[watch_flag & watch_measure.ge(100)].copy()
    watch_csv["candidate_type"] = "watchlist"
    watch_csv["candidate_mw"] = watch_measure.loc[watch_csv.index]
    for cohort in (retired_csv, watch_csv):
        cohort["planned_retirement_year"] = _text(cohort.get("planned_retirement_year", pd.Series("", index=cohort.index)))
        cohort["planned_retirement_last_year"] = _text(cohort.get("planned_retirement_last_year", pd.Series("", index=cohort.index)))
        cohort["last_unit_retirement_year"] = _text(cohort.get("last_unit_retirement_year", pd.Series("", index=cohort.index)))
    retired_csv = retired_csv.sort_values(["confidence", "candidate_mw", "site_id"], ascending=[True, False, True], kind="mergesort")
    watch_csv = watch_csv.sort_values(["confidence", "candidate_mw", "site_id"], ascending=[True, False, True], kind="mergesort")
    # Match the browser's one-row-per-site combined view. Keep the two MW measures
    # separate; an overlapping record has no single candidate_mw value.
    candidate_ids = retired_csv.index.union(watch_csv.index)
    candidates = candidates.loc[candidate_ids].copy()
    candidates["retired_candidate_eligible"] = candidates.index.isin(retired_csv.index)
    candidates["watchlist_candidate_eligible"] = candidates.index.isin(watch_csv.index)
    both = candidates.retired_candidate_eligible & candidates.watchlist_candidate_eligible
    candidates["candidate_type"] = np.where(both, "both", np.where(candidates.retired_candidate_eligible, "retired", "watchlist"))
    candidates["candidate_mw"] = np.nan
    candidates.loc[candidates.retired_candidate_eligible & ~both, "candidate_mw"] = retired_measure
    candidates.loc[candidates.watchlist_candidate_eligible & ~both, "candidate_mw"] = watch_measure
    candidates["planned_retirement_year"] = _text(candidates.get("planned_retirement_year", pd.Series("", index=candidates.index)))
    candidates["planned_retirement_last_year"] = _text(candidates.get("planned_retirement_last_year", pd.Series("", index=candidates.index)))
    candidates["last_unit_retirement_year"] = _text(candidates.get("last_unit_retirement_year", pd.Series("", index=candidates.index)))
    candidates = candidates.sort_values(["candidate_type", "confidence", "candidate_mw", "site_id"], ascending=[True, True, False, True], kind="mergesort")
    _write_csv(retired_csv, summary / "retired_candidates_100mw.csv")
    _write_csv(watch_csv, summary / "watchlist_100mw.csv")
    _write_csv(candidates, summary / "top_candidates_100mw.csv")

    # Every geography key is retained; missing keys are explicit Unmapped rows.
    for col in ["asset_type", "state", "iso_rto", "confidence", "status"]:
        part = d.copy()
        part[col] = _text(part.get(col, pd.Series("", index=d.index))).replace("", "Unmapped")
        _write_csv(aggregate(part, [col]), summary / f"by_{col}.csv")
    part = d.copy()
    part["iso_rto"] = _text(part.get("iso_rto", pd.Series("", index=d.index))).replace("", "Unmapped")
    part["asset_type"] = _text(part.get("asset_type", pd.Series("", index=d.index))).replace("", "Unmapped")
    _write_csv(aggregate(part, ["iso_rto", "asset_type"]), summary / "by_iso_asset_type.csv")
    zone = aggregate(d.assign(zone=_zone_column(d)), ["zone"])
    _write_csv(zone, summary / "zone_totals_all.csv")
    full = d[d.get("status", pd.Series("", index=d.index)).eq("retired_full")].copy()
    full = full[full.get("repower_signal", pd.Series(pd.NA, index=full.index)).map(_nullable_bool).eq(False)]
    full["retired_mw"] = pd.to_numeric(full.get("retired_mw", pd.Series(index=full.index, dtype=float)), errors="coerce")
    _write_csv(aggregate(full.assign(zone=_zone_column(full)), ["zone"]), summary / "zone_totals_retired_full.csv")

    bundles = bundle_candidates(d)
    _write_csv(bundles, summary / "bundles_500mw.csv")
    _write_csv(bundles[bundles.kind.eq("single")], summary / "bundles_singles_500mw.csv")
    _write_csv(bundles[bundles.kind.eq("multisite")], summary / "bundles_multisite_500mw.csv")
    provenance = processed / "provenance.csv"
    input_rev = _input_revision([sites_path] + ([provenance] if provenance.exists() else []))
    build_rev = _build_revision()
    stats = _stats(d, bundles, input_rev, build_rev)
    stats_path = summary / "stats.json"
    stats_path.write_text(json.dumps(stats, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    _write_artifact_manifest(summary, input_rev, build_rev)
    print(json.dumps({k: stats[k] for k in ("total_sites", "sites_with_capacity_mw", "mapped_sites", "unmapped_sites", "input_revision", "build_revision")}, indent=2))
    return stats


if __name__ == "__main__":
    build()

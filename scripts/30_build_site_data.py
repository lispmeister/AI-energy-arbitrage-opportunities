"""Build deterministic static-site JSON and synchronized downloadable copies."""
from __future__ import annotations

import hashlib
import json
import math
import pathlib
import shutil
import sys

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data/processed"
SUMMARY = PROCESSED / "summary"
OUT = ROOT / "site/data"
CONTRACT_VERSION = "site-data-v2"


def _read_sites(path):
    string_cols = ["site_id", "eia_plant_id", "ghgrp_id", "frs_id", "physical_site_id", "built_year",
                   "closure_year", "planned_retirement_year", "planned_retirement_last_year", "last_unit_retirement_year"]
    d = pd.read_csv(path, dtype={c: "string" for c in string_cols}, keep_default_na=False)
    if d.site_id.eq("").any() or d.site_id.duplicated().any():
        raise ValueError("sites.csv must contain unique, nonblank site_id values")
    return d


def _input_revision(sites_path, provenance_path):
    h = hashlib.sha256()
    for path in sorted([sites_path, provenance_path], key=lambda p: p.name):
        if not path.exists():
            if path.name == "provenance.csv":
                continue
            raise FileNotFoundError(path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        h.update(f"{path.name}\0{digest}\n".encode())
    return h.hexdigest()


def _build_revision():
    h = hashlib.sha256(CONTRACT_VERSION.encode())
    for filename in ("20_summarize.py", "30_build_site_data.py"):
        path = ROOT / "scripts" / filename
        h.update(filename.encode() + b"\0" + path.read_bytes())
    return h.hexdigest()


def _summary_build_revision():
    h = hashlib.sha256(b"summary-v2")
    path = ROOT / "scripts" / "20_summarize.py"
    h.update(path.read_bytes())
    return h.hexdigest()


def _validate_summary_manifest(summary: pathlib.Path, expected_input: str) -> None:
    manifest_path = summary / "artifact_manifest.json"
    if not manifest_path.is_file():
        raise ValueError("Summary artifact manifest is missing; rerun 20_summarize.py")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("input_revision") != expected_input:
        raise ValueError("Summary is stale: artifact manifest input does not match sites/provenance")
    if manifest.get("build_revision") != _summary_build_revision():
        raise ValueError("Summary artifacts are stale: summary manifest builder revision does not match; rerun 20_summarize.py")
    expected_files = manifest.get("files")
    if not isinstance(expected_files, dict) or not expected_files:
        raise ValueError("Summary artifact manifest has no file hashes; rerun 20_summarize.py")
    actual_files = {p.name for p in summary.iterdir() if p.is_file() and p.name != manifest_path.name}
    if actual_files != set(expected_files):
        raise ValueError("Summary artifact set is incomplete or contains stale files; rerun 20_summarize.py")
    for name, digest in expected_files.items():
        path = summary / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Summary artifact is stale or modified: {name}; rerun 20_summarize.py")


def _clean(value):
    if value is None or value is pd.NA:
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, str):
        return value if value.strip() else None
    if isinstance(value, (bool, int, float)):
        return value
    return str(value)


def _json_write(path, data, compact=False):
    path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=not compact, separators=(",", ":") if compact else None,
                               indent=None if compact else 2, allow_nan=False) + "\n", encoding="utf-8")


KEYS = {
    "id": ("site_id", None), "n": ("name", None), "t": ("asset_type", None), "s": ("status", None), "g": ("confidence", None),
    "mc": ("mw_confidence", None), "mw": ("capacity_mw_best", 1), "mb": ("capacity_basis", None),
    "la": ("lat", 4), "lo": ("lon", 4), "st": ("state", None), "co": ("county", None), "iso": ("iso_rto", None),
    "ba": ("ba_code", None), "op": ("operator", None), "ow": ("owner_current", None),
    "by": ("built_year", None), "cy": ("closure_year", None), "pr": ("planned_retirement_year", None),
    "prly": ("planned_retirement_last_year", None), "ltry": ("last_unit_retirement_year", None),
    "rmw": ("retired_mw", 1), "omw": ("operating_mw_remaining", 1), "tmw": ("retiring_mw_2026_2030", 1),
    "nmw": ("planned_new_mw_same_plant", 1), "lmw": ("verified_load_mw", 1), "rp": ("repower_signal", None),
    "re": ("retired_eligible", None), "we": ("watchlist_eligible", None), "psi": ("physical_site_id", None),
    "noe": ("nearby_other_eia_ids", None), "noc": ("nearby_other_eia_count", 0), "nei": ("nearest_other_eia_id", None),
    "ned": ("nearest_other_eia_distance_m", 1), "nes": ("nearby_other_eia_statuses", None),
    "kv": ("grid_voltage_kv_eia", 0), "sk": ("nearest_sub_km", 3), "sn": ("nearest_sub_name", None), "skv": ("max_sub_kv_5km", 0),
    "lk": ("nearest_line_km", 3), "lkv": ("max_line_kv_2km", 0), "gc": ("grid_corroborated", None),
    "cf": ("capacity_factor_2025", 3), "cfp": ("cf_percentile_in_iso", 2), "ghg": ("peak_ghg_tco2e", 0), "gy": ("ghgrp_last_year", None),
    "ds": ("deal_status", None), "du": ("deal_source_url", None), "dt": ("deal_source_title", None),
    "dr": ("deal_reviewed_utc", None), "dn": ("deal_notes", None),
    "sc": ("site_control_status", None), "ut": ("utility_territory", None),
    "ls": ("load_service_status", None), "rv": ("redevelopment_evidenced", None),
    "pp": ("needs_paper_check", None), "why": ("confidence_reason", None),
    "bp": ("ba_is_proxy", None), "gcv": ("geo_coordinates_valid", None), "bpc": ("ba_proxy_code", None),
    "bpd": ("ba_proxy_donor_site_id", None), "bpk": ("ba_proxy_distance_km", 3), "bpo": ("ba_proxy_outcome", None),
    "nlk": ("nearest_line_km", None), "nlf": ("nearest_line_feature_id", None), "nls": ("nearest_line_status", None),
    "nld": ("nearest_line_source_date", None), "nlv": ("nearest_line_voltage_kv", None), "nlva": ("nearest_line_voltage_ambiguous", None),
    "nlf2": ("line_feature_ids_2km", None), "nlf5": ("line_feature_ids_5km", None),
    "nsk": ("nearest_sub_km", None), "nsi": ("nearest_sub_feature_id", None), "nsn": ("nearest_sub_name", None),
    "nsm": ("nearest_sub_max_kv", None), "nsva": ("nearest_sub_voltage_ambiguous", None), "nsf5": ("substation_feature_ids_5km", None),
}


def _sources_and_sites(d, provenance):
    if not provenance.exists():
        raise FileNotFoundError(f"Missing per-field provenance: {provenance}")
    p = pd.read_csv(provenance, dtype={"site_id": "string", "field": "string", "value": "string", "source": "string"}, keep_default_na=False)
    required = {"site_id", "field", "value", "source", "source_file", "retrieved", "confidence"}
    missing = required - set(p.columns)
    if missing:
        raise ValueError(f"provenance.csv missing fields: {sorted(missing)}")
    if p[["site_id", "field"]].duplicated().any():
        raise ValueError("provenance.csv has duplicate (site_id, field) rows")
    unknown_ids = set(p.site_id) - set(d.site_id)
    if unknown_ids:
        raise ValueError(f"provenance.csv contains unknown site IDs: {sorted(unknown_ids)[:3]}")
    unknown_fields = set(p.field) - set(d.columns)
    if unknown_fields:
        raise ValueError(f"provenance.csv contains unknown fields: {sorted(unknown_fields)[:3]}")
    by_id = d.set_index("site_id")
    for item in p.itertuples(index=False):
        # The primary key is already the lookup index, so validate its provenance
        # directly instead of looking for a non-key value column on that index.
        value = item.site_id if item.field == "site_id" else by_id.at[item.site_id, item.field]
        if str(item.value) != str(value):
            raise ValueError(f"provenance value does not exactly match sites.csv for {(item.site_id, item.field)}")
    sources = sorted({str(s).strip() for s in p.source if str(s).strip()})
    source_idx = {source: i for i, source in enumerate(sources)}
    site_sources = p.groupby("site_id", sort=True).source.apply(
        lambda vals: sorted({source_idx[str(v).strip()] for v in vals if str(v).strip() in source_idx})
    ).to_dict()
    rows = []
    for _, row in d.sort_values("site_id", kind="mergesort").iterrows():
        obj = {}
        for key, (column, ndigits) in KEYS.items():
            if column not in d:
                continue
            value = _clean(row[column])
            if value is None:
                continue
            if ndigits is not None and isinstance(value, (int, float)):
                value = round(value, ndigits) if ndigits else int(value)
            if isinstance(value, bool) and value is False and key in {"rp", "pp", "bp", "gc", "re", "we", "nlva", "nsva"}:
                continue
            obj[key] = value
        # A site without valid coordinates remains in the table/export, with no marker coordinates.
        try:
            lat, lon = float(row.get("lat", "")), float(row.get("lon", ""))
            if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError
        except (ValueError, TypeError):
            obj["la"] = None
            obj["lo"] = None
            obj["pin_reason"] = "Coordinates missing or outside valid latitude/longitude range"
        obj["src"] = site_sources.get(row.site_id, [])
        rows.append(obj)
    return sources, rows, p


def _provenance_coverage(d, p):
    """Report structural per-field provenance coverage; this does not certify source accuracy."""
    keys = set(zip(p.site_id.astype(str), p.field.astype(str)))
    nonblank = 0
    covered = 0
    for _, row in d.iterrows():
        sid = str(row.site_id)
        for field in d.columns:
            if field == "site_id":
                continue
            value = row[field]
            if value is None or value is pd.NA:
                continue
            if isinstance(value, float) and not math.isfinite(value):
                continue
            if not str(value).strip():
                continue
            nonblank += 1
            covered += (sid, str(field)) in keys
    evidence_cols = ["value", "source", "source_file", "retrieved", "confidence"]
    present = p[evidence_cols].apply(lambda col: col.astype("string").fillna("").str.strip().str.lower().ne("") &
                                     ~col.astype("string").fillna("").str.strip().str.lower().isin({"nan", "none", "null", "<na>"}))
    complete = present.all(axis=1)
    return {"nonblank_site_values": nonblank, "values_with_field_provenance": int(covered),
            "values_without_field_provenance": int(nonblank - covered),
            "complete_evidence_rows": int(complete.sum()), "incomplete_evidence_rows": int((~complete).sum())}


def _bundles(csv_path, d):
    columns = ["kind", "bundle", "zone", "target_mw", "total_mw", "n_sites", "anchor_id", "anchor_name", "anchor_state",
               "radius_km", "max_spread_km", "grades", "deal_statuses", "illustrative", "site_ids", "sites"]
    b = pd.read_csv(csv_path, dtype={"site_ids": "string", "anchor_id": "string"}, keep_default_na=False) if csv_path.exists() else pd.DataFrame(columns=columns)
    if list(b.columns) != columns:
        raise ValueError(f"{csv_path.name} schema mismatch; expected {columns}")
    byid = d.set_index("site_id", drop=False)
    aliases = {"BA:FPC": "Duke Energy Florida (BA FPC, non-RTO)"}
    result = []
    for _, row in b.sort_values(["kind", "zone", "site_ids"], kind="mergesort").iterrows():
        ids = [sid for sid in row.site_ids.split(";") if sid]
        if not ids:
            raise ValueError("Bundle contains no member IDs")
        if row.anchor_id not in ids:
            raise ValueError(f"Bundle anchor {row.anchor_id} is not a member")
        if len(set(ids)) != len(ids):
            raise ValueError("Bundle contains duplicate site IDs")
        members = []
        for sid in ids:
            if sid not in byid.index:
                raise ValueError(f"Bundle references unknown site ID {sid}")
            m = byid.loc[sid]
            members.append({"id": sid, "n": _clean(m.get("name")), "st": _clean(m.get("state")),
                            "mw": _number(m, "retired_mw"), "g": _clean(m.get("confidence")),
                            "la": _coord(m.get("lat"), -90, 90), "lo": _coord(m.get("lon"), -180, 180),
                            "deal_status": _clean(m.get("deal_status")) or "not_checked",
                            "site_control_status": _clean(m.get("site_control_status")),
                            "utility_territory": _clean(m.get("utility_territory")),
                            "load_service_status": _clean(m.get("load_service_status")),
                            "verified_load_mw": _number(m, "verified_load_mw", default=None),
                            "redevelopment_evidenced": _clean(m.get("redevelopment_evidenced")),
                            "deal_source_title": _clean(m.get("deal_source_title")),
                            "deal_reviewed_utc": _clean(m.get("deal_reviewed_utc")),
                            "deal_notes": _clean(m.get("deal_notes")),
                            "deal_source_url": _clean(m.get("deal_source_url"))})
        result.append({"zone": aliases.get(str(row.zone), str(row.zone)), "mw": _number(row, "total_mw"),
                       "spread_km": _number(row, "max_spread_km"), "grades": str(row.grades), "members": members,
                       "kind": str(row.kind), "anchor_id": str(row.anchor_id), "radius_km": _number(row, "radius_km"),
                       "illustrative": True, "available_power_claim": False})
    return result


def _coord(value, minimum, maximum):
    try:
        v = float(value)
    except (ValueError, TypeError):
        return None
    return round(v, 4) if math.isfinite(v) and minimum <= v <= maximum else None


def build(processed=PROCESSED, summary=SUMMARY, out=OUT):
    processed, summary, out = pathlib.Path(processed), pathlib.Path(summary), pathlib.Path(out)
    sites_path, provenance_path = processed / "sites.csv", processed / "provenance.csv"
    stats_path, bundle_path = summary / "stats.json", summary / "bundles_500mw.csv"
    for path in [sites_path, provenance_path, stats_path, bundle_path]:
        if not path.exists():
            raise FileNotFoundError(f"Required current stage input missing: {path}")
    snapshot_path = processed / "stage10_snapshot.json"
    stage10_snapshot = json.loads(snapshot_path.read_text(encoding="utf-8")) if snapshot_path.exists() else {}
    stage10_revision = stage10_snapshot.get("snapshot_revision")
    d = _read_sites(sites_path)
    stats = json.loads(stats_path.read_text(encoding="utf-8"), parse_constant=lambda x: (_ for _ in ()).throw(ValueError(f"Invalid JSON constant {x}")))
    current_input = _input_revision(sites_path, provenance_path)
    _validate_summary_manifest(summary, current_input)
    if stats.get("input_revision") != current_input:
        raise ValueError("Summary is stale: sites.csv/provenance.csv do not match summary input_revision; rerun 20_summarize.py")
    if stats.get("build_revision") != _summary_build_revision():
        raise ValueError("Summary is stale: summary builder revision does not match; rerun 20_summarize.py")
    if stats.get("total_sites") != len(d):
        raise ValueError("Summary is stale: total site count does not match sites.csv")
    sources, rows, prov = _sources_and_sites(d, provenance_path)
    provenance_coverage = _provenance_coverage(d, prov)
    if provenance_coverage["values_without_field_provenance"] or provenance_coverage["incomplete_evidence_rows"]:
        raise ValueError(
            "Provenance validation failed: every nonblank site value must have a unique field row with value, "
            "source, source_file, retrieval date, and confidence; "
            f"{provenance_coverage['values_without_field_provenance']} values lack rows and "
            f"{provenance_coverage['incomplete_evidence_rows']} rows have incomplete evidence"
        )
    bundles = _bundles(bundle_path, d)
    out.mkdir(parents=True, exist_ok=True)
    _json_write(out / "sites.json", {"sources": sources, "sites": rows}, compact=True)
    _json_write(out / "bundles.json", bundles, compact=True)

    retr = sorted({str(v).strip() for v in prov.get("retrieved", []) if str(v).strip()})
    meta = {
        "schema_version": CONTRACT_VERSION, "input_revision": current_input, "build_revision": _build_revision(),
        "data_retrieved": max(retr) if retr else None,
        "repo": "https://github.com/lispmeister/AI-energy-arbitrage-opportunities",
        "total_sites": len(d), "sites_with_mw": stats.get("sites_with_capacity_mw", 0),
        "mapped_sites": stats.get("mapped_sites", 0), "unmapped_sites": stats.get("unmapped_sites", len(d)),
        # Compatibility names retained for the existing compact frontend while clearly basis-qualified fields are added.
        "firm_sites": stats.get("retired_candidates", {}).get("sites", 0),
        "firm_mw": stats.get("retired_candidates", {}).get("mw"),
        "singles_ge_500": sum(1 for b in bundles if b["kind"] == "single" and b["mw"] >= 500),
        "singles_ge_100": stats.get("retired_candidates", {}).get("sites", 0),
        "capacity_by_basis": stats.get("capacity_by_basis", []),
        "retired_candidates": stats.get("retired_candidates", {}),
        "watchlist_candidates": stats.get("watchlist_candidates", {}),
        "verified_load_service": stats.get("verified_load_service", {}),
        "confirmed_physical_site_count": stats.get("confirmed_physical_site_count", 0),
        "provenance_coverage": provenance_coverage,
        "bundle_examples": stats.get("bundle_examples", {"illustrative_only": True, "available_power_claim": False}),
    }
    if stage10_revision:
        meta["stage10_snapshot_revision"] = stage10_revision
    _json_write(out / "meta.json", meta)

    copy_names = ["sites.csv", "sites.geojson", "provenance.csv"]
    copy_names += ["top_candidates_100mw.csv", "retired_candidates_100mw.csv", "watchlist_100mw.csv", "bundles_500mw.csv",
                   "bundles_singles_500mw.csv", "bundles_multisite_500mw.csv"]
    copy_names += sorted(p.name for p in summary.glob("by_*.csv")) + ["zone_totals_all.csv", "zone_totals_retired_full.csv", "stats.json"]
    for name in copy_names:
        src = (processed / name) if name in {"sites.csv", "sites.geojson", "provenance.csv"} else (summary / name)
        if not src.exists():
            raise FileNotFoundError(f"Missing generated source artifact: {src}")
        shutil.copyfile(src, out / name)
        src_hash = hashlib.sha256(src.read_bytes()).hexdigest()
        out_hash = hashlib.sha256((out / name).read_bytes()).hexdigest()
        if src_hash != out_hash:
            raise IOError(f"Copied artifact failed SHA-256 verification: {name}")
    # Byte-for-byte copy verification and a deterministic manifest prevent mixed snapshots.
    manifest = {name: hashlib.sha256((out / name).read_bytes()).hexdigest() for name in sorted(copy_names)}
    artifact_manifest = {"input_revision": current_input, "build_revision": _build_revision(), "files": manifest}
    if stage10_revision:
        artifact_manifest["stage10_snapshot_revision"] = stage10_revision
    _json_write(out / "artifact_manifest.json", artifact_manifest)
    size = sum(p.stat().st_size for p in out.iterdir() if p.is_file())
    print(f"site/data: {len(rows)} sites, {len(bundles)} illustrative bundles, {size / 1e6:.2f} MB; input {current_input[:12]}")
    return meta


def _number(row, field, default=0.0):
    try:
        v = row[field] if isinstance(row, (pd.Series, dict)) else row
        return float(v) if pd.notna(v) and v != "" else default
    except (ValueError, TypeError, KeyError):
        return default


if __name__ == "__main__":
    build()

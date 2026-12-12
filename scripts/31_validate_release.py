"""Validate committed summaries and Pages files from the committed stage-10 snapshot.

This check is deliberately offline: it never invokes download stages or reads raw
downloads. A temporary copy of the committed site table and provenance is passed
through stages 20 and 30, then compared byte-for-byte with the checked-in outputs.
"""
from __future__ import annotations

import argparse
import csv
from datetime import date
import html.parser
import hashlib
import json
import math
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data/processed"
SUMMARY = PROCESSED / "summary"
SITE_DATA = ROOT / "site/data"
STATE_OUTLINES = "us-states.geojson"


def fail(message: str) -> None:
    raise ValueError(message)


def _label(path: pathlib.Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def _validate_csv(path: pathlib.Path) -> None:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        rows = csv.reader(stream)
        try:
            header = next(rows)
        except StopIteration:
            fail(f"Empty CSV: {_label(path)}")
        if not header or any(not name for name in header):
            fail(f"CSV has empty header: {_label(path)}")
        if len(set(header)) != len(header):
            fail(f"CSV has duplicate headers: {_label(path)}")
        for line, row in enumerate(rows, start=2):
            if len(row) != len(header):
                fail(f"CSV row width differs at {_label(path)}:{line}")


def _walk_numbers(value, context: str) -> None:
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            fail(f"Non-finite GeoJSON coordinate in {context}")
        return
    if isinstance(value, list):
        for child in value:
            _walk_numbers(child, context)
        return
    fail(f"Invalid GeoJSON coordinate value in {context}: {value!r}")


def _validate_geojson(path: pathlib.Path) -> None:
    rel = _label(path)
    try:
        document = json.loads(path.read_text(encoding="utf-8"), parse_constant=lambda value: fail(f"Invalid JSON constant {value} in {rel}"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        fail(f"Invalid GeoJSON {rel}: {exc}")
    if document.get("type") != "FeatureCollection" or not isinstance(document.get("features"), list):
        fail(f"GeoJSON must be a FeatureCollection: {rel}")
    ids = []
    for index, feature in enumerate(document["features"]):
        if feature.get("type") != "Feature" or not isinstance(feature.get("properties"), dict):
            fail(f"Invalid GeoJSON feature {index} in {rel}")
        geometry = feature.get("geometry")
        if geometry is not None:
            if geometry.get("type") not in {"Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon", "GeometryCollection"}:
                fail(f"Invalid geometry type in {rel}, feature {index}")
            if "coordinates" in geometry:
                _walk_numbers(geometry["coordinates"], f"{rel} feature {index}")
        props = feature["properties"]
        if "site_id" in props:
            if not str(props["site_id"]).strip():
                fail(f"Blank site_id in {rel}, feature {index}")
            ids.append(str(props["site_id"]))
        if geometry and geometry.get("type") == "Point":
            coordinates = geometry.get("coordinates")
            if not isinstance(coordinates, list) or len(coordinates) < 2:
                fail(f"Malformed point in {rel}, feature {index}")
            lon, lat = coordinates[:2]
            if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                fail(f"Out-of-range point in {rel}, feature {index}")
    if ids and len(ids) != len(set(ids)):
        fail(f"Duplicate site IDs in {rel}")


def _validate_published_files() -> None:
    for folder in (PROCESSED, SITE_DATA):
        for path in sorted(folder.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix.lower() == ".csv":
                _validate_csv(path)
            elif path.suffix.lower() == ".geojson":
                _validate_geojson(path)


def _validate_site_references() -> None:
    class References(html.parser.HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.paths = []

        def handle_starttag(self, tag, attrs):
            for name, value in attrs:
                if name in {"href", "src"} and value:
                    self.paths.append(value)

    site_root = ROOT / "site"
    parser = References()
    parser.feed((site_root / "index.html").read_text(encoding="utf-8"))
    parser.close()
    for reference in parser.paths:
        parts = urlsplit(reference)
        if parts.scheme or parts.netloc or not parts.path:
            continue
        target = (site_root / parts.path.lstrip("/")).resolve()
        if site_root.resolve() not in target.parents and target != site_root.resolve():
            fail(f"Site reference escapes site/: {reference}")
        if not target.is_file():
            fail(f"Broken local site reference in index.html: {reference}")
    css = (site_root / "assets/style.css").read_text(encoding="utf-8")
    for reference in re.findall(r"url\(\s*['\"]?([^)'\"]+)", css):
        parts = urlsplit(reference.strip())
        if parts.scheme or parts.netloc or not parts.path:
            continue
        target = (site_root / "assets" / parts.path).resolve()
        if site_root.resolve() not in target.parents or not target.is_file():
            fail(f"Broken local CSS asset reference: {reference}")


def _validate_site_point_crosswalk() -> None:
    with (PROCESSED / "sites.csv").open(newline="", encoding="utf-8-sig") as stream:
        sites = {row["site_id"]: row for row in csv.DictReader(stream)}
    document = json.loads((PROCESSED / "sites.geojson").read_text(encoding="utf-8"))
    features = {str(feature["properties"].get("site_id", "")): feature for feature in document["features"]}
    if set(features) != set(sites):
        fail("sites.geojson site IDs do not reconcile exactly with sites.csv")
    for site_id, feature in features.items():
        point = feature.get("geometry")
        row = sites[site_id]
        try:
            lat, lon = float(row["lat"]), float(row["lon"])
            valid = math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180
        except (ValueError, KeyError):
            valid = False
        if valid:
            if not point or point.get("type") != "Point" or point.get("coordinates") != [lon, lat]:
                fail(f"sites.geojson point does not match sites.csv for {site_id}")
        elif point is not None:
            fail(f"sites.geojson must retain an unlocated site as null geometry: {site_id}")


def _validate_outline_record() -> None:
    outline = SITE_DATA / STATE_OUTLINES
    docs = (ROOT / "docs/state-outlines.md").read_text(encoding="utf-8")
    digest_match = re.search(r"SHA-256 `([0-9a-f]{64})`", docs)
    size_match = re.search(r"(\d[\d,]*) bytes with SHA-256", docs)
    if not digest_match or not size_match:
        fail("docs/state-outlines.md must record output byte count and SHA-256")
    digest = hashlib.sha256(outline.read_bytes()).hexdigest()
    if int(size_match.group(1).replace(",", "")) != outline.stat().st_size or digest_match.group(1) != digest:
        fail("State outline artifact differs from its recorded byte count or SHA-256")


def _validate_exact_provenance() -> None:
    with (PROCESSED / "sites.csv").open(newline="", encoding="utf-8-sig") as stream:
        sites_rows = list(csv.DictReader(stream))
    with (PROCESSED / "provenance.csv").open(newline="", encoding="utf-8-sig") as stream:
        provenance_rows = list(csv.DictReader(stream))
    sites = {row["site_id"]: row for row in sites_rows}
    if len(sites) != len(sites_rows) or any(not key for key in sites):
        fail("sites.csv must contain unique, nonblank site IDs")
    required = {"site_id", "field", "value", "source", "source_file", "retrieved", "confidence"}
    if not provenance_rows or not required.issubset(provenance_rows[0]):
        fail("provenance.csv is missing rows or required columns")
    seen = set()
    for item in provenance_rows:
        key = (item["site_id"], item["field"])
        if key in seen:
            fail(f"Duplicate provenance key: {key}")
        seen.add(key)
        site = sites.get(item["site_id"])
        if site is None or item["field"] not in site:
            fail(f"Provenance references unknown site/field: {key}")
        if item["value"].strip() != site[item["field"]].strip():
            fail(f"Provenance value does not exactly match sites.csv for {key}")
        for field in ("value", "source", "source_file", "retrieved", "confidence"):
            if not item[field].strip() or item[field].strip().lower() in {"nan", "none", "null", "<na>"}:
                fail(f"Incomplete provenance evidence for {key}: {field}")
    missing = []
    for site_id, row in sites.items():
        for field, value in row.items():
            if field != "site_id" and value.strip() and (site_id, field) not in seen:
                missing.append((site_id, field))
    if missing:
        fail(f"Nonblank sites.csv values without provenance, first keys: {missing[:5]}")


def _run_stage_builds(stage: pathlib.Path) -> None:
    scripts = stage / "scripts"
    scripts.mkdir(parents=True)
    script_names = (
        "01_download_eia.py", "02_download_ghgrp.py", "03_download_hifld.py", "04_verify_lines.py",
        "10_build_sites.py", "20_summarize.py", "30_build_site_data.py", "common.py", "grid.py",
        "record_helpers.py", "revisions.py",
    )
    for name in script_names:
        shutil.copy2(ROOT / "scripts" / name, scripts / name)
    processed = stage / "data/processed"
    processed.mkdir(parents=True)
    (stage / "site").mkdir(parents=True)
    for name in ("sites.csv", "sites.geojson", "provenance.csv", "stage10_snapshot.json"):
        if not (PROCESSED / name).is_file():
            if name == "stage10_snapshot.json":
                continue
            raise FileNotFoundError(PROCESSED / name)
        shutil.copy2(PROCESSED / name, processed / name)
    shutil.copytree(ROOT / "data/curated", stage / "data/curated")
    (stage / "data/raw").mkdir(parents=True)
    shutil.copy2(ROOT / "data/raw/MANIFEST.csv", stage / "data/raw/MANIFEST.csv")
    for name in ("index.html",):
        shutil.copy2(ROOT / "site" / name, stage / "site" / name)
    shutil.copytree(ROOT / "site/assets", stage / "site/assets")
    shutil.copytree(ROOT / "site/vendor", stage / "site/vendor")
    # Stage 20 and 30 use script-relative paths, so the build is isolated from
    # checked-in outputs and cannot overwrite them.
    subprocess.run([sys.executable, str(scripts / "20_summarize.py")], cwd=stage, check=True)
    subprocess.run([sys.executable, str(scripts / "30_build_site_data.py")], cwd=stage, check=True)


def _compare_dirs(actual: pathlib.Path, expected: pathlib.Path, *, ignored: set[str] = frozenset()) -> None:
    actual_files = {p.relative_to(actual).as_posix() for p in actual.rglob("*") if p.is_file()} - ignored
    expected_files = {p.relative_to(expected).as_posix() for p in expected.rglob("*") if p.is_file()} - ignored
    if actual_files != expected_files:
        fail(f"File set mismatch for {expected.relative_to(ROOT)}; missing={sorted(actual_files - expected_files)[:10]}, extra={sorted(expected_files - actual_files)[:10]}")
    for rel in sorted(actual_files):
        if (actual / rel).read_bytes() != (expected / rel).read_bytes():
            fail(f"Stale or changed artifact: {expected.relative_to(ROOT) / rel}")


def _validate_summary_reconciliation(processed: pathlib.Path, summary: pathlib.Path) -> None:
    with (processed / "sites.csv").open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    total = len(rows)
    stats = json.loads((summary / "stats.json").read_text(encoding="utf-8"))
    if stats.get("total_sites") != total:
        fail("Summary total_sites does not reconcile to sites.csv")

    def number(row, field):
        value = row.get(field, "").strip()
        if not value:
            return None
        try:
            result = float(value)
        except ValueError:
            fail(f"Non-numeric summary input {field}={value!r}")
        if not math.isfinite(result):
            fail(f"Non-finite summary input {field}={value!r}")
        return result

    def check_cohort(label, mask, capacity_field, stats_key):
        values = [number(row, capacity_field) if include else None for row, include in zip(rows, mask)]
        known = [value for value in values if value is not None]
        actual = {"sites": sum(mask), "sites_with_mw": len(known),
                  "mw": round(sum(known), 3) if known else None,
                  "mw_unknown_sites": sum(mask) - len(known)}
        stated = stats.get(stats_key, {})
        if actual != {key: stated.get(key) for key in actual}:
            fail(f"{label} cohort does not reconcile: computed={actual}, stats={stated}")

    def flag(row, field):
        return row.get(field, "").strip().lower() in {"true", "1", "yes", "y"}

    check_cohort("retired", [flag(row, "retired_eligible") for row in rows], "retired_mw", "retired_candidates")
    check_cohort("watchlist", [flag(row, "watchlist_eligible") for row in rows], "retiring_mw_2026_2030", "watchlist_candidates")
    check_cohort("verified load service", [True] * total, "verified_load_mw", "verified_load_service")

    capacity = [number(row, "capacity_mw_best") for row in rows]
    basis = [row.get("capacity_basis", "").strip() for row in rows]
    known_basis = {}
    basis_mw = {}
    for value, key in zip(capacity, basis):
        if value is not None and key:
            known_basis[key] = known_basis.get(key, 0) + 1
            basis_mw[key] = basis_mw.get(key, 0.0) + value
    basis_sites = sum(known_basis.values())
    unknown_basis = sum(value is not None and not key for value, key in zip(capacity, basis))
    unknown_capacity = sum(value is None for value in capacity)
    if stats.get("sites_with_capacity_mw") != basis_sites + unknown_basis or stats.get("sites_with_unknown_capacity_mw") != unknown_capacity:
        fail("Capacity coverage and unknown-basis totals do not reconcile to sites.csv")
    if stats.get("capacity_sites_with_unknown_basis") != unknown_basis:
        fail("Known-capacity rows with unknown basis do not reconcile to sites.csv")
    stated_basis = stats.get("capacity_by_basis")
    actual_basis = [{"basis": key, "sites": known_basis[key], "mw": round(basis_mw[key], 3)} for key in sorted(known_basis)]
    if stated_basis != actual_basis:
        fail(f"Capacity totals by basis do not reconcile: computed={actual_basis}, stats={stated_basis}")
    for key in ("by_asset_type", "by_state", "by_iso", "by_zone", "by_confidence", "by_status"):
        groups = stats.get(key)
        if not isinstance(groups, list) or sum(int(group.get("sites", 0)) for group in groups) != total:
            fail(f"Summary stats cohort {key} does not partition all {total} sites")
    for name in ("by_asset_type.csv", "by_state.csv", "by_iso_rto.csv", "by_status.csv", "by_confidence.csv",
                 "by_iso_asset_type.csv", "zone_totals_all.csv"):
        with (summary / name).open(newline="", encoding="utf-8-sig") as stream:
            values = list(csv.DictReader(stream))
        if sum(int(row["sites"]) for row in values) != total:
            fail(f"Summary table {name} does not partition all {total} sites")

    eligible_full = [row for row in rows if row.get("status", "").strip() == "retired_full"
                     and row.get("repower_signal", "").strip().lower() in {"false", "0", "no"}]
    retired_values = [number(row, "retired_mw") for row in eligible_full]
    retired_known = [value for value in retired_values if value is not None]
    with (summary / "zone_totals_retired_full.csv").open(newline="", encoding="utf-8-sig") as stream:
        zone_rows = list(csv.DictReader(stream))
    zone_count = sum(int(row.get("sites", 0)) for row in zone_rows)
    zone_known = sum(int(row.get("retired_mw_known_sites", 0)) for row in zone_rows)
    zone_mw = sum(number(row, "mw__retired_nameplate") or 0 for row in zone_rows)
    if (zone_count, zone_known, round(zone_mw, 3)) != (len(eligible_full), len(retired_known), round(sum(retired_known), 3)):
        fail("Retired-full zone totals do not reconcile to eligible full-retirement records")


def _validate_bundle_deal_screens(processed: pathlib.Path, summary: pathlib.Path) -> None:
    """Every published example member must have a dated, linked deal review."""
    with (processed / "sites.csv").open(newline="", encoding="utf-8-sig") as stream:
        sites = {row["site_id"]: row for row in csv.DictReader(stream)}
    with (summary / "bundles_500mw.csv").open(newline="", encoding="utf-8-sig") as stream:
        bundles = list(csv.DictReader(stream))
    allowed = {"unresolved", "retired_confirmed"}
    for bundle in bundles:
        ids = [site_id for site_id in bundle.get("site_ids", "").split(";") if site_id]
        if not ids or len(ids) != len(set(ids)):
            fail("Bundle must have a nonempty, duplicate-free member ID list")
        for site_id in ids:
            site = sites.get(site_id)
            if site is None:
                fail(f"Bundle references unknown site ID: {site_id}")
            status = site.get("deal_status", "").strip().lower()
            if status not in allowed:
                fail(f"Bundle member lacks an allowed documented deal screen: {site_id} ({status or 'blank'})")
            reviewed = site.get("deal_reviewed_utc", "").strip()
            try:
                date.fromisoformat(reviewed[:10])
            except ValueError:
                fail(f"Bundle member has no parseable deal review date: {site_id}")
            source = urlsplit(site.get("deal_source_url", "").strip())
            if source.scheme not in {"http", "https"} or not source.netloc:
                fail(f"Bundle member has no usable deal review URL: {site_id}")


def validate_release(*, strict_sources: bool = True) -> None:
    _validate_published_files()
    _validate_site_references()
    _validate_site_point_crosswalk()
    _validate_outline_record()
    _validate_exact_provenance()
    if strict_sources:
        from revisions import validate_stage10_snapshot
        validate_stage10_snapshot(ROOT)
    with tempfile.TemporaryDirectory(prefix="energy-pages-validate-") as temporary:
        stage = pathlib.Path(temporary)
        _run_stage_builds(stage)
        _validate_summary_reconciliation(stage / "data/processed", stage / "data/processed/summary")
        _validate_bundle_deal_screens(stage / "data/processed", stage / "data/processed/summary")
        _compare_dirs(stage / "data/processed/summary", SUMMARY)
        # State outlines are a separate pinned source artifact, not produced by stage 30.
        _compare_dirs(stage / "site/data", SITE_DATA, ignored={STATE_OUTLINES})
    if strict_sources:
        print("Release validation passed: source and stage-10 revisions, provenance, schemas, full summaries, and site artifacts match.")
    else:
        print("Snapshot-only validation passed: provenance, schemas, full summaries, and site artifacts match the committed stage-10 snapshot.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("strict", "snapshot-only"), default="strict")
    args = parser.parse_args()
    try:
        validate_release(strict_sources=args.mode == "strict")
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Release validation failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

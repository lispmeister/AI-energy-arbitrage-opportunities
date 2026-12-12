"""Offline, deterministic comparison of a small evidence-backed reference sample."""
import argparse
import csv
import math
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def norm(value):
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()


def match_reference(ref, sites):
    names = {norm(ref["facility_name"])} | {norm(x) for x in ref["aliases"].split(";") if x.strip()}
    return [s for s in sites if norm(s.get("name")) in names]


def detected_closed(rows):
    """Use the pipeline's explicit full-retirement status as the detection result."""
    return any(s.get("status", "").lower() == "retired_full" for s in rows)


def distance_m(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, [float(a["lat"]), float(a["lon"]), float(b["lat"]), float(b["lon"])])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371000 * 2 * math.asin(math.sqrt(h))


def validate(reference_path=None, sites_path=None):
    reference_path = pathlib.Path(reference_path or ROOT / "data/reference/baseline_sites.csv")
    sites_path = pathlib.Path(sites_path or ROOT / "data/processed/sites.csv")
    refs, sites = rows(reference_path), rows(sites_path)
    matched = {r["reference_id"]: match_reference(r, sites) for r in refs}
    positives = [r for r in refs if r["expected_class"] == "closed_candidate"]
    negatives = [r for r in refs if r["expected_class"] == "negative_active"]
    tp = sum(detected_closed(matched[r["reference_id"]]) for r in positives)
    fn = len(positives) - tp
    fp = sum(detected_closed(matched[r["reference_id"]]) for r in negatives)
    precision_n = tp + fp
    matched_rows = [s for group in matched.values() for s in group]
    ids = [s.get("site_id", "") for s in matched_rows]
    duplicate_ids = len(ids) - len(set(ids))
    physical_pairs = []
    for i, a in enumerate(matched_rows):
        if not a.get("lat") or not a.get("lon"):
            continue
        for b in matched_rows[i + 1:]:
            if b.get("lat") and b.get("lon") and distance_m(a, b) <= 100:
                physical_pairs.append((a.get("site_id"), b.get("site_id")))
    fields = ("state", "lat", "lon", "capacity_mw_best", "owner_current", "deal_status")
    coverage = {}
    for field in fields:
        n = sum(bool(s.get(field, "").strip()) and s.get(field, "").lower() not in {"unknown", "not_checked"} for s in matched_rows)
        coverage[field] = {"present": n, "total": len(matched_rows)}
    coord_refs = [r for r in refs if r.get("independent_lat") and r.get("independent_lon")]
    loc_pairs = []
    for r in coord_refs:
        for s in matched[r["reference_id"]]:
            if s.get("lat") and s.get("lon"):
                loc_pairs.append((r, s, distance_m({"lat": r["independent_lat"], "lon": r["independent_lon"]}, s)))
    return {
        "reference_count": len(refs), "positive_count": len(positives), "negative_count": len(negatives),
        "matched_reference_ids": [k for k, v in matched.items() if v],
        "unmatched_reference_ids": [k for k, v in matched.items() if not v],
        "detected_closed_reference_ids": [r["reference_id"] for r in refs if detected_closed(matched[r["reference_id"]])],
        "recall": {"numerator": tp, "denominator": len(positives)},
        "reference_sample_precision": {"numerator": tp, "denominator": precision_n},
        "false_positive_negative_controls": fp, "coverage": coverage,
        "identifier_duplicate_excess": duplicate_ids,
        "nearby_record_pairs_within_100m": physical_pairs,
        "location_comparison_pairs": len(loc_pairs),
        "location_mean_error_m": (sum(x[2] for x in loc_pairs) / len(loc_pairs)) if loc_pairs else None,
        "reference_fields": {field: sum(bool(r.get(field, "").strip()) for r in refs) for field in ("independent_lat", "independent_lon", "independent_capacity_mw", "owner_as_reported")},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=pathlib.Path)
    parser.add_argument("--sites", type=pathlib.Path)
    args = parser.parse_args()
    result = validate(args.reference, args.sites)
    print("Baseline validation (small convenience sample; not a population estimate)")
    print(f"Reference facilities: {result['reference_count']} ({result['positive_count']} positive, {result['negative_count']} negative)")
    print(f"Reference recall: {result['recall']['numerator']}/{result['recall']['denominator']}")
    print(f"Reference-sample precision: {result['reference_sample_precision']['numerator']}/{result['reference_sample_precision']['denominator']}")
    print(f"Unmatched references: {', '.join(result['unmatched_reference_ids']) or 'none'}")
    print(f"Classified retired_full: {', '.join(result['detected_closed_reference_ids']) or 'none'}")
    print(f"Matched-row identifier duplicate excess: {result['identifier_duplicate_excess']}; nearby pairs <=100m: {len(result['nearby_record_pairs_within_100m'])}")
    print(f"Independent coordinate comparisons: {result['location_comparison_pairs']}; mean error: {result['location_mean_error_m']}")
    print("Current matched-row field coverage (present / rows):")
    for field, counts in result["coverage"].items():
        print(f"  {field}: {counts['present']}/{counts['total']}")
    print("Reference MW / owner / independent coordinate evidence counts:", result["reference_fields"])


if __name__ == "__main__":
    main()

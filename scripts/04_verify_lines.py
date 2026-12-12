"""Compare selected cached HIFLD lines with unsimplified official ArcGIS geometries.

This opt-in check writes no project data. It reports to stdout and reads the current
site list plus HIFLD snapshot; the service request deliberately omits geometry
simplification and precision parameters.
"""
import csv
import json
import math
import pathlib

import requests

from common import RAW, ROOT, UA

LAYER = "https://services2.arcgis.com/LYMgRMwHfrWWEg3s/arcgis/rest/services/HIFLD_US_Electric_Power_Transmission_Lines/FeatureServer/0"
CHECKS = {"EIA-882": "156855", "EIA-10886": "302007"}


def line_points(geometry):
    if not geometry:
        return []
    if geometry.get("type") == "LineString":
        return geometry.get("coordinates", [])
    if geometry.get("type") == "MultiLineString":
        return [point for part in geometry.get("coordinates", []) for point in part]
    raise ValueError(f"unsupported line geometry: {geometry.get('type')}")


def line_parts(geometry):
    if not geometry:
        return []
    if geometry.get("type") == "LineString":
        return [geometry.get("coordinates", [])]
    if geometry.get("type") == "MultiLineString":
        return geometry.get("coordinates", [])
    raise ValueError(f"unsupported line geometry: {geometry.get('type')}")


def point_line_km(lon, lat, geometry):
    """Local equirectangular point-to-polyline distance, sufficient for this check."""
    cos_lat = math.cos(math.radians(lat))
    best = math.inf
    for points in line_parts(geometry):
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            ax, ay = (x1 - lon) * cos_lat, y1 - lat
            bx, by = (x2 - lon) * cos_lat, y2 - lat
            dx, dy = bx - ax, by - ay
            denom = dx * dx + dy * dy
            t = 0 if denom == 0 else max(0, min(1, -(ax * dx + ay * dy) / denom))
            best = min(best, math.hypot(ax + t * dx, ay + t * dy) * 111.195)
    return best


def main():
    where_ids = ",".join("'" + value.replace("'", "''") + "'" for value in CHECKS.values())
    params = {
        "where": f"ID IN ({where_ids})", "outFields": "OBJECTID_1,OBJECTID,ID,TYPE,STATUS,OWNER,VOLTAGE,VOLT_CLASS,INFERRED,SUB_1,SUB_2,SOURCEDATE",
        "outSR": 4326, "returnGeometry": "true", "f": "geojson",
    }
    response = requests.get(LAYER + "/query", params=params, headers={"User-Agent": UA}, timeout=(20, 120))
    response.raise_for_status()
    data = response.json()
    if data.get("error"):
        raise RuntimeError(f"ArcGIS error: {data['error']}")
    current = {str(f.get("properties", {}).get("ID")): f for f in data.get("features", [])}
    if set(current) != set(CHECKS.values()):
        raise RuntimeError(f"service ID mismatch: received {sorted(current)}")

    snapshot_path = RAW / "hifld" / "hifld_transmission_lines.json"
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    simplified = {str(f.get("properties", {}).get("ID")): f for f in snapshot["features"]}
    with (ROOT / "data/processed/sites.csv").open(newline="", encoding="utf-8") as f:
        sites = {row["site_id"]: row for row in csv.DictReader(f)}

    results = []
    for site_id, feature_id in CHECKS.items():
        site = sites[site_id]
        feature, old = current[feature_id], simplified[feature_id]
        lon, lat = float(site["lon"]), float(site["lat"])
        raw_geometry, old_geometry = feature["geometry"], old["geometry"]
        results.append({
            "site_id": site_id, "hifld_id": feature_id,
            "site_coordinates": [lon, lat],
            "raw_vertex_count": len(line_points(raw_geometry)),
            "snapshot_vertex_count": len(line_points(old_geometry)),
            "unsimplified_distance_km": point_line_km(lon, lat, raw_geometry),
            "snapshot_geometry_distance_km": point_line_km(lon, lat, old_geometry),
            "snapshot_reported_distance_km": float(site["nearest_line_km"]),
            "type": feature["properties"].get("TYPE"),
            "status": feature["properties"].get("STATUS"),
            "voltage_kv": feature["properties"].get("VOLTAGE"),
        })
    print(json.dumps({"service_query": response.url, "results": results}, indent=2))


if __name__ == "__main__":
    main()

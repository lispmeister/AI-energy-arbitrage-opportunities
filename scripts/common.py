"""Shared helpers: polite downloads with a manifest of URL, retrieval date, size and sha256."""
import csv, hashlib, os, time, datetime, pathlib
import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MANIFEST = RAW / "MANIFEST.csv"
UA = "stranded-sites-research/0.1 (contact: github.com/lispmeister)"
FIELDS = ["path", "url", "retrieved_utc", "bytes", "sha256", "license", "notes"]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def record(path, url, license="", notes=""):
    path = pathlib.Path(path)
    rows = []
    if MANIFEST.exists():
        with open(MANIFEST) as f:
            rows = [r for r in csv.DictReader(f) if r["path"] != str(path.relative_to(ROOT))]
    rows.append({
        "path": str(path.relative_to(ROOT)), "url": url,
        "retrieved_utc": datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        "bytes": path.stat().st_size, "sha256": sha256(path), "license": license, "notes": notes,
    })
    with open(MANIFEST, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader(); w.writerows(sorted(rows, key=lambda r: r["path"]))


def download(url, dest, license="", notes="", force=False, delay=1.0):
    dest = pathlib.Path(dest); dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not force:
        return dest
    time.sleep(delay)  # rate limit: at most ~1 request/second per run
    r = requests.get(url, headers={"User-Agent": UA}, timeout=300, stream=True)
    r.raise_for_status()
    with open(dest, "wb") as f:
        for chunk in r.iter_content(1 << 20):
            f.write(chunk)
    record(dest, url, license, notes)
    return dest


def arcgis_dump(layer_url, dest, page=2000, where="1=1", out_fields="*", license="", notes="", delay=1.0, extra=None):
    """Page through an ArcGIS REST layer (resultOffset) and save one GeoJSON FeatureCollection."""
    import json
    dest = pathlib.Path(dest); dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        return dest
    feats, offset = [], 0
    while True:
        params = {"where": where, "outFields": out_fields, "outSR": 4326, "f": "geojson",
                  "resultOffset": offset, "resultRecordCount": page}
        params.update(extra or {})
        r = requests.get(layer_url + "/query", params=params, headers={"User-Agent": UA}, timeout=300)
        r.raise_for_status()
        js = r.json()
        batch = js.get("features", [])
        feats.extend(batch)
        if len(batch) < page:
            break
        offset += page
        time.sleep(delay)
    with open(dest, "w") as f:
        json.dump({"type": "FeatureCollection", "features": feats}, f)
    record(dest, layer_url, license, notes + f" features={len(feats)}")
    return dest

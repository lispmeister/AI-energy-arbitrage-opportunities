"""Shared, reproducible download helpers with validated atomic snapshots."""
import csv
import datetime
import email.utils
import hashlib
import json
import os
import pathlib
import tempfile
import threading
import time
import zipfile

import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
MANIFEST = RAW / "MANIFEST.csv"
UA = "stranded-sites-research/0.1 (contact: github.com/lispmeister)"
FIELDS = ["path", "url", "retrieved_utc", "bytes", "sha256", "license", "notes"]
_last_request = {}
_request_lock = threading.Lock()
MAX_RETRIES = 5


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _manifest_rows():
    if not MANIFEST.exists():
        return []
    with open(MANIFEST, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise ValueError(f"Unexpected manifest schema: {reader.fieldnames}")
        return list(reader)


def _relative(path):
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _cached(path, url, validator=None):
    if not path.is_file():
        return False
    rows = [r for r in _manifest_rows() if r.get("path") == _relative(path) and r.get("url") == url]
    if not rows:
        return False
    row = rows[-1]
    if int(row.get("bytes", -1)) != path.stat().st_size or row.get("sha256") != sha256(path):
        return False
    if validator:
        validator(path)
    return True


def record(path, url, license="", notes=""):
    path = pathlib.Path(path)
    rows = [r for r in _manifest_rows() if r.get("path") != _relative(path)]
    rows.append({
        "path": _relative(path), "url": url,
        "retrieved_utc": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "bytes": path.stat().st_size, "sha256": sha256(path), "license": license, "notes": notes,
    })
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=MANIFEST.name + ".", suffix=".tmp", dir=MANIFEST.parent)
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(sorted(rows, key=lambda r: r["path"]))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, MANIFEST)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def _request(url, *, params=None, stream=False, delay=1.0, timeout=(20, 120)):
    host = requests.utils.urlparse(url).netloc.lower()
    for attempt in range(MAX_RETRIES + 1):
        with _request_lock:
            wait = delay - (time.monotonic() - _last_request.get(host, 0))
            if wait > 0:
                time.sleep(wait)
            _last_request[host] = time.monotonic()
        try:
            response = requests.get(url, params=params, headers={"User-Agent": UA}, timeout=timeout, stream=stream)
            if response.status_code == 429 or 500 <= response.status_code < 600:
                if attempt == MAX_RETRIES:
                    response.raise_for_status()
                retry_after = response.headers.get("Retry-After") if response.status_code == 429 else None
                try:
                    pause = max(float(retry_after), 0.0) if retry_after else min(2 ** attempt, 30)
                except ValueError:
                    try:
                        retry_date = email.utils.parsedate_to_datetime(retry_after)
                        if retry_date.tzinfo is None:
                            retry_date = retry_date.replace(tzinfo=datetime.timezone.utc)
                        pause = max((retry_date - datetime.datetime.now(datetime.timezone.utc)).total_seconds(), 0)
                    except (TypeError, ValueError, OverflowError):
                        pause = min(2 ** attempt, 30)
                response.close()
                time.sleep(pause)
                continue
            response.raise_for_status()
            return response
        except (requests.Timeout, requests.ConnectionError):
            if attempt == MAX_RETRIES:
                raise
            time.sleep(min(2 ** attempt, 30))
    raise RuntimeError("request retry loop exhausted")


def _atomic_path(dest):
    fd, name = tempfile.mkstemp(prefix=dest.name + ".", suffix=".partial", dir=dest.parent)
    os.close(fd)
    return pathlib.Path(name)


def _commit_file(tmp, dest):
    with open(tmp, "rb") as f:
        os.fsync(f.fileno())
    os.replace(tmp, dest)


def download(url, dest, license="", notes="", force=False, delay=1.0,
             validator=None, expected_bytes=None):
    dest = pathlib.Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not force:
        if _cached(dest, url, validator):
            return dest
    for attempt in range(MAX_RETRIES + 1):
        tmp = _atomic_path(dest)
        try:
            response = _request(url, stream=True, delay=delay)
            try:
                expected_header = response.headers.get("Content-Length")
                received = 0
                with open(tmp, "wb") as f:
                    for chunk in response.iter_content(1 << 20):
                        if chunk:
                            f.write(chunk)
                            received += len(chunk)
                    f.flush()
                    os.fsync(f.fileno())
                if received == 0:
                    raise ValueError("empty download")
                if expected_header and received != int(expected_header):
                    raise ValueError(f"truncated download: expected {expected_header} bytes, got {received}")
                if expected_bytes is not None and received != expected_bytes:
                    raise ValueError(f"unexpected download size: expected {expected_bytes}, got {received}")
                if validator:
                    validator(tmp)
            finally:
                response.close()
            _commit_file(tmp, dest)
            record(dest, url, license, notes)
            return dest
        except (requests.RequestException, OSError, ValueError, zipfile.BadZipFile) as exc:
            if tmp.exists():
                tmp.unlink()
            if attempt == MAX_RETRIES:
                raise
            time.sleep(min(2 ** attempt, 30))
    return dest


def _validate_feature_collection(path, id_field=None, expected_ids=None, expected_count=None):
    if isinstance(path, dict):
        data = path
    else:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    if data.get("type") != "FeatureCollection" or not isinstance(data.get("features"), list):
        raise ValueError("invalid GeoJSON FeatureCollection")
    features = data["features"]
    if any(not isinstance(f, dict) or f.get("type") != "Feature" or not isinstance(f.get("properties"), dict)
           for f in features):
        raise ValueError("invalid GeoJSON feature schema")
    if expected_count is not None and len(features) != expected_count:
        raise ValueError(f"feature count mismatch: expected {expected_count}, got {len(features)}")
    if id_field or expected_ids is not None:
        observed = []
        for feature in features:
            props = feature.get("properties") or {}
            accepted = {id_field.lower()} if id_field else {"objectid", "fid", "id"}
            key = next((k for k in props if k.lower() in accepted), None)
            value = props.get(key) if key else feature.get("id")
            if value is None:
                raise ValueError("feature missing stable ID")
            observed.append(str(value))
        if len(observed) != len(set(observed)):
            raise ValueError("duplicate feature IDs")
        if expected_ids is not None and set(observed) != {str(x) for x in expected_ids}:
            raise ValueError("feature IDs do not match expected IDs")
    return data


def extract_zip(source, destination):
    """Validate an archive and replace its extraction tree without retaining stale files."""
    source, destination = pathlib.Path(source), pathlib.Path(destination)
    with zipfile.ZipFile(source) as archive:
        members = archive.infolist()
        if not members or archive.testzip() is not None:
            raise ValueError(f"invalid or empty ZIP archive: {source}")
        root = destination.parent
        root.mkdir(parents=True, exist_ok=True)
        temp = pathlib.Path(tempfile.mkdtemp(prefix=destination.name + ".", suffix=".partial", dir=root))
        try:
            for member in members:
                target = (temp / member.filename).resolve()
                if temp.resolve() not in target.parents and target != temp.resolve():
                    raise ValueError(f"unsafe archive path: {member.filename}")
            archive.extractall(temp)
            if not any(p.is_file() for p in temp.rglob("*")):
                raise ValueError(f"archive contains no files: {source}")
            backup = None
            if destination.exists():
                backup = destination.with_name(destination.name + ".previous")
                if backup.exists():
                    import shutil
                    shutil.rmtree(backup)
                os.replace(destination, backup)
            try:
                os.replace(temp, destination)
            except Exception:
                if backup and backup.exists():
                    os.replace(backup, destination)
                raise
            if backup and backup.exists():
                import shutil
                shutil.rmtree(backup)
        finally:
            if temp.exists():
                import shutil
                shutil.rmtree(temp)
    return destination


def validate_zip(path):
    with zipfile.ZipFile(path) as archive:
        if not archive.namelist() or archive.testzip() is not None:
            raise ValueError(f"invalid or empty ZIP archive: {path}")


def validate_xlsx(path):
    validate_zip(path)
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
            raise ValueError(f"invalid XLSX workbook: {path}")


def _arcgis_json(response):
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError("ArcGIS response is not a JSON object")
    if data.get("error"):
        raise ValueError(f"ArcGIS error: {data['error']}")
    if "features" not in data and "objectIds" not in data:
        raise ValueError("ArcGIS response missing features or IDs")
    return data


def arcgis_dump(layer_url, dest, page=2000, where="1=1", out_fields="*", license="", notes="", delay=1.0,
                extra=None, expected_count=None, expected_ids=None, id_field=None):
    """Fetch every ArcGIS feature, validate stable IDs, then atomically publish GeoJSON."""
    dest = pathlib.Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    query_url = layer_url.rstrip("/") + "/query"
    if dest.exists() and not expected_ids and expected_count is None:
        if _cached(dest, layer_url, lambda p: _validate_feature_collection(p, id_field=id_field)):
            return dest
    extra = dict(extra or {})
    # Ask the service for its complete ID inventory; page length alone is not a completion signal.
    id_params = {"where": where, "returnIdsOnly": "true", "returnGeometry": "false", "f": "json"}
    r = _request(query_url, params=id_params, delay=delay)
    try:
        id_data = _arcgis_json(r)
    finally:
        r.close()
    service_ids = id_data.get("objectIds")
    if service_ids is None:
        raise ValueError("ArcGIS ID inventory missing objectIds")
    if not service_ids and expected_count != 0 and not expected_ids:
        raise ValueError("ArcGIS ID inventory is unexpectedly empty")
    metadata_response = _request(layer_url.rstrip("/"), params={"f": "json"}, delay=delay)
    try:
        metadata = metadata_response.json()
    finally:
        metadata_response.close()
    if metadata.get("error"):
        raise ValueError(f"ArcGIS layer metadata error: {metadata['error']}")
    service_id_field = metadata.get("objectIdField") or metadata.get("objectIdFieldName")
    if not service_id_field:
        raise ValueError("ArcGIS layer metadata missing object ID field")
    id_field = id_field or service_id_field
    service_ids = [str(x) for x in service_ids]
    if len(service_ids) != len(set(service_ids)):
        raise ValueError("ArcGIS ID inventory contains duplicates")
    target_ids = {str(x) for x in expected_ids} if expected_ids is not None else set(service_ids)
    if expected_count is not None and len(target_ids) != expected_count:
        raise ValueError(f"expected ID count mismatch: expected {expected_count}, got {len(target_ids)}")
    missing = target_ids - set(service_ids)
    if missing:
        raise ValueError(f"expected IDs absent from ArcGIS service: {sorted(missing)[:10]}")
    # Query explicit ID chunks. This avoids offset paging skipping records after short or capped pages.
    all_features = []
    ordered_ids = sorted(target_ids, key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else x))
    def fetch_complete(chunk_ids):
        params = {"objectIds": ",".join(chunk_ids), "outFields": out_fields, "outSR": 4326,
                  "returnGeometry": "true", "f": "geojson", **extra}
        if out_fields != "*" and service_id_field.lower() not in {x.strip().lower() for x in out_fields.split(",")}:
            params["outFields"] = out_fields + "," + service_id_field
        r = _request(query_url, params=params, delay=delay)
        try:
            batch_data = _arcgis_json(r)
        finally:
            r.close()
        batch = batch_data.get("features")
        if not isinstance(batch, list):
            raise ValueError("ArcGIS feature response missing features")
        # Some services cap results below the requested page size; subdivide until each ID is accounted for.
        def ids_in(features):
            result = []
            for feature in features:
                p = feature.get("properties") or {}
                v = next((v for k, v in p.items() if id_field and k.lower() == id_field.lower()), feature.get("id"))
                if v is None:
                    raise ValueError("ArcGIS feature missing object ID")
                result.append(str(v))
            return result
        got = ids_in(batch)
        if len(got) != len(set(got)):
            raise ValueError("duplicate feature IDs in ArcGIS page")
        unexpected = set(got) - set(chunk_ids)
        if unexpected:
            raise ValueError(f"ArcGIS returned unexpected IDs: {sorted(unexpected)[:10]}")
        if set(got) == set(chunk_ids):
            return batch
        if len(chunk_ids) == 1:
            raise ValueError(f"ArcGIS omitted requested ID {chunk_ids[0]}")
        midpoint = len(chunk_ids) // 2
        return fetch_complete(chunk_ids[:midpoint]) + fetch_complete(chunk_ids[midpoint:])

    for start in range(0, len(ordered_ids), page):
        all_features.extend(fetch_complete(ordered_ids[start:start + page]))
    if len(all_features) != len(target_ids):
        raise ValueError("ArcGIS returned incomplete feature set")
    _validate_feature_collection({"type": "FeatureCollection", "features": all_features}, id_field=id_field,
                                 expected_ids=target_ids, expected_count=expected_count)
    fd, tmp_name = tempfile.mkstemp(prefix=dest.name + ".", suffix=".partial", dir=dest.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"type": "FeatureCollection", "features": all_features}, f, ensure_ascii=False,
                      separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        _commit_file(tmp_name, dest)
        record(dest, layer_url, license, notes + f" features={len(all_features)}")
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
    return dest

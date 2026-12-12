"""Deterministic spatial context joins for site records.

Distances are measured in a local azimuthal-equidistant projection centered on
each site. Transmission features are indexed as short segment chunks so a line
that crosses a site is found even when none of its source vertices is nearby.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

EARTH_KM = 6371.0088
COORD_LIMITS = (90.0, 180.0)
INDUSTRIAL_PREFIXES = ("2_", "3_", "6_", "7_", "8_", "9_", "10_")
TIE_KM = 1e-6


def valid_coordinates(lat, lon) -> bool:
    """True only for finite, paired, in-range longitude/latitude values."""
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return False
    return math.isfinite(lat) and math.isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180


def _value(props, *keys, default=None):
    for key in keys:
        val = props.get(key)
        if val is not None and str(val).strip().lower() not in ("", "nan", "none", "null", "unknown", "n/a", "na"):
            return val
    return default


def _features_to_segments(features, chunk_km=20.0):
    """Return segment arrays and metadata; subdivide long source edges."""
    chunks = []
    for source_row, feature in enumerate(features):
        geom = feature.get("geometry") or {}
        if geom.get("type") == "LineString":
            paths = [geom.get("coordinates", [])]
        elif geom.get("type") == "MultiLineString":
            paths = geom.get("coordinates", [])
        else:
            continue
        props = feature.get("properties") or {}
        fid = str(_value(props, "OBJECTID", "ID", "FID", default=feature.get("id", "")))
        status = str(_value(props, "STATUS", "status", default=""))
        date = str(_value(props, "SOURCEDATE", "DATE", "EDITED_DATE", default=""))
        try:
            voltage = float(_value(props, "VOLTAGE", "MAX_VOLTAG"))
            if not math.isfinite(voltage) or voltage <= 0:
                voltage = np.nan
        except (TypeError, ValueError):
            voltage = np.nan
        for path in paths:
            for a, b in zip(path, path[1:]):
                lon1, lat1 = map(float, a[:2]); lon2, lat2 = map(float, b[:2])
                if not (valid_coordinates(lat1, lon1) and valid_coordinates(lat2, lon2)):
                    continue
                # Great-circle edge length determines safe subdivision size.
                lat1r, lat2r = math.radians(lat1), math.radians(lat2)
                dlat = lat2r - lat1r
                dlon = math.radians(lon2 - lon1)
                h = math.sin(dlat / 2) ** 2 + math.cos(lat1r) * math.cos(lat2r) * math.sin(dlon / 2) ** 2
                length = 2 * EARTH_KM * math.asin(min(1.0, math.sqrt(h)))
                n = max(1, int(math.ceil(length / chunk_km)))
                for j in range(n):
                    f0, f1 = j / n, (j + 1) / n
                    p0 = (lon1 + (lon2 - lon1) * f0, lat1 + (lat2 - lat1) * f0)
                    p1 = (lon1 + (lon2 - lon1) * f1, lat1 + (lat2 - lat1) * f1)
                    chunks.append((p0, p1, fid, source_row, status, date, voltage))
    if not chunks:
        return None
    starts = np.array([c[0] for c in chunks], dtype=float)
    ends = np.array([c[1] for c in chunks], dtype=float)
    mids = (starts + ends) / 2
    # Spherical coordinates in km let the tree shortlist candidates across the US.
    lo, la = np.radians(mids[:, 0]), np.radians(mids[:, 1])
    xyz = EARTH_KM * np.c_[np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]
    return {"start": starts, "end": ends, "tree": cKDTree(xyz),
            "id": np.array([c[2] for c in chunks], object),
            "source_row": np.array([c[3] for c in chunks], int),
            "status": np.array([c[4] for c in chunks], object),
            "date": np.array([c[5] for c in chunks], object),
            "voltage": np.array([c[6] for c in chunks], float)}


def _aeqd_xy(points, lat0, lon0):
    """Project lon/lat points into a spherical azimuthal-equidistant plane."""
    lon = np.radians(points[:, 0]); lat = np.radians(points[:, 1])
    lat0r, lon0r = math.radians(lat0), math.radians(lon0)
    dlon = lon - lon0r
    cosc = np.sin(lat0r) * np.sin(lat) + np.cos(lat0r) * np.cos(lat) * np.cos(dlon)
    c = np.arccos(np.clip(cosc, -1.0, 1.0))
    sinc = np.sin(c)
    k = np.divide(c, sinc, out=np.ones_like(c), where=np.abs(sinc) > 1e-12)
    x = EARTH_KM * k * np.cos(lat) * np.sin(dlon)
    y = EARTH_KM * k * (np.cos(lat0r) * np.sin(lat) - np.sin(lat0r) * np.cos(lat) * np.cos(dlon))
    return np.c_[x, y]


def _line_query(index, lat, lon, windows=(2.0, 5.0)):
    # A 20 km chunk has midpoint at most 10 km away from any point on it.
    latr, lonr = math.radians(lat), math.radians(lon)
    xyz = EARTH_KM * np.array([math.cos(latr) * math.cos(lonr), math.cos(latr) * math.sin(lonr), math.sin(latr)])
    seed_chord, seed = index["tree"].query(xyz, k=1)
    seed_midpoint_km = 2 * EARTH_KM * math.asin(min(1.0, float(seed_chord) / (2 * EARTH_KM)))
    # Any closer point is on a chunk whose midpoint is no more than 10 km
    # farther away than the seed midpoint (each chunk is at most 20 km).
    radius_km = seed_midpoint_km + 10.1
    radius_chord = 2 * EARTH_KM * math.sin(min(math.pi, radius_km / EARTH_KM) / 2)
    candidates = index["tree"].query_ball_point(xyz, radius_chord + 1e-5)
    if seed not in candidates:
        candidates.append(int(seed))
    ids = np.asarray(candidates, dtype=int)
    a = _aeqd_xy(index["start"][ids], lat, lon)
    b = _aeqd_xy(index["end"][ids], lat, lon)
    v = b - a
    vv = np.einsum("ij,ij->i", v, v)
    t = np.divide(-np.einsum("ij,ij->i", a, v), vv, out=np.zeros_like(vv), where=vv > 0)
    t = np.clip(t, 0.0, 1.0)
    d = np.linalg.norm(a + t[:, None] * v, axis=1)
    mind = float(d.min())
    # Collapse chunks by raw source row, not the publisher's repeated business ID.
    # IDs remain the published reference, but distinct rows can have separate
    # geometry/status/voltage attributes.
    row_min = {}
    for local, dist in enumerate(d):
        source_row = int(index["source_row"][ids[local]])
        row_min[source_row] = min(row_min.get(source_row, math.inf), float(dist))
    tied_source_rows = {row for row, dist in row_min.items() if abs(dist - mind) <= TIE_KM}
    tied_local = [local for local, j in enumerate(ids) if int(index["source_row"][j]) in tied_source_rows and d[local] <= mind + TIE_KM]
    tied_rows = [int(ids[local]) for local in tied_local]
    tied_voltages = {None if not math.isfinite(index["voltage"][j]) else float(index["voltage"][j]) for j in tied_rows}
    ambiguous = len(tied_voltages) > 1
    def tie_key(j):
        voltage = index["voltage"][j]
        endpoints = sorted((tuple(map(float, index["start"][j])), tuple(map(float, index["end"][j]))))
        return (str(index["id"][j]), str(index["status"][j]).strip().upper(), str(index["date"][j]),
                float(voltage) if math.isfinite(voltage) else math.inf, endpoints)
    rep = min(tied_rows, key=tie_key)
    rep_id = str(index["id"][rep])
    in_service_distances = [float(d[local]) for local, j in enumerate(ids)
                            if str(index["status"][j]).strip().upper() == "IN SERVICE"]
    out = {"nearest_line_km": mind, "nearest_line_feature_id": rep_id,
           "nearest_line_status": index["status"][rep], "nearest_line_source_date": index["date"][rep],
           "nearest_in_service_line_km": min(in_service_distances, default=np.nan),
           "nearest_line_voltage_kv": (np.nan if ambiguous else next(iter(tied_voltages))),
           "nearest_line_voltage_ambiguous": bool(ambiguous)}
    for radius_km in windows:
        near_source_rows = {row for row, dist in row_min.items() if dist <= radius_km + 1e-12}
        within = sorted({str(index["id"][j]) for j in ids
                         if int(index["source_row"][j]) in near_source_rows})
        # Preserve every voltage attached to a nearby source feature row.
        fvolts = []
        for j, dist in zip(ids, d):
            if dist <= radius_km + 1e-12 and math.isfinite(index["voltage"][j]):
                fvolts.append(index["voltage"][j])
        out[f"max_line_kv_{int(radius_km)}km"] = max(fvolts, default=np.nan)
        out[f"line_feature_ids_{int(radius_km)}km"] = ";".join(within)
    return out


def _substation_context(features):
    rows = []
    for f in features:
        p = f.get("properties") or {}
        lat = _value(p, "LATITUDE", "lat"); lon = _value(p, "LONGITUDE", "lon")
        if not valid_coordinates(lat, lon):
            geom = f.get("geometry") or {}
            if geom.get("type") == "Point":
                lon, lat = geom.get("coordinates", [None, None])[:2]
        if not valid_coordinates(lat, lon):
            continue
        try: kv = float(_value(p, "MAX_VOLTAG", "VOLTAGE"))
        except (TypeError, ValueError): kv = np.nan
        if not math.isfinite(kv) or kv <= 0: kv = np.nan
        rows.append((float(lat), float(lon), str(_value(p, "OBJECTID", "ID", default=f.get("id", ""))),
                     str(_value(p, "NAME", "name", default="")), kv))
    if not rows: return None
    arr = np.array([[r[0], r[1]] for r in rows])
    lat, lon = np.radians(arr[:, 0]), np.radians(arr[:, 1])
    xyz = EARTH_KM * np.c_[np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)]
    return {"rows": rows, "tree": cKDTree(xyz)}


def _sub_query(index, lat, lon):
    rows = index["rows"]
    la, lo = math.radians(lat), math.radians(lon)
    point = EARTH_KM * np.array([math.cos(la)*math.cos(lo), math.cos(la)*math.sin(lo), math.sin(la)])
    chord, nearest_i = index["tree"].query(point)
    # Great-circle distance from chord; query all ties and 5 km window.
    nearest = 2 * EARTH_KM * math.asin(min(1.0, float(chord) / (2 * EARTH_KM)))
    ids = index["tree"].query_ball_point(point, 5.0 + 1e-5)
    tie_ids = index["tree"].query_ball_point(point, nearest + TIE_KM + 1e-5)
    if nearest_i not in tie_ids: tie_ids.append(int(nearest_i))
    distances = {}
    for i in set(ids).union(tie_ids):
        lat2, lon2 = rows[i][:2]
        a = math.sin((math.radians(lat2-lat))/2)**2 + math.cos(la)*math.cos(math.radians(lat2))*math.sin(math.radians(lon2-lon)/2)**2
        distances[i] = 2 * EARTH_KM * math.asin(min(1.0, math.sqrt(a)))
    ties = sorted((i for i, d in distances.items() if abs(d-nearest) <= TIE_KM), key=lambda i: rows[i][2])
    i0 = ties[0]
    voltages = {None if not math.isfinite(rows[i][4]) else rows[i][4] for i in ties}
    ambiguous = len(voltages) > 1
    within = [i for i, d in distances.items() if d <= 5.0]
    validkv = [rows[i][4] for i in within if math.isfinite(rows[i][4])]
    return {"nearest_sub_km": nearest, "nearest_sub_feature_id": rows[i0][2], "nearest_sub_name": rows[i0][3],
            "nearest_sub_max_kv": np.nan if ambiguous else rows[i0][4], "nearest_sub_voltage_ambiguous": bool(ambiguous),
            "max_sub_kv_5km": max(validkv, default=np.nan),
            "substation_feature_ids_5km": ";".join(sorted(rows[i][2] for i in within))}


def add_grid_context(df, substation_features, line_features):
    """Add deterministic line/substation distances and voltage context to a frame."""
    result = df.copy()
    line_index = _features_to_segments(line_features)
    sub_index = _substation_context(substation_features)
    valid = [valid_coordinates(r.get("lat"), r.get("lon")) for r in result.to_dict("records")]
    result["geo_coordinates_valid"] = valid
    line_cols = ["nearest_line_km", "nearest_line_feature_id", "nearest_line_status", "nearest_line_source_date",
                 "nearest_in_service_line_km", "nearest_line_voltage_kv", "nearest_line_voltage_ambiguous", "max_line_kv_2km", "line_feature_ids_2km",
                 "max_line_kv_5km", "line_feature_ids_5km"]
    sub_cols = ["nearest_sub_km", "nearest_sub_feature_id", "nearest_sub_name", "nearest_sub_max_kv",
                "nearest_sub_voltage_ambiguous", "max_sub_kv_5km", "substation_feature_ids_5km"]
    text_cols = {"nearest_line_feature_id", "nearest_line_status", "nearest_line_source_date", "line_feature_ids_2km",
                 "line_feature_ids_5km", "nearest_sub_feature_id", "nearest_sub_name", "substation_feature_ids_5km"}
    bool_cols = {"nearest_line_voltage_ambiguous", "nearest_sub_voltage_ambiguous"}
    for c in line_cols + sub_cols:
        result[c] = pd.Series([""] * len(result), index=result.index, dtype=object) if c in text_cols else (
            pd.Series([pd.NA] * len(result), index=result.index, dtype=object) if c in bool_cols else np.nan)
    for idx, row in result.iterrows():
        if not valid_coordinates(row.get("lat"), row.get("lon")): continue
        lat, lon = float(row["lat"]), float(row["lon"])
        if line_index:
            for k, v in _line_query(line_index, lat, lon).items(): result.at[idx, k] = v
        if sub_index:
            for k, v in _sub_query(sub_index, lat, lon).items(): result.at[idx, k] = v
    result["grid_corroborated"] = (pd.to_numeric(result["nearest_sub_km"], errors="coerce") <= 2.0) | (pd.to_numeric(result["nearest_in_service_line_km"], errors="coerce") <= 1.0)
    return result


def add_nearby_eia_matches(df, eia_source_rows, max_distance_m=100.0):
    """Flag other EIA source plant IDs within a distance threshold; never merge."""
    result = df.copy()
    source = pd.DataFrame(eia_source_rows).copy()
    # Normalize flexible EIA source-column naming.
    def col(*names): return next((n for n in names if n in source.columns), None)
    idc = col("plant_id", "eia_plant_id", "Plant ID"); latc = col("lat", "Latitude"); lonc = col("lon", "Longitude")
    statusc = col("status", "Status", "Operating Status")
    if not all((idc, latc, lonc)):
        raise ValueError("eia_source_rows requires plant_id, lat and lon columns")
    src = source[[idc, latc, lonc] + ([statusc] if statusc else [])].copy()
    src["_pid"] = src[idc].astype(str).str.replace(r"\.0$", "", regex=True)
    src["_lat"] = pd.to_numeric(src[latc], errors="coerce"); src["_lon"] = pd.to_numeric(src[lonc], errors="coerce")
    src = src[src.apply(lambda r: valid_coordinates(r._lat, r._lon), axis=1)]
    src = src.sort_values(["_pid", "_lat", "_lon"], kind="stable")
    if statusc:
        src = src.groupby("_pid", as_index=False).agg(
            _lat=("_lat", "first"), _lon=("_lon", "first"),
            _status=(statusc, lambda s: ";".join(sorted({str(x).strip() for x in s if str(x).strip() not in ("", "nan", "None")}))))
    else:
        src = src.groupby("_pid", as_index=False).agg(_lat=("_lat", "first"), _lon=("_lon", "first"))
        src["_status"] = ""
    points = src[["_lat", "_lon"]].to_numpy(float)
    la, lo = np.radians(points[:, 0]), np.radians(points[:, 1])
    tree = cKDTree(EARTH_KM * np.c_[np.cos(la)*np.cos(lo), np.cos(la)*np.sin(lo), np.sin(la)]) if len(points) else None
    statuses = src["_status"].astype(str).tolist()
    out_ids=[]; counts=[]; nearest_ids=[]; nearest_ds=[]; out_status=[]
    for row in result.to_dict("records"):
        if tree is None or not valid_coordinates(row.get("lat"), row.get("lon")):
            out_ids.append(""); counts.append(0); nearest_ids.append(""); nearest_ds.append(np.nan); out_status.append(""); continue
        pid = str(row.get("eia_plant_id", "")).replace(".0", "")
        lat, lon = float(row["lat"]), float(row["lon"]); la0, lo0 = math.radians(lat), math.radians(lon)
        xyz = EARTH_KM*np.array([math.cos(la0)*math.cos(lo0), math.cos(la0)*math.sin(lo0), math.sin(la0)])
        ids = tree.query_ball_point(xyz, max_distance_m/1000 + 1e-8)
        matches=[]
        for i in ids:
            other = src.iloc[i]["_pid"]
            if other == pid: continue
            status = statuses[i]
            if status and not any(word in status.lower() for word in ("operating", "planned")):
                continue
            la1, lo1 = math.radians(points[i,0]), math.radians(points[i,1])
            a=math.sin((la1-la0)/2)**2+math.cos(la0)*math.cos(la1)*math.sin((lo1-lo0)/2)**2
            d=2*EARTH_KM*math.asin(min(1,math.sqrt(a)))*1000
            if d <= max_distance_m + 1e-7: matches.append((other,d,statuses[i]))
        matches.sort(key=lambda x:(x[1],x[0]))
        out_ids.append(";".join(sorted({m[0] for m in matches}))); counts.append(len({m[0] for m in matches}))
        nearest_ids.append(matches[0][0] if matches else ""); nearest_ds.append(matches[0][1] if matches else np.nan)
        out_status.append(";".join(f"{pid}:{status}" for pid,status in sorted({(m[0],m[2]) for m in matches})))
    result["nearby_other_eia_ids"] = out_ids; result["nearby_other_eia_count"] = counts
    result["nearby_other_eia_nearest_eia_id"] = nearest_ids
    result["nearest_other_eia_id"] = nearest_ids
    result["nearby_other_eia_distance_m"] = nearest_ds
    result["nearby_other_eia_statuses"] = out_status
    return result


def add_ba_proxies(df, eia_source_rows, radius_km=40.0):
    """Use only valid EIA BA donors; proxy only eligible industrial records."""
    result = df.copy(); source = pd.DataFrame(eia_source_rows).copy()
    def col(*names): return next((n for n in names if n in source.columns), None)
    idc=col("plant_id", "eia_plant_id", "Plant ID"); latc=col("lat", "Latitude"); lonc=col("lon", "Longitude"); bac=col("ba_code", "Balancing Authority Code")
    if not all((idc,latc,lonc,bac)): raise ValueError("eia_source_rows requires plant_id, lat, lon and ba_code columns")
    src=source[[idc,latc,lonc,bac]].copy(); src["_pid"]=src[idc].astype(str).str.replace(r"\.0$", "", regex=True)
    src["_lat"]=pd.to_numeric(src[latc],errors="coerce");src["_lon"]=pd.to_numeric(src[lonc],errors="coerce")
    src["_ba"]=src[bac].fillna("").astype(str).str.strip(); src=src[(src["_ba"]!="") & (~src["_ba"].str.lower().isin(["nan","none","null","unknown","n/a","na"])) & src.apply(lambda r:valid_coordinates(r._lat,r._lon),axis=1)]
    # A plant ID with contradictory source BA assignments is not a valid
    # donor. Choosing one by sort order would turn a source conflict into a
    # confident geographic proxy.
    conflicting_ids = set(src.groupby("_pid")["_ba"].nunique().loc[lambda counts: counts > 1].index)
    src=src[~src._pid.isin(conflicting_ids)]
    src=src.sort_values(["_pid","_lat","_lon","_ba"],kind="stable").drop_duplicates("_pid")
    pts=src[["_lat","_lon"]].to_numpy(float); la,lo=np.radians(pts[:,0]),np.radians(pts[:,1])
    tree=cKDTree(EARTH_KM*np.c_[np.cos(la)*np.cos(lo),np.cos(la)*np.sin(lo),np.sin(la)]) if len(pts) else None
    codes=[]; donors=[]; distances=[]; outcomes=[]
    for row in result.to_dict("records"):
        ba_value = row.get("ba_code", "")
        ba = "" if pd.isna(ba_value) else str(ba_value).strip()
        already_proxy = str(row.get("ba_is_proxy", "")).strip().lower() in ("true", "1", "yes")
        if ba and ba.lower() not in ("nan","none") and not already_proxy:
            codes.append("");donors.append("");distances.append(np.nan);outcomes.append("not_needed");continue
        if not str(row.get("asset_type", "")).startswith(INDUSTRIAL_PREFIXES):
            codes.append("");donors.append("");distances.append(np.nan);outcomes.append("ineligible");continue
        if not valid_coordinates(row.get("lat"),row.get("lon")):
            codes.append("");donors.append("");distances.append(np.nan);outcomes.append("missing_coordinates");continue
        if tree is None:
            codes.append("");donors.append("");distances.append(np.nan);outcomes.append("no_donor");continue
        lat,lon=float(row["lat"]),float(row["lon"]);la0,lo0=math.radians(lat),math.radians(lon)
        xyz=EARTH_KM*np.array([math.cos(la0)*math.cos(lo0),math.cos(la0)*math.sin(lo0),math.sin(la0)])
        ids=tree.query_ball_point(xyz,radius_km+1e-8); options=[]
        current=str(row.get("eia_plant_id","")).replace(".0","")
        for i in ids:
            if src.iloc[i]["_pid"]==current: continue
            la1,lo1=math.radians(pts[i,0]),math.radians(pts[i,1]);a=math.sin((la1-la0)/2)**2+math.cos(la0)*math.cos(la1)*math.sin((lo1-lo0)/2)**2
            d=2*EARTH_KM*math.asin(min(1,math.sqrt(a)))
            if d<=radius_km+1e-9: options.append((d,str(src.iloc[i]["_pid"]),str(src.iloc[i]["_ba"])))
        if not options:
            codes.append("");donors.append("");distances.append(np.nan);outcomes.append("no_donor");continue
        best_distance=min(option[0] for option in options)
        nearest=[option for option in options if abs(option[0]-best_distance) <= TIE_KM]
        nearest_codes={option[2] for option in nearest}
        if len(nearest_codes) > 1:
            codes.append("");donors.append("");distances.append(np.nan);outcomes.append("ambiguous_donor");continue
        d,pid,code=min(nearest,key=lambda x:(x[1],x[2]))
        codes.append(code);donors.append(f"EIA-{pid}");distances.append(d);outcomes.append("matched")
    result["ba_proxy_code"]=codes;result["ba_proxy_donor_site_id"]=donors;result["ba_proxy_distance_km"]=distances;result["ba_proxy_outcome"]=outcomes
    return result

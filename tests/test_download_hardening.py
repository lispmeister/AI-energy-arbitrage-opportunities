"""Offline regression fixtures for download integrity and ArcGIS paging."""
import csv
import json
import pathlib
import sys
import tempfile
import unittest
import zipfile
import importlib.util
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import common

verify_spec = importlib.util.spec_from_file_location("verify_lines", pathlib.Path(__file__).resolve().parents[1] / "scripts/04_verify_lines.py")
verify_lines = importlib.util.module_from_spec(verify_spec)
verify_spec.loader.exec_module(verify_lines)


class Response:
    def __init__(self, content=None, data=None, headers=None, status=200):
        self.content = content
        self.data = data
        self.headers = headers or {}
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(str(self.status_code))

    def iter_content(self, size):
        yield self.content

    def json(self):
        return self.data

    def close(self):
        pass


class DownloadHardeningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.manifest = self.root / "MANIFEST.csv"
        self.old_manifest = common.MANIFEST
        common.MANIFEST = self.manifest
        common._last_request.clear()

    def tearDown(self):
        common.MANIFEST = self.old_manifest
        self.tmp.cleanup()

    def test_download_truncation_does_not_replace_existing_file_or_manifest(self):
        dest = self.root / "data.bin"
        dest.write_bytes(b"old-good")
        common.record(dest, "https://example.test/data")
        before = self.manifest.read_bytes()
        with patch.object(common, "_request", return_value=Response(b"partial", headers={"Content-Length": "99"})), \
             patch.object(common.time, "sleep"):
            with self.assertRaises(ValueError):
                common.download("https://example.test/data", dest, force=True, delay=0)
        self.assertEqual(dest.read_bytes(), b"old-good")
        self.assertEqual(self.manifest.read_bytes(), before)
        self.assertFalse(list(self.root.glob("*.partial")))

    def test_cache_digest_mismatch_redownloads_and_manifest_keeps_other_rows(self):
        dest, other = self.root / "data.bin", self.root / "other.bin"
        dest.write_bytes(b"old")
        other.write_bytes(b"other")
        common.record(dest, "https://example.test/data")
        common.record(other, "https://example.test/other")
        dest.write_bytes(b"corrupt")
        with patch.object(common, "_request", return_value=Response(b"old", headers={"Content-Length": "3"})):
            common.download("https://example.test/data", dest, delay=0)
        self.assertEqual(dest.read_bytes(), b"old")
        with self.manifest.open(newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual({r["path"] for r in rows}, {str(dest), str(other)})

    def test_pinned_digest_rejects_different_valid_bytes_without_replacing_snapshot(self):
        dest = self.root / "data.bin"
        dest.write_bytes(b"pinned")
        common.record(dest, "https://example.test/data")
        original_manifest = self.manifest.read_bytes()
        with patch.object(common, "_request", return_value=Response(b"other", headers={"Content-Length": "5"})):
            with self.assertRaises(common.SnapshotMismatch):
                common.download("https://example.test/data", dest, force=True, delay=0)
        self.assertEqual(dest.read_bytes(), b"pinned")
        self.assertEqual(self.manifest.read_bytes(), original_manifest)

    def test_identical_retrieval_preserves_manifest_timestamp_and_explicit_refresh_archives_old_bytes(self):
        dest = self.root / "data.bin"
        dest.write_bytes(b"same")
        common.record(dest, "https://example.test/data")
        original_manifest = self.manifest.read_bytes()
        with patch.object(common, "_request", return_value=Response(b"same", headers={"Content-Length": "4"})):
            common.download("https://example.test/data", dest, force=True, delay=0)
        self.assertEqual(self.manifest.read_bytes(), original_manifest)
        with patch.object(common, "_request", return_value=Response(b"new!", headers={"Content-Length": "4"})):
            common.download("https://example.test/data", dest, force=True, refresh=True, delay=0)
        self.assertEqual(dest.read_bytes(), b"new!")
        archive = self.root / ("data.bin.previous-" + common.hashlib.sha256(b"same").hexdigest()[:12])
        self.assertEqual(archive.read_bytes(), b"same")

    def test_archive_extraction_replaces_stale_files(self):
        archive, extracted = self.root / "archive.zip", self.root / "extract"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("current.txt", "new")
        extracted.mkdir()
        (extracted / "stale.txt").write_text("old")
        common.extract_zip(archive, extracted)
        self.assertEqual((extracted / "current.txt").read_text(), "new")
        self.assertFalse((extracted / "stale.txt").exists())

    def test_arcgis_uses_id_inventory_and_recovers_short_pages(self):
        url = "https://service.test/FeatureServer/0"
        def fake_get(request_url, params=None, **kwargs):
            if request_url.endswith("/query") and params.get("returnIdsOnly"):
                return Response(data={"objectIds": [1, 2, 3]})
            if request_url.endswith("/0"):
                return Response(data={"objectIdField": "OBJECTID"})
            return Response(data={"objectIdField": "OBJECTID"})
        def fake_post(request_url, data=None, **kwargs):
            ids = [int(x) for x in data["objectIds"].split(",")]
            # Return fewer than a page when requested: explicit IDs still have to reconcile.
            return Response(data={"features": [
                {"type": "Feature", "id": i, "geometry": None, "properties": {"OBJECTID": i, "NAME": "site"}}
                for i in ids[:1]
            ]})
        dest = self.root / "layer.geojson"
        with patch.object(common.requests, "get", side_effect=fake_get), \
             patch.object(common.requests, "post", side_effect=fake_post):
            common.arcgis_dump(url, dest, page=3, delay=0, out_fields="NAME")
        self.assertEqual(len(json.loads(dest.read_text())["features"]), 3)
        self.assertNotIn("OBJECTID", json.loads(dest.read_text())["features"][0]["properties"])
        self.assertNotIn("id", json.loads(dest.read_text())["features"][0])
        self.assertIn(b'"type": "FeatureCollection", "features":', dest.read_bytes())
        row = common._manifest_rows()[0]
        self.assertIn('"method":"POST"', row["request_params"])
        self.assertIn('"outFields":"NAME"', row["request_params"])

    def test_arcgis_rejects_feature_missing_requested_schema_field(self):
        url = "https://service.test/FeatureServer/0"
        def fake_get(request_url, params=None, **kwargs):
            if request_url.endswith("/query"):
                return Response(data={"objectIds": [1]})
            return Response(data={"objectIdField": "OBJECTID"})
        with patch.object(common.requests, "get", side_effect=fake_get), \
             patch.object(common.requests, "post", return_value=Response(data={"features": [{"type": "Feature", "geometry": None, "properties": {"OBJECTID": 1}}]})):
            with self.assertRaisesRegex(ValueError, "required fields"):
                common.arcgis_dump(url, self.root / "layer.geojson", delay=0, out_fields="NAME")

    def test_arcgis_rejects_error_json_even_on_http_200(self):
        url = "https://service.test/FeatureServer/0"
        with patch.object(common.requests, "get", side_effect=[Response(data={"objectIds": [1]}), Response(data={"objectIdField": "OBJECTID"})]), \
             patch.object(common.requests, "post", return_value=Response(data={"error": {"message": "bad query"}})):
            with self.assertRaisesRegex(ValueError, "ArcGIS error"):
                common.arcgis_dump(url, self.root / "layer.geojson", delay=0)

    def test_request_retries_429_using_retry_after(self):
        first = Response(data={}, headers={"Retry-After": "3"}, status=429)
        second = Response(data={"ok": True})
        with patch.object(common.requests, "get", side_effect=[first, second]) as get, \
             patch.object(common.time, "sleep") as sleep:
            result = common._request("https://rate-limit.test/api", delay=0)
        self.assertIs(result, second)
        self.assertEqual(get.call_count, 2)
        sleep.assert_called_with(3.0)

    def test_multipart_distance_does_not_connect_disjoint_parts(self):
        geom = {"type": "MultiLineString", "coordinates": [[[-1, 0], [0, 0]], [[10, 0], [11, 0]]]}
        distance = verify_lines.point_line_km(5, 0, geom)
        self.assertGreater(distance, 500)


if __name__ == "__main__":
    unittest.main()

import importlib.util
import pathlib
import tempfile
import unittest

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("site_data", ROOT / "scripts/30_build_site_data.py")
site_data = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(site_data)


class UiEvidenceTests(unittest.TestCase):
    def test_compact_site_keys_preserve_review_fields_without_collision(self):
        self.assertEqual(site_data.KEYS["sc"][0], "site_control_status")
        self.assertEqual(site_data.KEYS["ut"][0], "utility_territory")
        self.assertEqual(site_data.KEYS["ls"][0], "load_service_status")
        self.assertEqual(site_data.KEYS["lmw"][0], "verified_load_mw")
        self.assertEqual(site_data.KEYS["rv"][0], "redevelopment_evidenced")
        self.assertEqual(site_data.KEYS["re"][0], "retired_eligible")

    def test_bundle_members_carry_separate_documented_fields(self):
        sites = pd.DataFrame([{
            "site_id": "EIA-1", "name": "Example", "state": "XX", "retired_mw": 123,
            "confidence": "B", "lat": 1, "lon": 2, "deal_status": "unresolved",
            "site_control_status": "unknown", "utility_territory": "Utility X",
            "load_service_status": "not_verified", "verified_load_mw": None,
            "redevelopment_evidenced": False, "deal_source_title": "Review note",
            "deal_reviewed_utc": "2026-12-01", "deal_notes": "No sale evidence",
            "deal_source_url": "https://example.test/review",
        }])
        bundles = pd.DataFrame([{
            "kind": "single", "bundle": "one", "zone": "Z", "target_mw": 500,
            "total_mw": 123, "n_sites": 1, "anchor_id": "EIA-1", "anchor_name": "Example",
            "anchor_state": "XX", "radius_km": 0, "max_spread_km": 0,
            "grades": "B", "deal_statuses": "unresolved", "illustrative": True,
            "site_ids": "EIA-1", "sites": "Example",
        }])
        with tempfile.TemporaryDirectory() as temporary:
            path = pathlib.Path(temporary) / "bundles.csv"
            bundles.to_csv(path, index=False)
            member = site_data._bundles(path, sites)[0]["members"][0]
        self.assertEqual(member["site_control_status"], "unknown")
        self.assertEqual(member["utility_territory"], "Utility X")
        self.assertEqual(member["load_service_status"], "not_verified")
        self.assertIsNone(member["verified_load_mw"])
        self.assertFalse(member["redevelopment_evidenced"])
        self.assertEqual(member["deal_reviewed_utc"], "2026-12-01")


if __name__ == "__main__":
    unittest.main()

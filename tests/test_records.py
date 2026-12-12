"""Focused regression checks for stage-10 record semantics and evidence."""
import json
import pathlib
import sys
import unittest

import pandas as pd
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from record_helpers import exact_capacity_sum, positive_evidence_signal, threshold_eligibility, valid_capacity, validate_deal_checks, validate_physical_crosswalk, validate_site_facts

class RecordBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # CI validates the committed snapshot without mutating it or requiring
        # ignored raw downloads. Stage 10 is rebuilt separately during research.
        cls.sites = pd.read_csv(ROOT / "data/processed/sites.csv", dtype=str).fillna("")
        cls.provenance = pd.read_csv(ROOT / "data/processed/provenance.csv", dtype=str).fillna("")
        cls.by_id = cls.sites.set_index("site_id")

    def test_exact_complete_unique_field_lineage(self):
        p = self.provenance
        self.assertFalse(p.duplicated(["site_id", "field"]).any())
        evidence = {(r.site_id, r.field): r for r in p.itertuples(index=False)}
        for row in self.sites.itertuples(index=False):
            record = row._asdict()
            for field, value in record.items():
                if field == "site_id" or not value.strip():
                    continue
                item = evidence.get((record["site_id"], field))
                self.assertIsNotNone(item, f"missing provenance for {record['site_id']}.{field}")
                self.assertEqual(value, item.value, f"provenance value mismatch for {record['site_id']}.{field}")
                self.assertTrue(item.source, f"missing source for {record['site_id']}.{field}")
                self.assertTrue(item.rule_id, f"missing rule ID for {record['site_id']}.{field}")
                self.assertTrue(item.input_fields, f"missing inputs for {record['site_id']}.{field}")

    def test_retirement_activity_and_eligibility_are_separate(self):
        lake = self.by_id.loc["EIA-170"]
        self.assertEqual(lake["last_unit_retirement_year"], "2013")
        self.assertEqual(lake["planned_retirement_year"], "2027")
        self.assertEqual(lake["planned_retirement_last_year"], "2027")
        self.assertEqual(lake["retiring_mw_2026_2030"], "552.5")
        self.assertEqual(lake["retired_eligible"], "False")
        self.assertEqual(lake["watchlist_eligible"], "True")
        self.assertEqual(lake["closure_year"], "")

    def test_only_attested_closures_and_load_service_are_populated(self):
        self.assertTrue((self.sites["closure_year"] == "").all())
        self.assertTrue((self.sites["verified_load_mw"] == "").all())
        hawesville = self.by_id.loc["GHGRP-1006853"]
        self.assertEqual(hawesville["capacity_mw_best"], "482.0")
        self.assertEqual(hawesville["capacity_basis"], "psc_filing")
        self.assertEqual(hawesville["owner_current"], "")
        self.assertEqual(hawesville["deal_status"], "acquired")
        fact = self.provenance[(self.provenance.site_id == "GHGRP-1006853") & (self.provenance.field == "capacity_mw_best")].iloc[0]
        self.assertIn("psc.ky.gov", fact.source_url)
        self.assertEqual(fact.source_date, "2026-04-14")
        self.assertEqual(fact.retrieved, "2026-12-12")

    def test_reviewed_crosswalk_keeps_source_ids_and_distinct_property(self):
        two = self.by_id.loc[["EIA-2497", "EIA-8907"]]
        self.assertEqual(set(two.index), {"EIA-2497", "EIA-8907"})
        self.assertEqual(set(two["physical_site_id"]), {"INDIAN-POINT-ENERGY-CENTER"})
        self.assertEqual(two["eia_plant_id"].nunique(), 2)
        self.assertTrue((two["retired_eligible"] == "True").all())
        self.assertEqual(self.provenance.query("site_id in ['EIA-2497','EIA-8907'] and field == 'physical_site_id'").shape[0], 2)

    def test_renewable_factor_provenance_uses_annual_2025_capacity(self):
        renewable = self.sites[self.sites["capacity_factor_2025"] != ""]
        self.assertGreater(len(renewable), 0)
        for site_id in renewable["site_id"]:
            evidence = self.provenance[(self.provenance.site_id == site_id) & (self.provenance.field == "capacity_factor_2025")].iloc[0]
            self.assertIn("3_1_Generator_Y2025.xlsx", evidence.source_file)
            self.assertIn("EIA-923 2025", evidence.source)
            self.assertIn("EIA-860 2025 operable nameplate", evidence.input_fields)

    def test_geojson_retains_unmapped_rows_as_null_geometry(self):
        def reject_nonfinite(value):
            raise AssertionError(f"non-standard JSON constant: {value}")
        with open(ROOT / "data/processed/sites.geojson", encoding="utf-8") as f:
            geo = json.load(f, parse_constant=reject_nonfinite)
        self.assertEqual(len(geo["features"]), len(self.sites))
        null_geometry = [feature for feature in geo["features"] if feature["geometry"] is None]
        self.assertEqual(len(null_geometry), 3)
        for feature in geo["features"]:
            geom = feature["geometry"]
            if geom is None:
                continue
            lon, lat = geom["coordinates"]
            self.assertTrue(-180 <= lon <= 180 and -90 <= lat <= 90)

    def test_unknown_unit_capacity_does_not_become_a_partial_zero_or_total(self):
        source = pd.DataFrame({"plant_id": [1, 1, 2], "mw": [150.0, float("nan"), 75.0]})
        total = exact_capacity_sum(source, "plant_id")
        self.assertTrue(pd.isna(total.loc[1]))
        self.assertEqual(total.loc[2], 75.0)

    def test_explicit_zero_capacity_is_not_confused_with_unknown(self):
        source = pd.DataFrame({"plant_id": [1, 2, 2], "mw": [0.0, 0.0, 50.0]})
        total = exact_capacity_sum(source, "plant_id")
        self.assertEqual(total.loc[1], 0.0)
        self.assertEqual(total.loc[2], 50.0)
        parsed = valid_capacity(pd.Series([0, -1, "not reported"]))
        self.assertEqual(parsed.iloc[0], 0)
        self.assertTrue(pd.isna(parsed.iloc[1]))
        self.assertTrue(pd.isna(parsed.iloc[2]))
        eligible = threshold_eligibility(pd.Series([0.0, float("nan"), 120.0]), [True, True, True])
        self.assertFalse(eligible.iloc[0])
        self.assertTrue(pd.isna(eligible.iloc[1]))
        self.assertTrue(eligible.iloc[2])
        self.assertFalse(threshold_eligibility(pd.Series([None]), [False]).iloc[0])

    def test_malformed_curated_manual_facts_fail_closed(self):
        valid = pd.DataFrame([{
            "site_id": "EIA-1", "field": "status", "value": "retired_full",
            "source_url": "https://example.test/source", "source_title": "Primary source",
            "source_file": "source.pdf", "source_date": "2026-01-02", "reviewed_utc": "2026-01-03",
            "confidence": "B", "notes": "",
        }])
        validate_site_facts(valid, {"status"})
        for column, bad in (("field", "confidence"), ("reviewed_utc", "soon"), ("source_date", "20260102"),
                            ("confidence", "unknown"), ("value", "unknown")):
            malformed = valid.copy()
            malformed.loc[0, column] = bad
            with self.subTest(column=column):
                with self.assertRaises(ValueError):
                    validate_site_facts(malformed, {"status"})

    def test_unreviewed_crosswalk_rows_never_count_and_bad_status_fails(self):
        crosswalk = pd.DataFrame([{
            "site_id": "EIA-1", "physical_site_id": "PROPERTY-1", "review_status": "pending",
            "source_url": "", "source_title": "", "source_date": "", "reviewed_utc": "", "notes": "",
        }])
        self.assertTrue(validate_physical_crosswalk(crosswalk).empty)
        crosswalk.loc[0, "review_status"] = "reviewd"
        with self.assertRaises(ValueError):
            validate_physical_crosswalk(crosswalk)

    def test_malformed_deal_evidence_cannot_establish_a_positive_status(self):
        row = pd.DataFrame([{
            "site_id": "EIA-1", "deal_status": "acquired", "reviewed_utc": "2026-01-03",
            "source_url": "https://example.test/source", "source_title": "Primary source",
            "source_date": "2026-01-02", "notes": "",
        }])
        validate_deal_checks(row, {"acquired", "unresolved"})
        row.loc[0, "reviewed_utc"] = "soon"
        with self.assertRaises(ValueError):
            validate_deal_checks(row, {"acquired", "unresolved"})

    def test_redevelopment_signal_is_positive_only_when_deal_evidence_says_so(self):
        signal = positive_evidence_signal(pd.Series(["redevelopment", "acquired", "unresolved"]), "redevelopment")
        self.assertTrue(signal.iloc[0])
        self.assertTrue(pd.isna(signal.iloc[1]))
        self.assertTrue(pd.isna(signal.iloc[2]))


if __name__ == "__main__":
    unittest.main()

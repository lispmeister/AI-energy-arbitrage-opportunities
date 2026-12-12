import csv
import importlib.util
import json
import pathlib
import tempfile
import unittest

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


summary = load_script("20_summarize")
site_data = load_script("30_build_site_data")
release = load_script("31_validate_release")


def make_sites():
    return pd.DataFrame([
        {"site_id": "EIA-001", "name": "A", "asset_type": "coal", "status": "retired_full", "confidence": "B",
         "capacity_mw_best": 240, "capacity_basis": "retired nameplate", "retired_mw": 240,
         "retiring_mw_2026_2030": None, "operating_mw_remaining": 0, "verified_load_mw": None,
         "lat": 40.0, "lon": -80.0, "state": "PA", "iso_rto": "PJM", "ba_code": "", "ba_is_proxy": False,
         "repower_signal": False, "retired_eligible": True, "watchlist_eligible": False, "physical_site_id": "",
         "nearby_other_eia_count": 0, "deal_status": "unresolved", "deal_reviewed_utc": "2026-01-02",
         "deal_source_url": "https://example.test/a"},
        {"site_id": "EIA-002", "name": "B", "asset_type": "coal", "status": "retired_full", "confidence": "C",
         "capacity_mw_best": 300, "capacity_basis": "retired nameplate", "retired_mw": 300,
         "retiring_mw_2026_2030": None, "operating_mw_remaining": 0, "verified_load_mw": None,
         "lat": 40.1, "lon": -80.1, "state": "PA", "iso_rto": "PJM", "ba_code": "", "ba_is_proxy": False,
         "repower_signal": False, "retired_eligible": True, "watchlist_eligible": False, "physical_site_id": "",
         "nearby_other_eia_count": 0, "deal_status": "retired_confirmed", "deal_reviewed_utc": "2026-01-03",
         "deal_source_url": "https://example.test/b"},
        {"site_id": "EIA-003", "name": "C", "asset_type": "gas", "status": "retired_partial", "confidence": "C",
         "capacity_mw_best": 100, "capacity_basis": "planned retirement nameplate", "retired_mw": 20,
         "retiring_mw_2026_2030": 110, "operating_mw_remaining": 110, "verified_load_mw": None,
         "lat": 41, "lon": -80, "state": "PA", "iso_rto": "PJM", "ba_code": "", "ba_is_proxy": False,
         "repower_signal": False, "retired_eligible": False, "watchlist_eligible": True, "planned_retirement_year": "2027",
         "planned_retirement_last_year": "2030", "last_unit_retirement_year": "2001", "physical_site_id": "",
         "nearby_other_eia_count": 0, "deal_status": "not_checked"},
        {"site_id": "EIA-004", "name": "Unknown geography", "asset_type": "gas", "status": "retired_full", "confidence": "C",
         "capacity_mw_best": None, "capacity_basis": "", "retired_mw": 600,
         "retiring_mw_2026_2030": None, "operating_mw_remaining": 0, "verified_load_mw": None,
         "lat": None, "lon": None, "state": "", "iso_rto": "", "ba_code": "", "ba_is_proxy": False,
         "repower_signal": False, "retired_eligible": True, "watchlist_eligible": False, "physical_site_id": "",
         "nearby_other_eia_count": 0, "deal_status": "not_checked"},
        {"site_id": "EIA-005", "name": "Conflict", "asset_type": "coal", "status": "retired_full", "confidence": "B",
         "capacity_mw_best": 80, "capacity_basis": "retired nameplate", "retired_mw": 80,
         "retiring_mw_2026_2030": None, "operating_mw_remaining": 0, "verified_load_mw": None,
         "lat": 40.05, "lon": -80.05, "state": "PA", "iso_rto": "PJM", "ba_code": "", "ba_is_proxy": False,
         "repower_signal": False, "retired_eligible": False, "watchlist_eligible": False, "physical_site_id": "",
         "nearby_other_eia_count": 1, "nearby_other_eia_ids": "EIA-900", "deal_status": "not_checked"},
    ])


def write_fixture(root):
    processed = root / "processed"
    summary_dir = processed / "summary"
    site_dir = root / "site"
    processed.mkdir(parents=True)
    summary_dir.mkdir()
    site_dir.mkdir()
    d = make_sites()
    d.to_csv(processed / "sites.csv", index=False, lineterminator="\n")
    (processed / "sites.geojson").write_text('{"type":"FeatureCollection","features":[]}\n')
    pd.DataFrame(provenance_rows(d)).to_csv(processed / "provenance.csv", index=False, lineterminator="\n")
    summary.build(processed=processed, summary=summary_dir)
    site_data.build(processed=processed, summary=summary_dir, out=site_dir)
    return processed, summary_dir, site_dir


def provenance_rows(d):
    rows = []
    for _, site in d.iterrows():
        for field, value in site.items():
            if field == "site_id" or value is None or pd.isna(value) or not str(value).strip():
                continue
            rows.append({"site_id": site.site_id, "field": field, "value": str(value), "source": "fixture",
                         "source_file": "fixture.csv", "retrieved": "2026-01-01", "confidence": "B"})
    return rows


class SummaryPipelineTests(unittest.TestCase):
    def test_primary_key_provenance_row_is_exactly_validated(self):
        d = make_sites().iloc[[0]].copy()
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "provenance.csv"
            rows = provenance_rows(d)
            rows.append({"site_id": "EIA-001", "field": "site_id", "value": "EIA-001", "source": "derived",
                         "source_file": "", "retrieved": "2026-01-01", "confidence": "B"})
            pd.DataFrame(rows).to_csv(path, index=False)
            sources, _, provenance = site_data._sources_and_sites(d, path)
            self.assertIn("derived", sources)
            self.assertIn("site_id", set(provenance.field))
            rows[-1]["value"] = "EIA-WRONG"
            pd.DataFrame(rows).to_csv(path, index=False)
            with self.assertRaisesRegex(ValueError, "does not exactly match.*site_id"):
                site_data._sources_and_sites(d, path)

    def test_release_reconciliation_checks_basis_and_full_zone_totals(self):
        with tempfile.TemporaryDirectory() as tmp:
            processed, summary_dir, _ = write_fixture(pathlib.Path(tmp))
            release._validate_summary_reconciliation(processed, summary_dir)

    def test_capacity_basis_unknown_geography_and_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            processed = root / "processed"
            out = processed / "summary"
            processed.mkdir()
            out.mkdir()
            make_sites().to_csv(processed / "sites.csv", index=False, lineterminator="\n")
            make_sites().to_csv(processed / "provenance.csv", index=False, lineterminator="\n")
            stats = summary.build(processed=processed, summary=out)
            self.assertEqual(stats["total_sites"], 5)
            self.assertEqual(stats["sites_with_unknown_capacity_mw"], 1)
            by_iso = pd.read_csv(out / "by_iso_rto.csv", dtype=str, keep_default_na=False)
            self.assertIn("Unmapped", set(by_iso.group))
            bases = stats["capacity_by_basis"]
            self.assertEqual({r["basis"] for r in bases}, {"retired nameplate", "planned retirement nameplate"})
            self.assertNotIn("total_mw", stats)
            retired = pd.read_csv(out / "retired_candidates_100mw.csv", dtype=str, keep_default_na=False)
            watch = pd.read_csv(out / "watchlist_100mw.csv", dtype=str, keep_default_na=False)
            self.assertNotIn("EIA-003", set(retired.site_id))
            self.assertIn("EIA-003", set(watch.site_id))
            combined = pd.read_csv(out / "top_candidates_100mw.csv", dtype=str, keep_default_na=False)
            self.assertIn("EIA-003", set(combined.site_id))

    def test_overlapping_candidate_cohorts_keep_independent_measures(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            processed = root / "processed"
            out = processed / "summary"
            processed.mkdir()
            out.mkdir()
            d = make_sites()
            d.loc[d.site_id.eq("EIA-001"), ["watchlist_eligible", "retiring_mw_2026_2030"]] = [True, 125]
            d.to_csv(processed / "sites.csv", index=False, lineterminator="\n")
            stats = summary.build(processed=processed, summary=out)
            retired = pd.read_csv(out / "retired_candidates_100mw.csv", dtype=str, keep_default_na=False).set_index("site_id")
            watch = pd.read_csv(out / "watchlist_100mw.csv", dtype=str, keep_default_na=False).set_index("site_id")
            combined = pd.read_csv(out / "top_candidates_100mw.csv", dtype=str, keep_default_na=False).set_index("site_id")
            self.assertIn("EIA-001", retired.index)
            self.assertIn("EIA-001", watch.index)
            self.assertEqual(float(retired.loc["EIA-001", "candidate_mw"]), 240.0)
            self.assertEqual(float(watch.loc["EIA-001", "candidate_mw"]), 125.0)
            self.assertEqual(len(combined.loc[["EIA-001"]]), 1)
            self.assertEqual(combined.loc["EIA-001", "candidate_type"], "both")
            self.assertEqual(combined.loc["EIA-001", "candidate_mw"], "")
            self.assertTrue(combined.loc["EIA-001", "retired_candidate_eligible"] in {"True", "true"})
            self.assertTrue(combined.loc["EIA-001", "watchlist_candidate_eligible"] in {"True", "true"})
            self.assertEqual(stats["retired_candidates"]["sites"], 3)
            self.assertEqual(stats["watchlist_candidates"]["sites"], 2)

    def test_bundle_invariants_and_stable_membership(self):
        d = make_sites()
        d = pd.concat([d, pd.DataFrame([{
            "site_id": "EIA-006", "name": "C", "asset_type": "coal", "status": "retired_full", "confidence": "B",
            "retired_mw": 600, "retired_eligible": True, "repower_signal": False, "lat": 40.0, "lon": -80.0,
            "iso_rto": "PJM", "ba_code": "", "ba_is_proxy": False, "nearby_other_eia_count": 0,
            "deal_status": "unresolved", "deal_reviewed_utc": "2026-01-04", "deal_source_url": "https://example.test/c"
        }])], ignore_index=True)
        a = summary.bundle_candidates(d)
        b = summary.bundle_candidates(d.sample(frac=1, random_state=7))
        self.assertEqual(a.to_csv(index=False), b.to_csv(index=False))
        self.assertIn("single", set(a.kind))
        self.assertIn("multisite", set(a.kind))
        singles = a[a.kind == "single"]
        self.assertTrue(singles.site_ids.str.split(";").map(len).eq(1).all())
        multi = a[a.kind == "multisite"]
        self.assertTrue(multi.site_ids.map(lambda ids: all(sid not in {"EIA-006", "EIA-004", "EIA-005"} for sid in ids.split(";"))).all())
        self.assertTrue(multi.anchor_id.isin(multi.site_ids.str.split(";").map(set).explode()).all())
        self.assertTrue(multi.illustrative.all())

    def test_bundle_requires_documented_usable_deal_review(self):
        d = make_sites().iloc[[0]].copy()
        d.loc[:, "retired_mw"] = 600
        d.loc[:, "deal_status"] = "unresolved"
        d.loc[:, "deal_reviewed_utc"] = "2026-01-02"
        d.loc[:, "deal_source_url"] = "https://example.test/review"
        self.assertEqual(len(summary.bundle_candidates(d)), 1)
        for field, value in [("deal_status", "not_checked"), ("deal_status", "acquired"),
                             ("deal_reviewed_utc", ""), ("deal_reviewed_utc", "not-a-date"),
                             ("deal_source_url", ""), ("deal_source_url", "file:///tmp/review")]:
            bad = d.copy()
            bad.loc[:, field] = value
            self.assertEqual(len(summary.bundle_candidates(bad)), 0, (field, value))

    def test_empty_bundle_pool_when_no_candidate_has_documented_review(self):
        d = make_sites().iloc[[0, 1]].copy()
        d.loc[:, "deal_status"] = "not_checked"
        b = summary.bundle_candidates(d)
        self.assertEqual(len(b), 0)
        self.assertIn("n_sites", b.columns)

    def test_empty_bundles_are_typed(self):
        d = make_sites().iloc[[2]].copy()
        b = summary.bundle_candidates(d)
        self.assertEqual(list(b.columns)[0:3], ["kind", "bundle", "zone"])
        self.assertEqual(len(b), 0)

    def test_site_export_exact_years_unknown_pins_provenance_and_revisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, out = write_fixture(pathlib.Path(tmp))
            sites = json.loads((out / "sites.json").read_text())
            row = next(r for r in sites["sites"] if r["id"] == "EIA-003")
            self.assertEqual(row["pr"], "2027")
            self.assertEqual(row["prly"], "2030")
            missing = next(r for r in sites["sites"] if r["id"] == "EIA-004")
            self.assertIsNone(missing["la"])
            self.assertIn("pin_reason", missing)
            self.assertTrue((out / "provenance.csv").exists())
            meta_a = json.loads((out / "meta.json").read_text())
            (out / "sites.json").unlink()
            site_data.build(processed=out.parent / "processed", summary=out.parent / "processed/summary", out=out)
            meta_b = json.loads((out / "meta.json").read_text())
            self.assertEqual(meta_a["input_revision"], meta_b["input_revision"])
            self.assertEqual(meta_a["build_revision"], meta_b["build_revision"])

    def test_site_export_rejects_stale_summaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            processed, summary_dir, out = write_fixture(pathlib.Path(tmp))
            with open(processed / "sites.csv", "a") as f:
                f.write("\n")
            with self.assertRaisesRegex(ValueError, "Summary is stale"):
                site_data.build(processed=processed, summary=summary_dir, out=out)

    def test_site_export_rejects_modified_summary_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, summary_dir, out = write_fixture(pathlib.Path(tmp))
            with open(summary_dir / "by_state.csv", "a") as f:
                f.write("\n")
            with self.assertRaisesRegex(ValueError, "Summary artifact is stale"):
                site_data.build(processed=out.parent / "processed", summary=summary_dir, out=out)

    def test_site_export_rejects_provenance_value_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            processed, summary_dir, out = write_fixture(pathlib.Path(tmp))
            p = pd.read_csv(processed / "provenance.csv", dtype=str, keep_default_na=False)
            p.loc[0, "value"] = "different value"
            p.to_csv(processed / "provenance.csv", index=False, lineterminator="\n")
            summary.build(processed=processed, summary=summary_dir)
            with self.assertRaisesRegex(ValueError, "provenance value does not exactly match"):
                site_data.build(processed=processed, summary=summary_dir, out=out)

    def test_site_export_rejects_incomplete_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            processed, summary_dir, out = write_fixture(pathlib.Path(tmp))
            p = pd.read_csv(processed / "provenance.csv", dtype=str, keep_default_na=False)
            p.loc[0, "source_file"] = ""
            p.to_csv(processed / "provenance.csv", index=False, lineterminator="\n")
            summary.build(processed=processed, summary=summary_dir)
            with self.assertRaisesRegex(ValueError, "Provenance validation failed"):
                site_data.build(processed=processed, summary=summary_dir, out=out)


if __name__ == "__main__":
    unittest.main()

import importlib.util
import pathlib
import tempfile
import unittest
import csv

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("release_validator", ROOT / "scripts/31_validate_release.py")
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)


class ReleaseValidatorTests(unittest.TestCase):
    def test_committed_artifacts_have_exact_provenance_and_valid_site_refs(self):
        # Do not freeze counts or review-file names: new evidence is accepted once
        # the generated snapshot is refreshed. Strict freshness is checked by the
        # release command after the stage-10 snapshot has been regenerated.
        release._validate_published_files()
        release._validate_site_references()
        release._validate_site_point_crosswalk()
        release._validate_outline_record()
        release._validate_exact_provenance()

    def test_csv_lint_accepts_arbitrary_future_review_schema(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = pathlib.Path(temporary) / "review_002.csv"
            path.write_text("site_id,review_status,reviewed_on\nEIA-1,open,2026-12-12\n", encoding="utf-8")
            release._validate_csv(path)

    def test_csv_lint_rejects_truncated_rows(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = pathlib.Path(temporary) / "artifact.csv"
            path.write_text("site_id,name\nEIA-1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "row width"):
                release._validate_csv(path)

    def test_published_bundle_members_require_a_dated_linked_review(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            processed = root / "processed"
            summary = processed / "summary"
            summary.mkdir(parents=True)
            with (processed / "sites.csv").open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=["site_id", "deal_status", "deal_reviewed_utc", "deal_source_url"])
                writer.writeheader()
                writer.writerow({"site_id": "EIA-1", "deal_status": "unresolved", "deal_reviewed_utc": "2026-12-12",
                                 "deal_source_url": "https://example.test/review"})
            with (summary / "bundles_500mw.csv").open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=["site_ids"])
                writer.writeheader()
                writer.writerow({"site_ids": "EIA-1"})
            release._validate_bundle_deal_screens(processed, summary)
            with (processed / "sites.csv").open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=["site_id", "deal_status", "deal_reviewed_utc", "deal_source_url"])
                writer.writeheader()
                writer.writerow({"site_id": "EIA-1", "deal_status": "not_checked", "deal_reviewed_utc": "",
                                 "deal_source_url": ""})
            with self.assertRaisesRegex(ValueError, "lacks an allowed documented deal screen"):
                release._validate_bundle_deal_screens(processed, summary)


if __name__ == "__main__":
    unittest.main()

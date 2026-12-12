import csv
import importlib.util
import pathlib
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts/22_validate_baseline.py"
spec = importlib.util.spec_from_file_location("baseline_validator", SCRIPT)
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


class BaselineValidationTests(unittest.TestCase):
    def test_metrics_and_missing_coverage_are_deterministic(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            refs = root / "refs.csv"
            sites = root / "sites.csv"
            with refs.open("w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["reference_id", "facility_name", "aliases", "expected_class", "independent_lat", "independent_lon", "independent_capacity_mw", "owner_as_reported"])
                w.writerow(["P", "Closed plant", "Closed", "closed_candidate", "", "", "", ""])
                w.writerow(["N", "Active plant", "", "negative_active", "", "", "", ""])
            with sites.open("w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["site_id", "name", "status", "lat", "lon", "capacity_mw_best", "owner_current", "deal_status", "state"])
                w.writerow(["EIA-1", "Closed", "retired_full", "", "", "", "", "not_checked", "XX"])
                w.writerow(["EIA-2", "Active plant", "operating", "", "", "", "", "not_checked", "XX"])
            result = validator.validate(refs, sites)
            self.assertEqual(result["recall"], {"numerator": 1, "denominator": 1})
            self.assertEqual(result["reference_sample_precision"], {"numerator": 1, "denominator": 1})
            self.assertEqual(result["coverage"]["deal_status"], {"present": 0, "total": 2})
            self.assertIsNone(result["location_mean_error_m"])
            self.assertEqual(result["location_comparison_pairs"], 0)


if __name__ == "__main__":
    unittest.main()

import unittest

import numpy as np
import pandas as pd

from scripts.grid import add_ba_proxies, add_grid_context, add_nearby_eia_matches, valid_coordinates


class GridSpatialTests(unittest.TestCase):
    def test_coordinate_predicate_rejects_missing_nonfinite_and_out_of_range(self):
        self.assertTrue(valid_coordinates(47.0, -122.0))
        for pair in [(None, 1), (91, 0), (0, 181), (float("nan"), 2), ("", 3)]:
            self.assertFalse(valid_coordinates(*pair))

    def test_crossing_line_uses_segment_not_vertices(self):
        df = pd.DataFrame([{"site_id": "x", "lat": 0, "lon": 0}])
        lines = [{"properties": {"OBJECTID": 9, "VOLTAGE": 230, "STATUS": "In Service", "SOURCEDATE": "2026-01-01"},
                  "geometry": {"type": "LineString", "coordinates": [[-0.1, 0], [0.1, 0]]}}]
        out = add_grid_context(df, [], lines).iloc[0]
        self.assertAlmostEqual(out.nearest_line_km, 0.0, places=7)
        self.assertEqual(out.nearest_line_feature_id, "9")
        self.assertEqual(out.nearest_line_status, "In Service")
        self.assertEqual(out.nearest_line_source_date, "2026-01-01")
        self.assertEqual(out.nearest_line_voltage_kv, 230)
        self.assertEqual(out.max_line_kv_2km, 230)
        self.assertAlmostEqual(out.nearest_in_service_line_km, 0.0, places=7)
        self.assertTrue(out.grid_corroborated)

    def test_inactive_nearest_line_is_not_grid_corroboration(self):
        df = pd.DataFrame([{"site_id": "x", "lat": 0, "lon": 0}])
        lines = [{"properties": {"OBJECTID": 9, "VOLTAGE": 230, "STATUS": "INACTIVE"},
                  "geometry": {"type": "LineString", "coordinates": [[-0.001, 0], [0.001, 0]]}}]
        out = add_grid_context(df, [], lines).iloc[0]
        self.assertAlmostEqual(out.nearest_line_km, 0.0, places=7)
        self.assertTrue(pd.isna(out.nearest_in_service_line_km))
        self.assertFalse(out.grid_corroborated)

    def test_repeated_publisher_id_keeps_segment_status_and_voltage_order_independent(self):
        df = pd.DataFrame([{"site_id": "x", "lat": 0, "lon": 0}])
        lines = [
            {"properties": {"ID": "shared", "VOLTAGE": 69, "STATUS": "NOT AVAILABLE"},
             "geometry": {"type": "LineString", "coordinates": [[-0.01, 0.001], [0.01, 0.001]]}},
            {"properties": {"ID": "shared", "VOLTAGE": 230, "STATUS": "NOT AVAILABLE"},
             "geometry": {"type": "LineString", "coordinates": [[-0.01, -0.001], [0.01, -0.001]]}},
            {"properties": {"ID": "shared", "VOLTAGE": 345, "STATUS": "IN SERVICE"},
             "geometry": {"type": "LineString", "coordinates": [[-0.01, 0.02], [0.01, 0.02]]}},
        ]
        forward = add_grid_context(df, [], lines).iloc[0]
        reverse = add_grid_context(df, [], list(reversed(lines))).iloc[0]
        for out in (forward, reverse):
            self.assertEqual(out.nearest_line_feature_id, "shared")
            self.assertEqual(out.nearest_line_status, "NOT AVAILABLE")
            self.assertAlmostEqual(out.nearest_in_service_line_km, 2 * np.pi * 6371.0088 * 0.02 / 360, places=2)
            self.assertFalse(out.grid_corroborated)
            self.assertEqual(out.max_line_kv_2km, 230)
            self.assertEqual(out.line_feature_ids_2km, "shared")
        self.assertEqual(forward.nearest_line_status, reverse.nearest_line_status)
        self.assertEqual(forward.nearest_in_service_line_km, reverse.nearest_in_service_line_km)

    def test_tied_voltage_unknown_is_ambiguous_and_ids_are_stable(self):
        df = pd.DataFrame([{"site_id": "x", "lat": 0, "lon": 0}])
        lines = [
            {"properties": {"OBJECTID": 8, "VOLTAGE": 115}, "geometry": {"type": "LineString", "coordinates": [[-0.01, 0.001], [0.01, 0.001]]}},
            {"properties": {"OBJECTID": 3, "VOLTAGE": 230}, "geometry": {"type": "LineString", "coordinates": [[-0.01, -0.001], [0.01, -0.001]]}},
            {"properties": {"OBJECTID": 1}, "geometry": {"type": "LineString", "coordinates": [[-0.01, 0.001], [0.01, 0.001]]}},
        ]
        out = add_grid_context(df, [], lines).iloc[0]
        self.assertEqual(out.nearest_line_feature_id, "1")
        self.assertTrue(out.nearest_line_voltage_ambiguous)
        self.assertTrue(pd.isna(out.nearest_line_voltage_kv))
        self.assertEqual(out.line_feature_ids_2km, "1;3;8")

    def test_missing_coordinates_produce_null_spatial_measurements(self):
        df = pd.DataFrame([{"site_id": "missing", "lat": 91, "lon": 0}])
        out = add_grid_context(df, [], []).iloc[0]
        self.assertFalse(out.geo_coordinates_valid)
        self.assertTrue(pd.isna(out.nearest_line_km))
        self.assertTrue(pd.isna(out.nearest_sub_km))

    def test_sentinel_substation_names_remain_blank(self):
        df = pd.DataFrame([{"site_id": "x", "lat": 0, "lon": 0}])
        substations = [{"properties": {"OBJECTID": 1, "NAME": "UNKNOWN", "LATITUDE": 0, "LONGITUDE": 0}}]
        out = add_grid_context(df, substations, []).iloc[0]
        self.assertEqual(out.nearest_sub_name, "")

    def test_nearby_eia_conflicts_keep_ids_and_do_not_self_match(self):
        df = pd.DataFrame([{"site_id": "EIA-10", "eia_plant_id": 10, "lat": 40, "lon": -100}])
        src = pd.DataFrame([
            {"plant_id": 10, "lat": 40, "lon": -100, "status": "Retired"},
            {"plant_id": 11, "lat": 40, "lon": -100, "status": "Operating"},
            {"plant_id": 12, "lat": 40, "lon": -100.0005, "status": "Planned"},
            {"plant_id": 13, "lat": 40, "lon": -100.01, "status": "Operating"},
        ])
        out = add_nearby_eia_matches(df, src).iloc[0]
        self.assertEqual(out.nearby_other_eia_ids, "11;12")
        self.assertEqual(out.nearby_other_eia_count, 2)
        self.assertEqual(out.nearby_other_eia_nearest_eia_id, "11")
        self.assertEqual(out.nearby_other_eia_statuses, "11:Operating;12:Planned")

    def test_ba_proxy_uses_only_valid_donors_and_is_restricted(self):
        df = pd.DataFrame([
            {"site_id": "GHGRP-1", "asset_type": "2_aluminum_smelter", "lat": 40, "lon": -100, "ba_code": "", "eia_plant_id": ""},
            {"site_id": "GHGRP-2", "asset_type": "7_chemical_chlor_alkali", "lat": None, "lon": None, "ba_code": ""},
            {"site_id": "EIA-3", "asset_type": "1_coal_plant", "lat": 40, "lon": -100, "ba_code": "", "eia_plant_id": "3"},
            {"site_id": "GHGRP-4", "asset_type": "2_aluminum_smelter", "lat": 40, "lon": -100, "ba_code": "PJM", "eia_plant_id": ""},
        ])
        src = pd.DataFrame([
            {"plant_id": 20, "lat": 40, "lon": -100.001, "ba_code": "MISO"},
            {"plant_id": 21, "lat": 40, "lon": -100.001, "ba_code": "PJM"},
            {"plant_id": 22, "lat": 40, "lon": -100, "ba_code": "nan"},
        ])
        out = add_ba_proxies(df, src)
        self.assertEqual(out.iloc[0].ba_proxy_outcome, "ambiguous_donor")
        self.assertEqual(out.iloc[0].ba_proxy_donor_site_id, "")
        self.assertEqual(out.iloc[0].ba_proxy_code, "")
        self.assertEqual(out.iloc[1].ba_proxy_outcome, "missing_coordinates")
        self.assertEqual(out.iloc[2].ba_proxy_outcome, "ineligible")
        self.assertEqual(out.iloc[3].ba_proxy_outcome, "not_needed")

    def test_conflicting_ba_source_rows_are_not_used_as_proxy_donors(self):
        df = pd.DataFrame([{
            "site_id": "GHGRP-1", "asset_type": "2_aluminum_smelter", "lat": 40, "lon": -100,
            "ba_code": "", "eia_plant_id": "",
        }])
        source = pd.DataFrame([
            {"plant_id": 20, "lat": 40, "lon": -100.001, "ba_code": "MISO"},
            {"plant_id": 20, "lat": 40, "lon": -100.001, "ba_code": "PJM"},
        ])
        out = add_ba_proxies(df, source).iloc[0]
        self.assertEqual(out.ba_proxy_outcome, "no_donor")
        self.assertEqual(out.ba_proxy_code, "")

    def test_equally_near_donors_with_different_ba_codes_are_ambiguous(self):
        df = pd.DataFrame([{
            "site_id": "GHGRP-1", "asset_type": "2_aluminum_smelter", "lat": 40, "lon": -100,
            "ba_code": "", "eia_plant_id": "",
        }])
        source = pd.DataFrame([
            {"plant_id": 20, "lat": 40, "lon": -100.001, "ba_code": "MISO"},
            {"plant_id": 21, "lat": 40, "lon": -100.001, "ba_code": "PJM"},
        ])
        out = add_ba_proxies(df, source).iloc[0]
        self.assertEqual(out.ba_proxy_outcome, "ambiguous_donor")
        self.assertEqual(out.ba_proxy_code, "")


if __name__ == "__main__":
    unittest.main()

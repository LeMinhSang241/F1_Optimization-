import importlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

try:
    import pandas as pd
except ImportError:
    pd = None

from thanh_vien_1_algorithm_ga.src.data.fastf1_loader import FastF1DataLoader


class TestFastF1OptionalImport(unittest.TestCase):
    def test_import_and_constructor_need_no_optional_packages_or_cache(self):
        with tempfile.TemporaryDirectory() as root:
            path = str(Path(root) / "not-created")
            code = textwrap.dedent(f"""
                import sys
                from pathlib import Path
                from thanh_vien_1_algorithm_ga.src.data.fastf1_loader import FastF1DataLoader
                loader = FastF1DataLoader({path!r})
                assert 'pandas' not in sys.modules
                assert 'numpy' not in sys.modules
                assert 'fastf1' not in sys.modules
                assert not Path({path!r}).exists()
            """)
            outcome = subprocess.run([sys.executable, "-S", "-c", code],
                cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True)
            self.assertEqual(outcome.returncode, 0, outcome.stdout + outcome.stderr)

    def test_load_gives_actionable_optional_dependency_error(self):
        loader = FastF1DataLoader()
        with patch("importlib.import_module", side_effect=ImportError("missing")):
            with self.assertRaisesRegex(RuntimeError, "optional.*install"):
                loader.load_race_laps(2023, "Monza")
        self.assertIsNone(loader._fastf1)
        with self.assertRaises(ValueError):
            loader.load_race_laps(True, "Monza")
        with self.assertRaises(ValueError):
            loader.load_race_laps(2023, " ")


@unittest.skipIf(pd is None, "pandas is optional; install the data extra for table tests")
class TestFastF1Cleaning(unittest.TestCase):
    def setUp(self):
        self.loader = FastF1DataLoader()

    def frame(self):
        n = 10
        result = pd.DataFrame({"Driver": ["AAA"] * n, "LapNumber": range(1, n + 1),
            "LapTime": pd.to_timedelta([90, 90, 110, 90, 90, 90, 90, 90, 90, 90], unit="s"),
            "Compound": ["MEDIUM"] * n, "TyreLife": range(1, n + 1),
            "TrackStatus": ["1"] * n, "PitInTime": pd.Series([pd.NaT] * n, dtype="timedelta64[ns]"),
            "PitOutTime": pd.Series([pd.NaT] * n, dtype="timedelta64[ns]"),
            "IsAccurate": [True] * n, "Deleted": [False] * n})
        result.loc[3, "TrackStatus"] = "12"
        result.loc[4, "PitInTime"] = pd.Timedelta(seconds=100)
        result.loc[5, "PitOutTime"] = pd.Timedelta(seconds=100)
        result.loc[6, "IsAccurate"] = False
        result.loc[7, "Deleted"] = True
        result.loc[8, "Compound"] = "INTERMEDIATE"
        result.loc[9, "TyreLife"] = 0
        result.attrs["provenance"] = {"source": "mock:timing", "quality": "synthetic"}
        return result

    def test_filters_and_107_percent_cutoff_without_input_mutation(self):
        raw = self.frame()
        before = raw.copy(deep=True)
        cleaned, report = self.loader.clean_race_laps(raw, return_report=True)
        self.assertEqual(cleaned["LapNumber"].tolist(), [1, 2])
        self.assertEqual(cleaned["Compound"].tolist(), ["Medium", "Medium"])
        self.assertEqual(cleaned["LapTimeSeconds"].tolist(), [90, 90])
        self.assertEqual(report["status"], "cleaned")
        self.assertEqual(sum(report["excluded_counts"].values()), len(raw) - len(cleaned))
        self.assertEqual(report["excluded_counts"]["above_group_median_cutoff"], 1)
        pd.testing.assert_frame_equal(raw, before)
        self.assertEqual(cleaned.attrs["provenance"], raw.attrs["provenance"])
        self.assertEqual(cleaned.attrs["cleaning_report"], report)
        self.assertEqual(self.loader.last_cleaning_report, report)

    def test_partial_schema_and_mixed_numeric_time_are_disclosed(self):
        raw = pd.DataFrame({"LapTime": [90, "91", "0 days 00:01:32", "bad", -2, float("inf")],
            "Compound": ["soft"] * 6, "TyreLife": [1, 2, 3, 4, 5, 6]})
        cleaned = self.loader.clean_race_laps(raw)
        self.assertEqual(cleaned["LapTimeSeconds"].tolist(), [90, 91, 92])
        report = cleaned.attrs["cleaning_report"]
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["checks"]["non_pit"], "unverified_missing_columns")
        self.assertEqual(report["checks"]["green_track"], "unverified_missing_columns")
        self.assertEqual(report["excluded_counts"]["invalid_lap_time"], 3)

    def test_nullable_unknown_flags_duplicates_and_per_driver_cutoff(self):
        raw = pd.DataFrame({"Driver": ["A", "A", "A", "A", "B", "B", "B"],
            "LapNumber": [1, 1, 2, 3, 1, 2, 3], "LapTime": [90, 90, 90, 91, 120, 120, 121],
            "Compound": ["SOFT"] * 7, "TyreLife": [1, 1, 2, 3, 1, 2, 3],
            "TrackStatus": [1, "1", "1.0", None, 1.0, "1", "1"],
            "PitInTime": [None] * 7, "PitOutTime": [None] * 7,
            "IsAccurate": [True] * 7, "Deleted": [False] * 7})
        cleaned = self.loader.clean_race_laps(raw)
        self.assertEqual(len(cleaned), 5)
        self.assertEqual(cleaned.attrs["cleaning_report"]["excluded_counts"]["duplicate_driver_lap"], 1)
        nullable = pd.DataFrame({"LapTime": pd.Series([90, 91, 92], dtype="Int64"),
            "Compound": ["HARD"] * 3, "TyreLife": pd.Series([1, pd.NA, 3], dtype="Int64")})
        self.assertEqual(len(self.loader.clean_race_laps(nullable)), 2)

    def test_exact_green_filter_rejects_sc_vsc_and_combined_flags(self):
        statuses = ["1", 1, " 1 ", "4", "6", "7", "14", "12", "167", None]
        raw = pd.DataFrame({"LapTime": [90] * len(statuses), "Compound": ["MEDIUM"] * len(statuses),
                            "TyreLife": [1] * len(statuses), "TrackStatus": statuses})
        clean = self.loader.clean_race_laps(raw)
        self.assertEqual(len(clean), 3)
        self.assertEqual(clean.attrs["cleaning_report"]["excluded_counts"]["non_green_or_unknown_status"], 7)

    def test_empty_required_schema_and_invalid_controls(self):
        raw = pd.DataFrame({"LapTime": pd.Series([], dtype="timedelta64[ns]"),
                            "Compound": [], "TyreLife": []})
        result = self.loader.clean_race_laps(raw)
        self.assertTrue(result.empty)
        self.assertEqual(result.attrs["cleaning_report"]["status"], "empty")
        with self.assertRaisesRegex(ValueError, "missing required"):
            self.loader.clean_race_laps(pd.DataFrame({"LapTime": [90]}))
        for ratio in (1, False, float("nan")):
            with self.assertRaises(ValueError):
                self.loader.clean_race_laps(raw, outlier_ratio=ratio)


@unittest.skipIf(pd is None, "pandas is optional; install data extra for timing tests")
class TestFastF1PitAndProvider(unittest.TestCase):
    def pit_table(self):
        table = pd.DataFrame({"Driver": ["A"] * 6, "LapNumber": [1, 2, 3, 4, 5, 6],
            "LapTime": pd.to_timedelta([90, 90, 110, 120, 90, 90], unit="s"),
            "Compound": ["MEDIUM"] * 6, "TyreLife": [1, 2, 3, 1, 2, 3],
            "PitInTime": [pd.NaT, pd.NaT, pd.Timedelta(seconds=300), pd.NaT, pd.NaT, pd.NaT],
            "PitOutTime": [pd.NaT, pd.NaT, pd.NaT, pd.Timedelta(seconds=302), pd.NaT, pd.NaT],
            "TrackStatus": ["1"] * 6, "IsAccurate": [True] * 6, "Deleted": [False] * 6})
        table.attrs["provenance"] = {"source": "mock:pit_timing", "quality": "synthetic"}
        return table

    def test_pit_loss_paired_driver_samples_not_clipped(self):
        loader = FastF1DataLoader()
        table = self.pit_table()
        before = table.copy(deep=True)
        self.assertEqual(loader.calculate_pit_loss(table), 50)
        report = loader.calculate_pit_loss(table, return_report=True)
        self.assertEqual(report["status"], "estimated")
        self.assertEqual(report["sample_count"], 1)
        self.assertEqual(report["pit_loss_s"], 50)
        self.assertEqual(report["estimated_pit_loss_s"], 50)
        self.assertFalse(report["fallback_used"])
        self.assertEqual(report["samples"][0]["in_lap"], 3)
        self.assertEqual(report["samples"][0]["out_lap"], 4)
        self.assertEqual(report["provenance"], table.attrs["provenance"])
        pd.testing.assert_frame_equal(table, before)
        json.dumps(report, allow_nan=False)

    def test_no_silent_fallback_or_cross_driver_nonadjacent_pairs(self):
        loader = FastF1DataLoader()
        table = self.pit_table()
        table.loc[3, "Driver"] = "B"
        self.assertTrue(math.isnan(loader.calculate_pit_loss(table)))
        report = loader.calculate_pit_loss(table, return_report=True)
        self.assertIsNone(report["pit_loss_s"])
        self.assertEqual(report["status"], "insufficient_data")
        self.assertEqual(report["sample_count"], 0)
        explicit = loader.calculate_pit_loss(table, return_report=True, fallback=22)
        self.assertEqual(explicit["status"], "fallback")
        self.assertEqual(explicit["pit_loss_s"], 22)
        self.assertIsNone(explicit["estimated_pit_loss_s"])
        self.assertTrue(explicit["fallback_used"])
        table = self.pit_table()
        table.loc[3, "LapNumber"] = 8
        self.assertTrue(math.isnan(loader.calculate_pit_loss(table)))
        missing = loader.calculate_pit_loss(table.drop(columns=["PitOutTime"]), return_report=True)
        self.assertEqual(missing["status"], "insufficient_data")
        self.assertIn("PitOutTime", missing["warnings"][0])
        with self.assertRaises(ValueError):
            loader.calculate_pit_loss(table, fallback=float("inf"))

    def test_sc_vsc_and_deleted_pit_laps_not_used(self):
        for status in ("4", "6", "7", "14"):
            table = self.pit_table()
            table.loc[2, "TrackStatus"] = status
            with self.subTest(status=status):
                report = FastF1DataLoader().calculate_pit_loss(table, return_report=True)
                self.assertEqual(report["sample_count"], 0)
        table = self.pit_table()
        table.loc[3, "Deleted"] = True
        self.assertEqual(FastF1DataLoader().calculate_pit_loss(table, return_report=True)["sample_count"], 0)
        table = self.pit_table()
        table.loc[[2, 3], "IsAccurate"] = False
        self.assertEqual(FastF1DataLoader().calculate_pit_loss(table, return_report=True)["sample_count"], 1)

    def test_nonpositive_pit_proxy_is_disclosed_not_clipped(self):
        table = self.pit_table()
        table.loc[[2, 3], "LapTime"] = pd.Timedelta(seconds=85)
        report = FastF1DataLoader().calculate_pit_loss(table, return_report=True)
        self.assertEqual(report["candidate_pair_count"], 1)
        self.assertEqual(report["rejected_nonpositive_count"], 1)
        self.assertEqual(report["status"], "insufficient_data")

    def test_mock_provider_cache_load_and_provenance_no_network(self):
        table = self.pit_table()
        session = SimpleNamespace(laps=table, load=Mock())
        provider = SimpleNamespace(__version__="test-0", Cache=SimpleNamespace(enable_cache=Mock()),
                                   get_session=Mock(return_value=session))
        real_import = importlib.import_module
        def import_mock(name):
            return provider if name == "fastf1" else real_import(name)
        with tempfile.TemporaryDirectory() as root:
            cache = Path(root) / "cache"
            loader = FastF1DataLoader(str(cache))
            self.assertFalse(cache.exists())
            with patch("importlib.import_module", side_effect=import_mock):
                first = loader.load_race_laps(2023, "Mock GP")
                second = loader.load_race_laps(2023, "Mock GP")
            self.assertTrue(cache.exists())
            provider.Cache.enable_cache.assert_called_once_with(str(cache))
            session.load.assert_called_with(telemetry=False, laps=True, weather=True)
            self.assertIsNot(first, table)
            self.assertEqual(first.attrs["provenance"]["provider_version"], "test-0")
            self.assertEqual(first.attrs["provenance"]["data_kind"], "race_lap_timing")
            self.assertEqual(first.attrs["provenance"]["table_checksum_sha256"],
                             second.attrs["provenance"]["table_checksum_sha256"])
            first.iloc[0, first.columns.get_loc("TyreLife")] = 999
            self.assertEqual(table.iloc[0]["TyreLife"], 1)

    def test_mock_telemetry_is_raw_with_selection_provenance(self):
        telemetry = pd.DataFrame({"X": [100, 102], "Y": [10, 11], "Speed": [200, 202]})
        lap = Mock()
        lap.get.return_value = 7
        lap.get_telemetry.return_value = telemetry
        laps = Mock()
        laps.pick_drivers.return_value.pick_fastest.return_value = lap
        session = SimpleNamespace(laps=laps, load=Mock())
        loader = FastF1DataLoader()
        loader._fastf1 = SimpleNamespace(__version__="test", get_session=Mock(return_value=session))
        loader._cache_enabled = True
        result = loader.load_lap_telemetry(2023, "Mock GP", "AAA")
        pd.testing.assert_frame_equal(result, telemetry)
        provenance = result.attrs["provenance"]
        self.assertEqual(provenance["selection"]["driver"], "AAA")
        self.assertEqual(provenance["selection"]["selection_method"], "fastest_available")
        self.assertEqual(provenance["selection"]["lap_number"], 7)
        self.assertEqual(provenance["data_kind"], "single_lap_raw_telemetry")
        self.assertIn("no coordinate calibration", provenance["assumptions"][1])
        session.load.assert_called_once_with(telemetry=True, laps=True, weather=False)
        with self.assertRaises(ValueError):
            loader.load_lap_telemetry(2023, "Mock", "AAA", lap_number=False)

    def test_explicit_telemetry_lap_and_missing_selection(self):
        telemetry = pd.DataFrame({"Speed": [123]})
        lap = SimpleNamespace(get_telemetry=lambda: telemetry)
        class Selection:
            iloc = [lap]
            def __len__(self):
                return 1
        driver_laps = Mock()
        driver_laps.pick_laps.return_value = Selection()
        laps = Mock()
        laps.pick_drivers.return_value = driver_laps
        session = SimpleNamespace(laps=laps, load=Mock())
        loader = FastF1DataLoader()
        loader._fastf1 = SimpleNamespace(get_session=Mock(return_value=session))
        loader._cache_enabled = True
        result = loader.load_lap_telemetry(2024, "Mock", "AAA", lap_number=9)
        self.assertEqual(result.attrs["provenance"]["selection"]["lap_number"], 9)
        self.assertEqual(result.attrs["provenance"]["selection"]["selection_method"], "explicit_lap")
        driver_laps.pick_laps.assert_called_once_with(9)
        driver_laps.pick_laps.return_value = []
        with self.assertRaisesRegex(ValueError, "exactly one"):
            loader.load_lap_telemetry(2024, "Mock", "AAA", lap_number=9)


if __name__ == "__main__":
    unittest.main()

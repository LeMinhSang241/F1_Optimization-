import unittest
from unittest.mock import patch

from f1lab.experiments.statistics import compare_paired, summarize_samples, summarize_results, compare_runs, holm_adjust
from f1lab.experiments.plots import render_plot, KINDS


class TestStatistics(unittest.TestCase):
    def test_equal_results_are_not_fabricated_significance(self):
        result = compare_paired([1, 2, 3], [1, 2, 3])
        self.assertIsNone(result["p_value"])
        self.assertEqual(result["reason"], "all_differences_within_tolerance")

    def test_test_failure_is_recorded_not_replaced_with_small_pvalue(self):
        with patch("f1lab.experiments.statistics.stats.wilcoxon", side_effect=ValueError("bad data")):
            result = compare_paired([2, 4], [1, 2])
        self.assertIsNone(result["p_value"])
        self.assertEqual(result["reason"], "bad data")

    def test_missing_nonfinite_pairs_are_not_silently_dropped(self):
        for a, b in (([1, 2], [1]), ([float("nan"), 2], [1, 2])):
            with self.assertRaises(ValueError):
                compare_paired(a, b)
        self.assertIsNone(compare_paired([1], [2])["p_value"])

    def test_ci_reports_sample_count_and_singleton_uncertainty(self):
        result = summarize_samples([1, 2, 3, 4])
        self.assertEqual(result["sample_count"], 4)
        self.assertLess(result["mean_ci"][0], result["mean"])
        self.assertGreater(result["mean_ci"][1], result["mean"])
        self.assertIsNone(summarize_samples([2])["mean_ci"])


class TestResultStatistics(unittest.TestCase):
    def rows(self):
        return [{"id": f"{solver}-{seed}", "solver": solver, "cohort_id": "track-a", "optimizer_seed": seed,
                 "environment_seed": 42, "status": "completed", "race_time_s": 100 + seed + offset,
                 "runtime_s": .1, "evaluation_count": 20, "violations": []}
                for solver, offset in (("daga", 0), ("sga", 2)) for seed in (1, 2, 3)]

    def test_missing_and_failed_denominators_block_cohort_rank(self):
        cases = self.rows()
        runs = [dict(row) for row in cases[:-1]]
        runs[0].update(status="dnf", race_time_s=None)
        summary = summarize_results(runs, cases=cases)
        self.assertEqual(summary["requested_count"], 6)
        self.assertEqual(summary["successful_count"], 4)
        self.assertEqual(summary["missing_count"], 1)
        self.assertEqual(summary["dnf_count"], 1)
        self.assertFalse(summary["complete"])
        self.assertTrue(all(not group["eligible_for_ranking"] and group["rank"] is None for group in summary["groups"]))
        comparison = compare_runs(runs, cases=cases)[0]
        self.assertEqual(comparison["requested_pair_count"], 3)
        self.assertEqual(comparison["matched_successful_pair_count"], 1)
        self.assertEqual(comparison["missing_pair_count"], 2)
        self.assertIsNone(comparison["p_value"])
        self.assertEqual(comparison["reason"], "incomplete_or_failed_pairs")

    def test_finite_completed_requirement_and_duplicate_detection(self):
        rows = self.rows()
        rows[0]["race_time_s"] = float("nan")
        summary = summarize_results(rows, cases=rows)
        self.assertEqual(summary["invalid_count"], 1)
        self.assertEqual(summary["successful_count"], 5)
        with self.assertRaises(ValueError):
            summarize_results(rows + [rows[0]])

    def test_holm_and_paired_effects_and_environment_blocks(self):
        self.assertEqual(holm_adjust([.01, None, .04, .03]), [.03, None, .06, .06])
        rows = self.rows()
        for row in rows:
            row["environment_seed"] = row["optimizer_seed"] % 2
        comparison = compare_runs(rows, cases=rows)[0]
        self.assertEqual(comparison["pair_count"], 2)
        self.assertEqual(comparison["matched_successful_pair_count"], 3)
        self.assertEqual(comparison["inference_unit"], "environment_block_mean")
        self.assertIn(comparison["rank_biserial_correlation"], (-1, 1))
        self.assertIsNotNone(comparison["adjusted_p_value"])

    def test_ties_use_tolerance_and_static_seed_labels_do_not_narrow_ci(self):
        rows = self.rows()
        for row in rows:
            row["model_mode"] = "analytical"
            row["race_time_s"] = 100 + row["optimizer_seed"] + (4e-10 if row["solver"] == "sga" else 0)
        duplicates = [{**row, "id": row["id"] + "-env", "environment_seed": 43} for row in rows]
        summary = summarize_results(rows + duplicates, cases=rows + duplicates)
        self.assertEqual({group["rank"] for group in summary["groups"]}, {1.5})
        for group in summary["groups"]:
            self.assertEqual(group["race_time"]["sample_count"], 6)
            self.assertEqual(group["race_time"]["independent_sample_count"], 3)
        comparison = compare_runs(rows + duplicates, cases=rows + duplicates)[0]
        self.assertEqual(comparison["pair_count"], 3)
        self.assertIsNone(comparison["p_value"])
        self.assertEqual(comparison["reason"], "all_differences_within_tolerance")

    def test_no_cross_track_raw_seconds_average(self):
        rows = self.rows()
        other = [{**row, "id": "b-" + row["id"], "cohort_id": "track-b", "race_time_s": row["race_time_s"] * 100}
                 for row in rows]
        summary = summarize_results(rows + other, cases=rows + other)
        self.assertEqual(summary["cohort_count"], 2)
        self.assertEqual(len(summary["groups"]), 4)
        self.assertEqual({entry["mean_rank"] for entry in summary["cross_cohort"]}, {1, 2})
        self.assertNotIn("mean", summary)

    def test_plot_raw_row_normalization_sweep_axis_and_resource_caps(self):
        try:
            import matplotlib
        except ImportError:
            self.skipTest("optional matplotlib missing")
        rows = self.rows()
        svg = render_plot(rows, "distribution", "svg", cases=rows)
        self.assertNotIn(b"No finite successful timings", svg)
        cold = [{**row, "scenario": {"model_mode": "analytical", "track_id": "monza", "temperature_c": 20}} for row in rows]
        hot = [{**row, "id": "hot-" + row["id"], "cohort_id": "track-hot", "race_time_s": row["race_time_s"] + 4,
                "scenario": {"model_mode": "analytical", "track_id": "monza", "temperature_c": 40}} for row in rows]
        svg = render_plot(cold + hot, "sensitivity", "svg", cases=cold + hot)
        self.assertIn(b"temperature_c (actual scenario values)", svg)
        self.assertNotIn(b"No numeric scenario sweep", svg)
        too_many = [{**rows[0], "id": f"row-{i}", "cohort_id": f"cohort-{i}"} for i in range(41)]
        with self.assertRaisesRegex(ValueError, "40"):
            render_plot(too_many, cases=too_many)

    def test_plot_formats_and_every_kind_no_invented_telemetry(self):
        rows = self.rows()
        try:
            import matplotlib
        except ImportError:
            self.skipTest("optional matplotlib missing")
        for kind in KINDS:
            data = render_plot(rows, kind, "svg", cases=rows)
            self.assertIn(b"<svg", data)
            if kind in {"wear", "speed"}:
                self.assertIn(b"No recorded telemetry", data)
        png = render_plot(rows, "distribution", "png", cases=rows)
        self.assertTrue(png.startswith(b"\x89PNG"))
        with self.assertRaises(ValueError):
            render_plot(rows, "fake")


if __name__ == "__main__":
    unittest.main()
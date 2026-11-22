import unittest
from unittest.mock import patch

from f1lab.experiments.statistics import compare_paired, summarize_samples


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


if __name__ == "__main__":
    unittest.main()
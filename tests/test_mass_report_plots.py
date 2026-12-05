"""Pure checks for primary figure row selection; no simulations or new inference."""

import importlib.util
import json
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("mass_report_plots", Path(__file__).resolve().parents[1] / "scripts/plot_mass_report.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def row(seed, budget, value, status="completed"):
    return {"campaign_id": "campaign-a", "cohort_id": "condition-a", "solver": "daga", "track_id": "monza",
            "optimizer_seed": str(seed), "environment_seed": "1", "objective_value": str(value),
            "status": status, "is_successful": str(status == "completed"),
            "stage_ids": json.dumps(["distance_budget_response"]),
            "optimizer_configuration": json.dumps({"evaluation_budget": budget})}


class TestPrimaryFigures(unittest.TestCase):
    def test_budget_pairs_keep_seed_and_condition_and_sign(self):
        rows = [row(1, 100, 10), row(1, 400, 9), row(2, 100, 9), row(2, 400, 10),
                row(3, 100, 10), row(3, 400, 10)]
        pairs = module.budget_pairs(rows, 100, 400)
        self.assertEqual([x["outcome"] for x in pairs], ["improved", "worse", "tie"])
        self.assertEqual([x["delta_s"] for x in pairs], [-1, 1, 0])

    def test_missing_and_failed_are_not_invented_pairs(self):
        self.assertEqual(module.budget_pairs([row(1, 100, 10)], 100, 400), [])
        self.assertEqual(module.budget_pairs([row(1, 100, 10), row(1, 400, 9, "failed")], 100, 400), [])

    def test_duplicates_rejected_and_nonfinite_not_plotted(self):
        with self.assertRaises(ValueError):
            module.budget_pairs([row(1, 100, 10), row(1, 100, 10)], 100, 400)
        with self.assertRaises(ValueError):
            module._float({"x": "nan"}, "x")


if __name__ == "__main__":
    unittest.main()

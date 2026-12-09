from dataclasses import replace
import itertools
import unittest

from f1lab.config import load_model_profile
from f1lab.models.tyre import AnalyticalTyreModel
from f1lab.schemas import COMPOUNDS, RuleConfig
from f1lab.strategy.dp import AnalyticalDPSolver
from f1lab.strategy.evaluators import AnalyticalEvaluator


class TestEvaluator(unittest.TestCase):
    def test_nominal_regression_and_detailed_accounting(self):
        sim = AnalyticalEvaluator(traffic_penalty=.75)
        strategy = [("Medium", 20), ("Soft", 14), ("Medium", 19)]
        fast, _ = sim.evaluate_strategy(strategy)
        detailed, details = sim.evaluate_strategy(strategy, detailed=True)
        self.assertAlmostEqual(fast, 4497.997 + 1.5, places=8)
        self.assertAlmostEqual(fast, detailed, places=8)
        self.assertAlmostEqual(sum(details["lap_times"]) + details["pit_time_loss"]
                               + details["traffic_loss"], details["race_time"], places=8)
        self.assertAlmostEqual(details["lap_records"][-1]["elapsed_time"], details["race_time"], places=8)
        self.assertTrue(details["is_valid"])

    def test_malformed_strategy_is_rejected_not_scored_as_a_fast_car(self):
        sim = AnalyticalEvaluator()
        for strategy in ([], None, [("Soft", -1)], [("Soft", 0)], [("Soft", True)],
                         [("Soft", 2.5)], [("Soft", float("nan"))], [("Wet", 53)], [("Soft",)]):
            with self.subTest(strategy=strategy), self.assertRaises(ValueError):
                sim.evaluate_strategy(strategy)

    def test_detailed_path_independently_evaluates_laps_not_closed_form(self):
        model = AnalyticalTyreModel()
        model.closed_form_stint_lap_time = lambda *args, **kwargs: 1.0
        sim = AnalyticalEvaluator(tyre_model=model)
        strategy = [("Medium", 20), ("Soft", 14), ("Medium", 19)]
        fast, _ = sim.evaluate_strategy(strategy)
        detailed, _ = sim.evaluate_strategy(strategy, detailed=True)
        self.assertNotAlmostEqual(fast, detailed)
        self.assertAlmostEqual(detailed, 4497.997, places=8)

    def test_nonzero_initial_age_closed_form(self):
        model = AnalyticalTyreModel()
        for compound in COMPOUNDS:
            for initial_age in (0, 5, 20):
                actual = model.closed_form_stint_lap_time(compound, 8, 14, total_laps=31,
                                                        initial_age=initial_age)
                expected = sum(model.predict_lap_time(compound, initial_age + j + 1, 14 + j,
                                                     total_laps=31) for j in range(8))
                self.assertAlmostEqual(actual, expected, places=9)

    def test_dp_matches_exhaustive_same_compound_soft_and_hard_cliff(self):
        profile = load_model_profile(total_laps=12, pit_loss=2.0)
        model = AnalyticalTyreModel(profile)
        model.safe_limits = {"Soft": 4, "Medium": 5, "Hard": 8}
        for mode, same in itertools.product(("soft", "hard"), (True, False)):
            rules = RuleConfig(min_stint_length=2, max_stops=2, cliff_mode=mode,
                               allow_same_compound=same)
            sim = AnalyticalEvaluator(tyre_model=model, rules=rules, traffic_penalty=.4)
            best = float("inf")
            for stints in (2, 3):
                for cuts in itertools.combinations(range(1, 12), stints - 1):
                    boundaries = (0,) + cuts + (12,)
                    lengths = [b - a for a, b in zip(boundaries, boundaries[1:])]
                    if min(lengths) < 2:
                        continue
                    for compounds in itertools.product(COMPOUNDS, repeat=stints):
                        score, detail = sim.evaluate_strategy(list(zip(compounds, lengths)))
                        if detail["is_valid"]:
                            best = min(best, score)
            score, strategy = AnalyticalDPSolver(sim).solve()
            self.assertAlmostEqual(score, best, places=8)
            self.assertAlmostEqual(score, sim.evaluate_strategy(strategy)[0], places=8)

    def test_dp_allows_same_compound_new_sets_and_no_unique_optimum_claim(self):
        sim = AnalyticalEvaluator()
        score, strategy = AnalyticalDPSolver(sim).solve()
        self.assertAlmostEqual(score, 4497.997, places=8)
        for alternative in ([("Soft", 14), ("Medium", 20), ("Medium", 19)],
                            [("Medium", 19), ("Soft", 14), ("Medium", 20)]):
            self.assertAlmostEqual(score, sim.evaluate_strategy(alternative)[0], places=8)

    def test_dp_custom_laps_pit_temperature_and_no_feasible_case(self):
        sim = AnalyticalEvaluator(total_laps=22, pit_loss=15,
                                  tyre_model=AnalyticalTyreModel(t_track=48))
        score, strategy = AnalyticalDPSolver(sim).solve(max_stops=1)
        self.assertAlmostEqual(score, sim.evaluate_strategy(strategy)[0], places=8)
        with self.assertRaises(ValueError):
            AnalyticalDPSolver(AnalyticalEvaluator(total_laps=3)).solve()


if __name__ == "__main__":
    unittest.main()
from dataclasses import asdict
import json
import math
import random
import unittest
from unittest.mock import patch

import numpy as np

from f1lab.config import load_model_profile
from f1lab.models.tyre import AnalyticalTyreModel
from f1lab.schemas import COMPOUNDS, RuleConfig
from f1lab.strategy.dp import AnalyticalDPSolver
from f1lab.strategy.evaluators import AnalyticalEvaluator
from tyre.simulator import RaceSimulator


def parameters(profile="legacy_monza"):
    return {c: asdict(p) for c, p in load_model_profile(profile).compounds.items()}


class TestLegacySimulatorBridge(unittest.TestCase):
    def test_evaluator_model_and_nonzero_age_parity(self):
        for temperature in (15, 30, 48):
            sim = RaceSimulator(parameters(), t_track=temperature, traffic_penalty=.7)
            shared = AnalyticalEvaluator(tyre_model=AnalyticalTyreModel(t_track=temperature),
                                         traffic_penalty=.7)
            plan = [("Medium", 20), ("Soft", 14), ("Medium", 19)]
            expected = shared.evaluate_strategy(plan, detailed=True)
            actual, details = sim.evaluate_strategy(*zip(*plan), detailed=True)
            self.assertAlmostEqual(actual, expected[0], places=8)
            self.assertEqual(details, expected[1])
            self.assertAlmostEqual(sim.lap_time("Medium", 6, 15),
                                   shared.tyre_model.predict_lap_time("Medium", 6, 15))
            self.assertAlmostEqual(sim.evaluate_stint("Medium", 7, 15, initial_age=5),
                sum(sim.lap_time("Medium", age, lap) for age, lap in zip(range(6, 13), range(15, 22))))
        nominal = RaceSimulator(parameters())
        self.assertAlmostEqual(nominal.evaluate_strategy(["Medium", "Soft", "Medium"], [20, 14, 19]),
                               4497.997, places=8)

    def test_strict_validation_and_detached_parameters(self):
        values = parameters()
        sim = RaceSimulator(values)
        values["Soft"]["d1"] = 999
        self.assertNotEqual(sim.circuit_params["Soft"]["d1"], 999)
        for compounds, lengths in ((["Soft"], [26, 27]), (["Wet", "Hard"], [26, 27]),
                                   (["Soft", "Hard"], [0, 53]), (["Soft", "Hard"], [True, 52])):
            with self.subTest(compounds=compounds, lengths=lengths), self.assertRaises(ValueError):
                sim.evaluate_strategy(compounds, lengths)
        value, details = sim.evaluate_strategy(["Hard"], [53], detailed=True)
        self.assertTrue(math.isinf(value))
        self.assertFalse(details["is_valid"])
        self.assertIn("insufficient_compounds", details["violations"])
        self.assertTrue(math.isfinite(details["objective_value"]))
        self.assertTrue(math.isinf(sim.evaluate_strategy(["Soft", "Hard"], [20, 20])))

    def test_dp_uses_configured_rules_beyond_two_stops(self):
        rules = RuleConfig(min_stops=3, max_stops=3, min_stint_length=1)
        sim = RaceSimulator(parameters(), total_laps=12, t_pit=1.5, rules=rules)
        result = sim.solve_bellman_dp()
        expected, _ = AnalyticalDPSolver(sim.evaluator).solve()
        self.assertAlmostEqual(result["total_time"], expected)
        self.assertEqual(result["stops"], 3)
        self.assertEqual(result["pit_laps"], np.cumsum(result["stint_lengths"]).tolist()[:-1])
        self.assertEqual(result["reference_type"], "exact_analytical")
        for key in ("compounds", "stint_lengths", "pit_laps", "total_time"):
            self.assertIn(key, result)
        short = RaceSimulator(parameters(), total_laps=1)
        with self.assertRaisesRegex(ValueError, "no feasible"):
            short.solve_bellman_dp()

    def test_custom_soft_cliff_dp_override_and_adjacent_new_sets(self):
        rules = RuleConfig(min_stint_length=2, max_stops=2, allow_same_compound=True)
        sim = RaceSimulator(parameters("legacy_silverstone"), total_laps=14,
                            alpha_fuel=.062, gamma_track=.025, t_pit=8, t_ref=28,
                            t_track=45, rules=rules)
        answer = sim.solve_bellman_dp(max_stops=1)
        self.assertLessEqual(answer["stops"], 1)
        self.assertAlmostEqual(answer["total_time"], sim.evaluate_strategy(answer["strategy"]))
        self.assertEqual(sim.rules.max_stops, 2)
        self.assertTrue(math.isfinite(sim.evaluate_strategy(
            [("Soft", 4), ("Medium", 5), ("Medium", 5)])))

    def test_ga_and_greedy_bridge_and_rng_isolation(self):
        sim = RaceSimulator(parameters(), total_laps=18,
            rules=RuleConfig(min_stint_length=2, max_stops=3))
        random.seed(109)
        np.random.seed(109)
        python_state = random.getstate()
        numpy_state = np.random.get_state()
        first = sim.solve_adaptive_ga(generations=4, pop_size=8, seed=77, evaluation_budget=24)
        second = sim.solve_adaptive_ga(generations=4, pop_size=8, seed=77, evaluation_budget=24)
        self.assertEqual(first["strategy"], second["strategy"])
        self.assertEqual(first["total_time"], second["total_time"])
        self.assertEqual(first["evaluation_count"], 24)
        self.assertEqual(random.getstate(), python_state)
        after = np.random.get_state()
        self.assertEqual(after[0], numpy_state[0])
        np.testing.assert_array_equal(after[1], numpy_state[1])
        self.assertEqual(after[2:], numpy_state[2:])
        for answer in (first, sim.solve_greedy()):
            self.assertTrue(answer["is_valid"])
            self.assertEqual(sum(answer["stint_lengths"]), 18)
            self.assertAlmostEqual(answer["total_time"], sim.evaluate_strategy(answer["strategy"]))

    def test_mc_pairs_scenarios_for_identical_configurable_plans(self):
        sim = RaceSimulator(parameters(), total_laps=16, t_pit=10,
                            rules=RuleConfig(min_stint_length=2))
        plan = [("Soft", 4), ("Medium", 6), ("Hard", 6)]
        result = sim.simulate_monte_carlo_sc(20, 2.5, 79,
            strategies={"alpha": plan, "beta": plan}, sc_pit_loss=3)
        self.assertEqual(result["scope"], "analytical_pit_cost_only")
        self.assertFalse(result["physical_sc"])
        self.assertEqual(result["requested_count"], 40)
        for index in range(20):
            rows = [row for row in result["raw_runs"] if row["scenario_id"] == index]
            self.assertEqual(rows[0]["race_time_s"], rows[1]["race_time_s"])
        self.assertEqual(result["comparisons"][0]["reason"], "all_differences_within_tolerance")
        reverse = sim.simulate_monte_carlo_sc(20, 2.5, 79,
            strategies={"beta": plan, "alpha": plan}, sc_pit_loss=3)
        self.assertEqual(result["schedules"], reverse["schedules"])
        self.assertEqual(result["summaries"], reverse["summaries"])
        json.dumps(result, allow_nan=False)

    def test_mc_applies_only_available_pit_discount_once(self):
        sim = RaceSimulator(parameters(), total_laps=8, t_pit=10,
                            rules=RuleConfig(min_stint_length=1))
        class DuplicateEvents:
            def poisson(self, rate):
                return 2
            def integers(self, low, high):
                return low
        plan = [("Soft", 1), ("Hard", 7)]
        with patch("tyre.simulator.np.random.default_rng", return_value=DuplicateEvents()):
            result = sim.simulate_monte_carlo_sc(1, strategies={"only": plan}, sc_pit_loss=4,
                                                sc_duration_laps=(1, 1))
        row = result["raw_runs"][0]
        self.assertEqual(row["pit_discount_s"], 6)
        self.assertAlmostEqual(row["race_time_s"], sim.evaluator.evaluate_strategy(plan)[1]["race_time"] - 6)
        self.assertEqual(result["only"]["sample_count"], 1)
        self.assertIsNone(result["only"]["std"])

    def test_mc_same_planned_boundaries_get_same_savings_on_first_and_last_opportunity(self):
        sim = RaceSimulator(parameters(), total_laps=8, t_pit=10,
                            rules=RuleConfig(min_stint_length=1))
        plans = {"early": [("Soft", 1), ("Hard", 7)],
                 "late": [("Soft", 7), ("Hard", 1)]}
        class TwoBoundaries:
            def __init__(self):
                self.samples = iter((1, 1, 7, 1))
            def poisson(self, rate):
                return 2
            def integers(self, low, high):
                return next(self.samples)
        with patch("tyre.simulator.np.random.default_rng", return_value=TwoBoundaries()):
            result = sim.simulate_monte_carlo_sc(1, strategies=plans,
                                                sc_pit_loss=4, sc_duration_laps=(1, 1))
        self.assertEqual([row["pit_discount_s"] for row in result["raw_runs"]], [6, 6])
        self.assertEqual(result["schedules"][0]["events"][-1]["end_lap"], 7)
        reverse = sim.simulate_monte_carlo_sc(2, 0, 15,
            strategies={"summary_dict": sim.solve_bellman_dp(),
                        "vectors": (["Soft", "Hard"], [4, 4])})
        self.assertEqual(reverse["successful_count"], 4)

    def test_mc_defaults_are_scenario_sized_and_options_validated(self):
        sim = RaceSimulator(parameters(), total_laps=10,
                            rules=RuleConfig(min_stint_length=1, max_stops=2))
        answer = sim.simulate_monte_carlo_sc(3, 0, 5)
        self.assertEqual(set(answer["strategies"]), {"1_stop", "2_stop"})
        for name, plan in answer["strategies"].items():
            self.assertEqual(sum(length for _, length in plan), 10)
            self.assertTrue(all(not scenario["events"] for scenario in answer["schedules"]))
            self.assertAlmostEqual(answer[name]["mean"], sim.evaluator.evaluate_strategy(plan)[1]["race_time"])
        for kwargs in ({"num_simulations": 0}, {"poisson_rate": float("nan")},
                       {"sc_duration_laps": (4, 2)}, {"sc_pit_loss": 99},
                       {"strategies": {"invalid": [("Hard", 10)]}}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                sim.simulate_monte_carlo_sc(**kwargs)

    def test_dirty_air_legacy_keys_label_surcharge(self):
        sim = RaceSimulator(parameters())
        result = sim.simulate_dirty_air_impact((["Medium", "Hard"], [26, 27]), 10)
        self.assertAlmostEqual(result["delta"], 3.5)
        self.assertAlmostEqual(result["dirty_time"] - result["clean_time"], 3.5)
        self.assertIn("not_dirty_air_physics", result["scope"])
        with self.assertRaises(ValueError):
            sim.simulate_dirty_air_impact((["Medium", "Hard"], [26, 27]), 54)


if __name__ == "__main__":
    unittest.main()

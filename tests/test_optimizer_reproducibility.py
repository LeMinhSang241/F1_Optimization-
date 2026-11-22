from concurrent.futures import ThreadPoolExecutor
import random
import itertools
import unittest

import numpy as np

from f1lab.models.tyre import AnalyticalTyreModel
from f1lab.schemas import RuleConfig
from f1lab.strategy.evaluators import AnalyticalEvaluator
from f1lab.strategy.dp import AnalyticalDPSolver
from thanh_vien_1_algorithm_ga.src.ga_strategy.optimizer import AdaptiveGAOptimizer
from thanh_vien_1_algorithm_ga.src.benchmark.run_comparison import StandardGAOptimizer, run_full_benchmark


def optimize(seed):
    sim = AnalyticalEvaluator()
    opt = AdaptiveGAOptimizer(sim, pop_size=12, generations=5)
    strategy, score, detail = opt.optimize(seed=seed)
    return strategy, score, opt.history, detail["evaluation_count"]


class TestOptimizers(unittest.TestCase):
    def test_optimizers_do_not_modify_global_rng(self):
        for cls in (AdaptiveGAOptimizer, StandardGAOptimizer):
            random.seed(23)
            np.random.seed(23)
            py_state = random.getstate()
            np_state = np.random.get_state()
            cls(AnalyticalEvaluator(), pop_size=12, generations=4).optimize(seed=42)
            self.assertEqual(py_state, random.getstate())
            current = np.random.get_state()
            self.assertEqual(np_state[0], current[0])
            np.testing.assert_array_equal(np_state[1], current[1])
            self.assertEqual(np_state[2:], current[2:])

    def test_concurrent_runs_match_serial_runs(self):
        expected = [optimize(seed) for seed in (1, 2, 3)]
        with ThreadPoolExecutor(max_workers=3) as executor:
            actual = list(executor.map(optimize, (1, 2, 3)))
        self.assertEqual(expected, actual)

    def test_budget_and_custom_rules_and_temperature_refresh(self):
        rules = RuleConfig(min_stint_length=2, max_stops=1, cliff_mode="hard")
        model = AnalyticalTyreModel()
        sim = AnalyticalEvaluator(total_laps=16, tyre_model=model, rules=rules)
        opt = AdaptiveGAOptimizer(sim, pop_size=10, generations=20, evaluation_budget=25)
        model.set_track_temperature(62)
        strategy, _, detail = opt.optimize(seed=9)
        self.assertTrue(detail["is_valid"])
        self.assertEqual(detail["evaluation_count"], 20)
        self.assertEqual(len(strategy), 2)
        self.assertEqual(opt.cliff_limits, model.safe_limits)

    def test_sga_has_crossover_and_variable_structure(self):
        from unittest.mock import patch
        import thanh_vien_1_algorithm_ga.src.ga_strategy.optimizer as module
        opt = StandardGAOptimizer(AnalyticalEvaluator(), pop_size=30, generations=4)
        with patch.object(module, "adaptive_crossover", wraps=module.adaptive_crossover) as crossover:
            strategy, score = opt.optimize(seed=4)
            self.assertGreater(crossover.call_count, 0)
        self.assertTrue(opt.best_details["is_valid"])
        self.assertEqual(opt.history["pc"], [.8] * 4)
        self.assertEqual(opt.history["pm"], [.15] * 4)

    def test_raw_benchmark_preserves_pairing_and_evaluation_counts(self):
        results = run_full_benchmark(num_seeds=2, pop_size=10, generations=3,
                                     profile_id="artifact_silverstone", total_laps=16)
        self.assertEqual(len(results["raw_runs"]), 4)
        self.assertEqual(results["configuration"]["pit_loss"], 25.0)
        self.assertEqual({r["evaluation_count"] for r in results["raw_runs"]}, {30})
        self.assertEqual(results["wilcoxon_test"]["pair_count"], 2)

    def test_small_custom_domains_are_feasible_for_both_gas(self):
        for laps, minimum, compounds, same in itertools.product((4, 8, 12), (1, 2), (1, 2, 3), (True, False)):
            rules = RuleConfig(min_stops=0, max_stops=2, min_stint_length=minimum,
                               min_compounds=compounds, allow_same_compound=same)
            sim = AnalyticalEvaluator(total_laps=laps, rules=rules)
            try:
                exact, _ = AnalyticalDPSolver(sim).solve()
            except ValueError:
                continue
            for cls in (AdaptiveGAOptimizer, StandardGAOptimizer):
                with self.subTest(laps=laps, minimum=minimum, compounds=compounds, same=same, solver=cls.__name__):
                    strategy, score = cls(sim, pop_size=4, generations=2).optimize(seed=42)[:2]
                    self.assertTrue(sim.evaluate_strategy(strategy)[1]["is_valid"])
                    self.assertGreaterEqual(score, exact - 1e-8)


if __name__ == "__main__":
    unittest.main()
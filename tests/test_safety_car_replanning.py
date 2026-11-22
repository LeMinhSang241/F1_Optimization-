import unittest

from f1lab.models.tyre import AnalyticalTyreModel
from f1lab.strategy.evaluators import AnalyticalEvaluator
from thanh_vien_1_algorithm_ga.src.ga_strategy.optimizer import AdaptiveGAOptimizer


class TestSafetyCarAccounting(unittest.TestCase):
    def test_discount_applies_at_existing_boundary_and_other_pits_stay_full_price(self):
        sim = AnalyticalEvaluator(traffic_penalty=.75)
        base = [("Medium", 20), ("Soft", 14), ("Medium", 19)]
        normal, _ = sim.evaluate_strategy(base)
        discounted, details = sim.evaluate_strategy(base, detailed=True, pit_loss_overrides={20: 12.5})
        self.assertAlmostEqual(normal - discounted, sim.pit_loss - 12.5)
        self.assertAlmostEqual(details["pit_time_loss"], 12.5 + sim.pit_loss)
        self.assertAlmostEqual(details["traffic_loss"], 1.5)

    def test_warm_start_never_rewrites_prefix_and_score_uses_shared_evaluator(self):
        sim = AnalyticalEvaluator(total_laps=31, pit_loss=20,
                                  tyre_model=AnalyticalTyreModel(), traffic_penalty=.8)
        base = [("Medium", 15), ("Hard", 16)]
        opt = AdaptiveGAOptimizer(sim, pop_size=10, generations=3)
        for lap in (1, 10, 15, 29, 30, 31):
            strategy, score, detail = opt.warm_start_optimize(
                lap, current_strategy=base, seed=42, warm_generations=3)
            expected, _ = sim.evaluate_strategy(strategy,
                pit_loss_overrides={lap: 12.5} if lap < 31 else {})
            self.assertAlmostEqual(score, expected, places=8)
            self.assertTrue(detail["is_valid"])
            self.assertEqual(sum(length for _, length in strategy), 31)
            # Every completed lap retains its compound AND tyre age.
            def expanded(plan):
                return [(compound, age) for compound, length in plan for age in range(1, length + 1)]
            self.assertEqual(expanded(base)[:lap], expanded(strategy)[:lap])


if __name__ == "__main__":
    unittest.main()
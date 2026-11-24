"""User experiments must not modify archived coefficients or leak global RNG."""

from dataclasses import asdict
from unittest.mock import patch
import unittest

from f1lab.config import resolve_model, resolve_rules, load_model_profile
from f1lab.strategy.adapters import optimize_strategy


class TestModelCustomization(unittest.TestCase):
    def test_overrides_are_detached_explicit_and_validated(self):
        source = load_model_profile().snapshot()
        model = resolve_model({"model_profile": "legacy_monza", "total_laps": 8,
                               "pit_loss_s": 15, "temperature_c": 40,
                               "model_overrides": {"compounds": {"Soft": {"d1": .3, "l_max": 10}}}})
        self.assertEqual(model.total_laps, 8)
        self.assertEqual(model.pit_loss, 15)
        self.assertEqual(model.profile.compounds["Soft"].d1, .3)
        self.assertEqual(model.profile.provenance.quality, "estimated")
        self.assertEqual(source, load_model_profile().snapshot())
        with self.assertRaises(ValueError):
            resolve_model({"model_overrides": {"compounds": {"Soft": {"d1": -1}}}})
        with self.assertRaises(ValueError):
            resolve_model({"model_overrides": {"compounds": {"Wet": {"d1": .1}}}})
        with self.assertRaises(ValueError):
            resolve_model({"model_overrides": {"unknown": 3}})

    def test_rules_defaults_and_analytical_pace_scope(self):
        self.assertEqual(resolve_rules({"model_mode": "full_2d"}).min_stint_length, 1)
        self.assertEqual(resolve_rules({"model_mode": "analytical"}).min_stint_length, 4)
        with self.assertRaisesRegex(ValueError, "no physical pace"):
            optimize_strategy({"model_mode": "analytical"}, pace="push", solver="greedy")

    def test_neutral_repair_ablation_is_real_and_reproducible(self):
        scenario = {"model_mode": "analytical", "total_laps": 16,
                    "rules": {"min_stint_length": 2, "max_stops": 2}}
        import thanh_vien_1_algorithm_ga.src.ga_strategy.operators as ops
        with patch.object(ops, "physics_guided_repair", side_effect=AssertionError("hidden guidance")):
            result = optimize_strategy(scenario, optimizer={"population": 10, "generations": 4,
                                                           "physics_repair": False})
        again = optimize_strategy(scenario, optimizer={"population": 10, "generations": 4,
                                                       "physics_repair": False})
        self.assertEqual(result["strategy"], again["strategy"])
        self.assertEqual(result["score"], again["score"])
        self.assertEqual(result["evaluation_count"], 40)
        self.assertTrue(result["details"]["is_valid"])

    def test_cancel_check_interrupts_optimizer(self):
        with self.assertRaises(InterruptedError):
            optimize_strategy({"model_mode": "analytical"}, cancel_check=lambda: True)


if __name__ == "__main__":
    unittest.main()

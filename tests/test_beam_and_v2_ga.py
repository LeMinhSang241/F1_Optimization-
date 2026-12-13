import random
import unittest

from f1lab.experiments.runner import _beam_cost, expand_experiment
from f1lab.simulation.replanning import SnapshotSuffixPlanner, validate_replanning_policy
from f1lab.strategy.adapters import build_evaluator, optimize_strategy
from f1lab.strategy.beam_search import SurrogateBeamSearch
from f1lab.strategy.dp import AnalyticalDPSolver
from thanh_vien_1_algorithm_ga.src.ga_strategy.operators import (
    _merge_compound, capacity_aware_initialization, stint_count_bounds, tri_level_mutation, uniform_initialization)
from thanh_vien_1_algorithm_ga.src.ga_strategy.optimizer import AdaptiveGAOptimizer


def scenario(track="monza", laps=53, temp=42, pit=23, profile="legacy_monza", **rules):
    base = {"min_stint_length": 4, "max_stops": 3, "cliff_mode": "hard"}
    base.update(rules)
    return {"model_mode": "analytical", "model_profile": profile, "track_id": track, "total_laps": laps,
            "temperature_c": temp, "pit_loss_s": pit, "rules": base}


class BeamSearchTests(unittest.TestCase):
    def test_valid_deterministic_and_not_better_than_dp(self):
        for temp, pit in ((24, 12), (42, 23), (55, 35)):
            ev = build_evaluator(scenario(temp=temp, pit=pit))
            dp = AnalyticalDPSolver(ev).solve()[0]
            a = SurrogateBeamSearch(ev, beam_width=8, length_candidates=24).solve()
            b = SurrogateBeamSearch(ev, beam_width=8, length_candidates=24).solve()
            self.assertEqual(a[0], b[0])
            self.assertEqual(a[1], b[1])
            self.assertTrue(a[2]["is_valid"])
            self.assertGreaterEqual(a[1], dp - 1e-8)

    def test_wide_grid_matches_dp(self):
        ev = build_evaluator(scenario(track="silverstone", laps=52, profile="legacy_silverstone", temp=55, pit=35))
        dp = AnalyticalDPSolver(ev).solve()[0]
        score = SurrogateBeamSearch(ev, beam_width=16, length_candidates=24).solve()[1]
        self.assertAlmostEqual(score, dp, places=8)

    def test_budget_is_respected(self):
        ev = build_evaluator(scenario())
        beam = SurrogateBeamSearch(ev, beam_width=4, length_candidates=6, evaluation_budget=150)
        beam.solve()
        self.assertLessEqual(beam.evaluations, 150)

    def test_respects_rules(self):
        ev = build_evaluator(scenario(max_stops=1))
        strategy = SurrogateBeamSearch(ev).solve()[0]
        self.assertLessEqual(len(strategy) - 1, 1)
        self.assertEqual(sum(l for _, l in strategy), ev.total_laps)

    def test_zero_stop_support(self):
        for max_stops in (0, 1):
            ev = build_evaluator(scenario(laps=10, min_stops=0, min_compounds=1, max_stops=max_stops))
            dp = AnalyticalDPSolver(ev).solve()[0]
            strategy, score, details = SurrogateBeamSearch(ev, beam_width=4, length_candidates=8).solve()
            self.assertTrue(details["is_valid"])
            self.assertEqual(sum(l for _, l in strategy), 10)
            self.assertGreaterEqual(score, dp - 1e-8)
            if max_stops == 0:
                self.assertEqual(len(strategy), 1)

    def test_track_based_via_adapter(self):
        sc = {"model_mode": "track_based", "model_profile": "synthetic_generic", "track_id": "monza",
              "total_laps": 10, "temperature_c": 38, "pit_loss_s": 23.2,
              "rules": {"min_stint_length": 2, "max_stops": 2, "cliff_mode": "hard"}}
        res = optimize_strategy(sc, solver="beam", optimizer={"beam_width": 2, "length_candidates": 4})
        self.assertTrue(res["details"]["is_valid"])
        self.assertEqual(sum(l for _, l in res["strategy"]), 10)
        self.assertGreater(res["evaluation_count"], 0)

    def test_progress_and_cancel_check(self):
        ev = build_evaluator(scenario())
        ticks = []
        beam = SurrogateBeamSearch(ev, beam_width=4, length_candidates=8)
        beam.solve(progress_callback=ticks.append)
        self.assertTrue(any("level" in item and "evaluations" in item for item in ticks))
        with self.assertRaises(InterruptedError):
            optimize_strategy(scenario(), solver="beam", optimizer={"beam_width": 4, "length_candidates": 8},
                              cancel_check=lambda: True)


class V2GATests(unittest.TestCase):
    def setUp(self):
        self.ev = build_evaluator(scenario())
        self.limits = self.ev.safe_limits

    def test_v1_is_frozen(self):
        with self.assertRaises(ValueError):
            AdaptiveGAOptimizer(self.ev, pop_size=10, generations=2, variant="v1", init_prior="uniform")
        a = AdaptiveGAOptimizer(self.ev, pop_size=10, generations=3).optimize(seed=3)
        b = AdaptiveGAOptimizer(self.ev, pop_size=10, generations=3, variant="v1").optimize(seed=3)
        self.assertEqual(a[0], b[0])

    def test_v2_is_reproducible_and_valid(self):
        for prior in ("uniform", "capacity_aware", "legacy"):
            out = [AdaptiveGAOptimizer(self.ev, pop_size=12, generations=4, variant="v2", init_prior=prior)
                   .optimize(seed=5) for _ in range(2)]
            self.assertEqual(out[0][0], out[1][0])
            _, det = self.ev.evaluate_strategy(out[0][0])
            self.assertTrue(det["is_valid"])

    def test_priors_respect_bounds_and_caps(self):
        rules = self.ev.rules
        lo, hi = stint_count_bounds(self.ev.total_laps, rules)
        for pop in (uniform_initialization(60, self.ev.total_laps, rules, random.Random(1)),
                    capacity_aware_initialization(60, self.ev.total_laps, rules, self.limits, random.Random(1))):
            self.assertEqual(len(pop), 60)
            for ind in pop:
                self.assertEqual(sum(l for _, l in ind), self.ev.total_laps)
                self.assertTrue(lo <= len(ind) <= hi)
                self.assertTrue(all(l >= rules.min_stint_length for _, l in ind))
        for ind in capacity_aware_initialization(60, self.ev.total_laps, rules, self.limits, random.Random(2)):
            self.assertTrue(all(l <= self.limits[c] for c, l in ind))

    def test_v2_mutation_uses_rule_min_stint(self):
        # Operator contract: with min_stint_length=1 a 5-lap race is searchable (v1 hardcodes 4).
        ev = build_evaluator(scenario(laps=5, min_stint_length=1, max_stops=2))
        opt = AdaptiveGAOptimizer(ev, pop_size=10, generations=3, variant="v2")
        _, det = ev.evaluate_strategy(opt.optimize(seed=1)[0])
        self.assertTrue(det["is_valid"])

    def test_split_merge_off_keeps_valid(self):
        opt = AdaptiveGAOptimizer(self.ev, pop_size=10, generations=3, variant="v2", split_merge=False)
        _, det = self.ev.evaluate_strategy(opt.optimize(seed=2)[0])
        self.assertTrue(det["is_valid"])

    def test_merge_compound_no_hardcoded_25_18(self):
        soft_caps = {"Soft": 53, "Medium": 53, "Hard": 53}
        self.assertEqual(_merge_compound("Soft", 20, "Hard", 10, soft_caps), "Soft")
        hard_caps = {"Soft": 22, "Medium": 35, "Hard": 48}
        self.assertEqual(_merge_compound("Soft", 15, "Hard", 12, hard_caps), "Hard")

    def test_allow_macro_false_preserves_mutation_rate(self):
        rules = self.ev.rules
        base = [("Soft", 15), ("Medium", 20), ("Hard", 18)]
        rng = random.Random(7)
        for _ in range(100):
            mutated = tri_level_mutation(base, 53, pm=1.0, cliff_limits=self.limits, rng=rng,
                                         rules=rules, allow_macro=False)
            self.assertEqual(len(mutated), len(base))
            self.assertNotEqual(mutated, base)

    def test_v2_legacy_prior_respects_rule_min_stint(self):
        ev = build_evaluator(scenario(laps=5, min_stint_length=1, max_stops=2))
        opt = AdaptiveGAOptimizer(ev, pop_size=10, generations=3, variant="v2", init_prior="legacy")
        _, det = ev.evaluate_strategy(opt.optimize(seed=2)[0])
        self.assertTrue(det["is_valid"])

    def test_adapter_and_experiment_integration(self):
        res = optimize_strategy(scenario(), solver="daga_v2",
                                optimizer={"population": 10, "generations": 3, "init_prior": "capacity_aware"})
        self.assertTrue(res["details"]["is_valid"])
        self.assertGreater(_beam_cost({}, max_stops=3), _beam_cost({}, max_stops=1))
        exp = expand_experiment({
            "scenarios": [scenario()],
            "solvers": ["daga_v2", "beam"],
            "optimizer": {"population": 10, "generations": 2, "beam_width": 4, "length_candidates": 6},
        })
        self.assertEqual(len(exp["cases"]), 2)
        self.assertGreater(exp["estimated_evaluations"], 0)


class ReplanningPolicyTests(unittest.TestCase):
    def test_defaults_and_validation(self):
        p = validate_replanning_policy(None)
        self.assertEqual(p["forecast_mode"], "fixed")
        self.assertEqual(p["min_gain_s"], 0.0)
        for bad in ({"min_gain_s": -1}, {"forecast_sc_laps": 0}, {"bogus": 1}, {"flag_forecast_s": float("nan")}):
            with self.assertRaises(ValueError):
                validate_replanning_policy(bad)


class ReplanningEngineTests(unittest.TestCase):
    def decide(self, policy, trigger=600.0, kind="sc", strategy=None):
        from f1lab.simulation.engine import RaceEngine
        sc = {"model_mode": "full_2d", "model_profile": "synthetic_generic", "track_id": "monza", "total_laps": 30,
              "temperature_c": 42, "timestep_s": 0.1, "retain_frames": False, "max_time_s": 7200,
              "rules": {"min_stint_length": 3, "max_stops": 3, "cliff_mode": "hard"},
              "events": [{"kind": kind, "start_s": trigger, "duration_s": 45}]}
        if policy is not None:
            sc["replanning_policy"] = policy
        engine = RaceEngine(sc)
        engine.initialize([{"id": "a", "strategy": strategy or [["Medium", 14], ["Hard", 16]], "replan": True}])
        while engine.time_s < trigger + 0.2:
            engine.step()
        return [e for e in engine.events if e["kind"] == "replan_decision"][0]

    def test_sc_lap_forecast_scales_with_lap_time(self):
        fixed = self.decide(None)
        scaled = self.decide({"forecast_mode": "sc_lap", "forecast_sc_laps": 1.0})
        self.assertEqual(fixed["forecast_flag_s"], 20.0)
        self.assertGreater(scaled["forecast_flag_s"], 100.0)

    def test_vsc_forecast_scales_with_vsc_speed_cap(self):
        sc_dec = self.decide({"forecast_mode": "sc_lap", "forecast_sc_laps": 1.0}, kind="sc")
        vsc_dec = self.decide({"forecast_mode": "sc_lap", "forecast_sc_laps": 1.0}, kind="vsc")
        self.assertGreater(vsc_dec["forecast_flag_s"], 100.0)
        self.assertLess(vsc_dec["forecast_flag_s"], sc_dec["forecast_flag_s"])

    def test_hysteresis_blocks_small_gain(self):
        base = self.decide({"forecast_mode": "sc_lap"})
        blocked = self.decide({"forecast_mode": "sc_lap", "min_gain_s": 1e6})
        self.assertTrue(blocked["hysteresis_blocked"])
        self.assertEqual(blocked["estimated_gain_s"], 0.0)
        self.assertFalse(base["hysteresis_blocked"])
        if base["raw_estimated_gain_s"] > 0.1:
            allowed = self.decide({"forecast_mode": "sc_lap", "min_gain_s": 0.05})
            self.assertFalse(allowed["hysteresis_blocked"])
            self.assertGreater(allowed["estimated_gain_s"], 0.0)

    def test_at_most_one_pit_boundary_discounted(self):
        from f1lab.simulation.engine import RaceEngine
        sc = {"model_mode": "full_2d", "model_profile": "synthetic_generic", "track_id": "monza", "total_laps": 12,
              "temperature_c": 42, "timestep_s": 0.1, "retain_frames": False, "max_time_s": 7200,
              "rules": {"min_stint_length": 1, "max_stops": 3, "cliff_mode": "hard"},
              "events": [{"kind": "sc", "start_s": 50.0, "duration_s": 45}]}
        engine = RaceEngine(sc)
        plan = [("Soft", 3), ("Medium", 4), ("Hard", 5)]
        engine.initialize([{"id": "a", "strategy": plan, "replan": True}])
        planner = SnapshotSuffixPlanner(engine, engine.cars[0], {"flag": "sc", "temperature_c": 42, "speed_cap_mps": 22.0},
                                        forecast_mode="sc_lap", forecast_sc_laps=5.0)
        report = {"constraint_penalty": 0.0, "cliff_penalty": 0.0}
        _, discounted = planner.score(plan, report)
        self.assertEqual(len(discounted), 1)


if __name__ == "__main__":
    unittest.main()

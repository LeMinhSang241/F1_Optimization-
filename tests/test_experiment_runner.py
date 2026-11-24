from copy import deepcopy
from pathlib import Path
from concurrent.futures import Future
import tempfile
import unittest
from unittest.mock import patch

from f1lab.experiments.runner import expand_experiment, run_case, ExperimentRunner
from f1lab.storage import ExperimentStore


def small_spec():
    return {"name": "small paired reference", "scenarios": [{"model_mode": "analytical",
             "model_profile": "legacy_monza", "track_id": "monza", "total_laps": 8,
             "rules": {"min_stint_length": 1, "max_stops": 2}}],
            "solvers": ["daga", "sga", "greedy", "dp"], "optimizer_seeds": [1, 2],
            "environment_seeds": [42], "optimizer": {"population": 8, "generations": 3},
            "limits": {"max_runs": 100, "max_evaluations": 100000}}


class TestExpansion(unittest.TestCase):
    def test_repeatable_matrix_sweep_ablation_and_cost(self):
        spec = small_spec()
        spec["sweep"] = {"scenario.temperature_c": [25, 35]}
        spec["ablations"] = [{"name": "baseline"}, {"name": "neutral", "optimizer": {"physics_repair": False}}]
        plan = expand_experiment(spec)
        self.assertEqual(plan["total_runs"], 32)
        self.assertEqual(plan, expand_experiment(deepcopy(spec)))
        self.assertEqual(len({case["id"] for case in plan["cases"]}), 32)
        self.assertEqual(len({case["cohort_id"] for case in plan["cases"]}), 2)
        self.assertGreater(plan["estimated_evaluations"], 0)

    def test_reject_oversized_nonfinite_unknown_invalid_and_duplicate(self):
        for changed in ({"optimizer_seeds": [1, 1]}, {"solvers": ["fiction"]},
                        {"sweep": {"temperature_c": [float("nan")]}}, {"limits": {"max_runs": 1}},
                        {"optimizer": {"population": 1}}, {"unknown": True}, {"solvers": [{}]},
                        {"sweep": {"temprature_c": [20, 30]}}, {"ablations": {"oops": False}},
                        {"replay_policy": {"mode": "selected", "run_ids": ["not-a-run"]}}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                expand_experiment({**small_spec(), **changed})
        spec = small_spec()
        spec["paces"] = ["push"]
        with self.assertRaisesRegex(ValueError, "analytical"):
            expand_experiment(spec)

    def test_replanning_policy_is_a_treatment_not_new_cohort(self):
        spec = small_spec()
        spec["solvers"] = ["greedy"]
        spec["optimizer_seeds"] = [1]
        spec["scenarios"][0].update(model_mode="full_2d", total_laps=2)
        spec["replanning"] = [False, True]
        plan = expand_experiment(spec)
        self.assertEqual(plan["total_runs"], 2)
        self.assertEqual(len({case["cohort_id"] for case in plan["cases"]}), 1)
        self.assertEqual({case["replan"] for case in plan["cases"]}, {False, True})

    def test_all_presets_preview_without_execution(self):
        import json
        root = Path(__file__).resolve().parents[1]
        presets = list((root / "configs" / "experiments").glob("*.json"))
        self.assertGreaterEqual(len(presets), 5)
        for preset in presets:
            with self.subTest(preset=preset.name):
                plan = expand_experiment(json.loads(preset.read_text()))
                self.assertGreater(plan["total_runs"], 0)
                self.assertEqual(len(plan["execution_fingerprint"]), 64)

    def test_missing_track_label_uses_actual_analytical_profile(self):
        plan = expand_experiment({"scenarios": [{"model_profile": "legacy_silverstone", "model_mode": "analytical", "total_laps": 8}], "solvers": ["greedy"]})
        self.assertEqual(plan["cases"][0]["scenario"]["track_id"], "silverstone")
        mismatch = expand_experiment({"scenarios": [{"model_profile": "legacy_silverstone", "model_mode": "analytical", "track_id": "monza", "total_laps": 8}], "solvers": ["greedy"]})
        self.assertTrue(any("geometry is not used" in warning for warning in mismatch["warnings"]))

    def test_arena_requires_fixed_field(self):
        spec = small_spec()
        spec["scenarios"][0].update(model_mode="full_2d", race_mode="arena")
        with self.assertRaisesRegex(ValueError, "reference_field"):
            expand_experiment(spec)
        spec["scenarios"][0]["reference_field"] = [{"id": "control", "strategy": [["Medium", 4], ["Hard", 4]]}]
        plan = expand_experiment(spec)
        self.assertEqual(plan["total_runs"], 8)


class TestCases(unittest.TestCase):
    def test_analytical_dp_regression_and_separate_seed_metadata(self):
        spec = {"solvers": ["dp"], "limits": {"max_evaluations": 2000000}}
        case = expand_experiment(spec)["cases"][0]
        result = run_case(case)
        self.assertEqual(result["status"], "completed", result["error"])
        self.assertAlmostEqual(result["objective_value"], 4497.997, places=3)
        self.assertEqual(result["reference_type"], "exact_analytical")
        self.assertEqual(result["optimality_gap_pct"], 0)
        self.assertIn("code_revision", result["manifest"])
        self.assertIn("configuration", result["manifest"])
        self.assertEqual(len(result["lap_records"]), 53)

    def test_repeated_case_same_strategy_and_history(self):
        case = expand_experiment(small_spec())["cases"][0]
        a, b = run_case(case), run_case(case)
        self.assertEqual(a["status"], "completed", a["error"])
        for key in ("strategy", "race_time_s", "objective_value", "history", "evaluation_count"):
            self.assertEqual(a[key], b[key])

    def test_full_physics_and_arena_candidate_contract(self):
        spec = {"scenarios": [{"model_mode": "full_2d", "model_profile": "synthetic_generic", "track_id": "monza",
                 "race_mode": "arena", "total_laps": 2, "timestep_s": .1, "sample_interval_s": 1,
                 "max_time_s": 650, "grid_rotation": True, "rules": {"min_stint_length": 1, "max_stops": 1},
                 "reference_field": [{"id": "control", "strategy": [["Medium", 1], ["Hard", 1]]}]}],
                "solvers": ["greedy"], "optimizer_seeds": [1], "environment_seeds": [1], "replay_policy": "all"}
        case = expand_experiment(spec)["cases"][0]
        row = run_case(case)
        self.assertEqual(row["status"], "completed", row["error"])
        self.assertEqual(row["manifest"]["grid_assignment"], ["control", "candidate"])
        self.assertEqual(row["candidate_id"], "candidate")
        self.assertEqual(len(row["leaderboard"]), 2)
        self.assertEqual(len(row["lap_records"]), 2)
        self.assertTrue(all(record["car_id"] == "candidate" for record in row["lap_records"]))
        self.assertTrue(row["replay"]["frames"])
        self.assertIn("surrogate_residual_s", row)
        self.assertIsNone(row["optimality_gap_pct"])
        self.assertIn("stationary", row["manifest"]["pit_loss_semantics"])

    def test_only_candidate_route_excursion_invalidates_candidate_result(self):
        spec = {"scenarios": [{"model_mode": "full_2d", "model_profile": "synthetic_generic", "total_laps": 2}],
                "solvers": ["greedy"]}
        case = expand_experiment(spec)["cases"][0]
        outcome = {"strategy": [["Medium", 1], ["Hard", 1]], "score": 110., "details": {"is_valid": True, "race_time": 110.}}
        replay = {"leaderboard": [{"id": "candidate", "status": "finished", "race_time_s": 120., "objective_value": 120.}],
                  "events": [{"kind": "model_route_excursion", "car_id": "opponent"}], "frames": [], "configuration": {}}
        with patch("f1lab.strategy.adapters.optimize_strategy", return_value=outcome), patch("f1lab.simulation.engine.RaceEngine.run", return_value=replay), patch("f1lab.experiments.runner._implementation_fingerprint", return_value="stable"):
            result = run_case(case)
            self.assertEqual(result["status"], "completed")
            replay["events"].append({"kind": "model_route_excursion", "car_id": "candidate"})
            result = run_case(case)
        self.assertEqual(result["status"], "invalid")
        self.assertEqual(result["race_time_s"], 120.)
        self.assertIn("physical_route_excursion", result["violations"])

    def test_nonfinite_backend_result_records_failed_run(self):
        case = expand_experiment(small_spec())["cases"][0]
        payload = {"strategy": [["Soft", 4], ["Medium", 4]], "score": float("nan"),
                   "details": {"is_valid": True, "race_time": float("nan")}, "runtime_s": .1}
        with patch("f1lab.strategy.adapters.optimize_strategy", return_value=payload):
            result = run_case(case)
        self.assertEqual(result["status"], "failed")
        self.assertIsNone(result["race_time_s"])
        self.assertIn("non-finite", result["error"])

    def test_failure_type_and_no_fake_time(self):
        case = expand_experiment(small_spec())["cases"][0]
        with patch("f1lab.strategy.adapters.optimize_strategy", side_effect=RuntimeError("broken solver")):
            result = run_case(case)
        self.assertEqual(result["status"], "failed")
        self.assertIn("broken solver", result["error"])
        self.assertIsNone(result["race_time_s"])
        self.assertIn("traceback", result)
        with patch("f1lab.strategy.adapters.optimize_strategy", side_effect=ValueError("unsupported")):
            self.assertEqual(run_case(case)["status"], "invalid")


class ImmediatePool:
    """Coordinator unit-test executor; separate tests use real spawn processes."""
    def __init__(self, *args, **kwargs):
        pass

    def submit(self, function, case):
        future = Future()
        try:
            future.set_result(function(case))
        except BaseException as error:
            future.set_exception(error)
        return future

    def shutdown(self, *args, **kwargs):
        pass

    def terminate_workers(self):
        pass


class TestCoordinator(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = ExperimentStore(Path(self.directory.name) / "store")

    def test_process_worker_repeatability_one_vs_two_and_completed_resume(self):
        spec = small_spec()
        one = ExperimentRunner(self.store, workers=1).run(spec)
        two = ExperimentRunner(self.store, workers=2).run(spec)
        self.assertEqual(one["status"], "completed")
        self.assertEqual(one["summary"]["successful_count"], 8, [run["error"] for run in one["runs"]])
        for a, b in zip(one["runs"], two["runs"]):
            for key in ("id", "strategy", "race_time_s", "objective_value", "evaluation_count", "history"):
                self.assertEqual(a[key], b[key])
        before = self.store.list_runs(one["id"])
        resumed = ExperimentRunner(self.store, workers=2).run(spec, experiment_id=one["id"])
        self.assertEqual(resumed["runs"], before)
        self.assertEqual(resumed["progress"]["finished"], 8)
        altered = {**spec, "optimizer_seeds": [3]}
        with self.assertRaisesRegex(ValueError, "resume spec"):
            ExperimentRunner(self.store).run(altered, experiment_id=one["id"])

    def test_mixed_source_exclusion_persists_for_api_recomputation(self):
        from f1lab.experiments.runner import _case_metadata
        from f1lab.experiments.statistics import summarize_results
        spec = {**small_spec(), "solvers": ["greedy"], "optimizer_seeds": [1]}
        plan = expand_experiment(spec)
        experiment_id = self.store.create_experiment(spec, plan)
        def sample(case):
            return {**_case_metadata(case), "status": "completed", "race_time_s": 100., "objective_value": 100.,
                    "manifest": {"implementation_fingerprint": "another-numerical-source"}}
        with patch("f1lab.experiments.runner.ProcessPoolExecutor", ImmediatePool), patch("f1lab.experiments.runner.run_case", side_effect=sample):
            result = ExperimentRunner(self.store)._run_locked(spec, plan, experiment_id, None, None)
        self.assertEqual(result["status"], "failed")
        stored = self.store.list_runs(experiment_id)
        self.assertEqual(stored[0]["status"], "failed")
        recomputed = summarize_results(stored, cases=plan["cases"])
        self.assertFalse(recomputed["groups"][0]["eligible_for_ranking"])

    def test_exact_reference_violation_preserves_signed_gap(self):
        from f1lab.experiments.runner import _case_metadata
        spec = {**small_spec(), "solvers": ["greedy", "dp"], "optimizer_seeds": [1]}
        plan = expand_experiment(spec)
        experiment_id = self.store.create_experiment(spec, plan)
        def sample(case):
            score = 100. if case["solver"] == "dp" else 90.
            return {**_case_metadata(case), "status": "completed", "race_time_s": score, "objective_value": score,
                    "reference_type": "exact_analytical" if case["solver"] == "dp" else None}
        with patch("f1lab.experiments.runner.ProcessPoolExecutor", ImmediatePool), patch("f1lab.experiments.runner.run_case", side_effect=sample):
            result = ExperimentRunner(self.store)._run_locked(spec, plan, experiment_id, None, None)
        greedy = next(row for row in result["runs"] if row["solver"] == "greedy")
        self.assertEqual(greedy["status"], "invalid")
        self.assertEqual(greedy["raw_reference_gap_s"], -10)
        self.assertEqual(greedy["optimality_gap_pct"], -10)
        self.assertIn("exact_reference_violation", greedy["violations"])

    def test_top_replay_cancel_keeps_original_measurement(self):
        from f1lab.experiments.runner import _case_metadata
        spec = {"scenarios": [{"model_mode": "full_2d", "model_profile": "synthetic_generic", "total_laps": 2}],
                "solvers": ["greedy"], "optimizer_seeds": [1], "replay_policy": {"mode": "top", "count": 1}}
        plan = expand_experiment(spec)
        experiment_id = self.store.create_experiment(spec, plan)
        state = {"replaying": False}
        class ReplayPendingPool(ImmediatePool):
            def submit(self, function, case):
                if case.get("replay"):
                    state["replaying"] = True
                    return Future()
                return super().submit(function, case)
        def sample(case):
            return {**_case_metadata(case), "status": "completed", "race_time_s": 100., "objective_value": 100.}
        with patch("f1lab.experiments.runner.ProcessPoolExecutor", ReplayPendingPool), patch("f1lab.experiments.runner.run_case", side_effect=sample):
            result = ExperimentRunner(self.store)._run_locked(spec, plan, experiment_id, None, lambda: state["replaying"])
        self.assertEqual(result["status"], "cancelled")
        self.assertEqual(result["runs"][0]["status"], "completed")
        self.assertEqual(result["runs"][0]["race_time_s"], 100)
        self.assertIn("replay cancelled", result["runs"][0]["replay_error"])

    def test_cancel_before_start_records_all_and_resumes(self):
        spec = small_spec()
        cancelled = ExperimentRunner(self.store).run(spec, cancel_check=lambda: True)
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(len(cancelled["runs"]), 8)
        self.assertTrue(all(row["status"] == "cancelled" for row in cancelled["runs"]))
        self.assertEqual(cancelled["summary"]["requested_count"], 8)
        self.assertEqual(cancelled["summary"]["successful_count"], 0)
        self.assertTrue(all(not group["eligible_for_ranking"] for group in cancelled["summary"]["groups"]))
        resumed = ExperimentRunner(self.store, workers=2).run(spec, experiment_id=cancelled["id"])
        self.assertEqual(resumed["summary"]["successful_count"], 8)

    def test_cancel_running_records_interruption_and_retains_completed(self):
        spec = small_spec()
        state = {"running": False}
        def progress(value):
            if value["running"]:
                state["running"] = True
        cancelled = ExperimentRunner(self.store, workers=1).run(spec, progress_callback=progress,
                                                             cancel_check=lambda: state["running"])
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(cancelled["progress"]["interrupted"], 1)
        self.assertEqual(cancelled["progress"]["cancelled"], 7)
        resumed = ExperimentRunner(self.store, workers=2).run(spec, experiment_id=cancelled["id"])
        self.assertEqual(resumed["summary"]["successful_count"], 8)


if __name__ == "__main__":
    unittest.main()

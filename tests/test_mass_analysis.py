"""Offline analysis checks; no changes to scientific source or running campaigns."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from f1lab.config import configuration_hash
from f1lab.experiments.statistics import compare_runs, summarize_results

MODULE = Path(__file__).resolve().parents[1] / "scripts" / "analyze_mass_results.py"
spec = importlib.util.spec_from_file_location("mass_analysis", MODULE)
analysis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analysis)


def fixture(*, missing=False, physical=False):
    cases, rows = [], []
    mode = "full_2d" if physical else "analytical"
    for cohort, track in (("c1", "monza"), ("c2", "silverstone")):
        for seed in (1, 2):
            for solver in ("daga", "sga"):
                case = {"id": f"{cohort}-{seed}-{solver}", "cohort_id": cohort, "solver": solver,
                    "pace": "balanced", "racing_line": "center", "optimizer_seed": seed,
                    "environment_seed": 10, "scenario": {"model_mode": mode, "total_laps": 5,
                    "track_id": track, "model_profile": "synthetic_generic", "random_sc": physical},
                    "replan": physical, "ablation_name": "baseline",
                    "optimizer": {"population": 2, "generations": 3, "evaluation_budget": 6}}
                cases.append(case)
                base = 100 if cohort == "c1" else 1000
                race = base + (0 if solver == "daga" else 10)
                objective = race + (30 if solver == "daga" else 0)
                events = [{"kind": "sc_start"}, {"kind": "replan_decision", "car_id": "candidate", "evaluations": 12}] if physical else []
                row = {**case, "track_id": track, "model_mode": mode, "model_profile": "synthetic_generic",
                    "status": "completed", "violations": [], "race_time_s": race, "objective_value": objective,
                    "runtime_s": 2., "optimizer_runtime_s": .5, "simulation_runtime_s": 1., "evaluation_count": 6,
                    "surrogate_residual_s": 2. if physical else None, "events": events,
                    "history": {"best_so_far": [objective, objective, objective], "evaluations": [2, 4, 6],
                                "pc": [.8, .8, .8], "pm": [.15, .15, .15]},
                    "manifest": {"case": deepcopy(case), "effective_scenario": case["scenario"],
                                 "configuration": {"model": {"circuit": track}}, "realized_event_schedule": [{"kind": "sc"}]}}
                if not (missing and row["id"] == "c1-2-sga"):
                    rows.append(row)
    stage = {"id": "tuning", "role": "tuning", "name": "Tuning", "case_ids": [c["id"] for c in cases],
             "experiment_plan": {"cases": cases}}
    reused = {**deepcopy(stage), "id": "validation", "role": "validation", "name": "Reuse"}
    summary = summarize_results(rows, cases=cases)
    comparisons = compare_runs(rows, cases=cases)
    report = {"campaign_id": "fixture", "status": "completed", "name": "Fixture", "runs": rows,
              "summary": summary, "comparisons": comparisons, "source_fingerprint": "frozen",
              "stages": [{"id": s["id"], "role": s["role"], "name": s["name"], "status": "completed",
                          "summary": summary, "comparisons": comparisons} for s in (stage, reused)]}
    plan = {"cases": cases, "stages": [stage, reused], "requested_stage_runs": len(cases) * 2}
    return {"id": "fixture", "path": "fixture.json", "checksum": "fixture-checksum", "status": "completed",
            "report": report, "plan": plan}


class TestMassAnalysis(unittest.TestCase):
    def test_objective_and_race_contrasts_separate_no_cross_map_mean(self):
        tables = analysis.analyze([fixture()])
        self.assertEqual(len(tables["runs"]), 8)  # Reused stage is not another replicate.
        self.assertEqual(tables["campaigns"][0]["requested_stage_runs"], 16)
        groups = [g for g in tables["groups"] if g["scope"] == "tuning"]
        self.assertEqual({g["cohort_id"] for g in groups}, {"c1", "c2"})
        daga = next(g for g in groups if g["cohort_id"] == "c1" and g["solver"] == "daga")
        self.assertEqual(daga["race_rank"], 1)
        self.assertEqual(daga["objective_rank"], 2)
        self.assertEqual(daga["race_time_mean_s"], 100)
        self.assertEqual(daga["objective_value_mean"], 130)
        self.assertTrue(any("raw-time" in warning for warning in daga["warnings"]))
        self.assertEqual({test["metric"] for test in tables["comparisons"]}, {"race_time_s", "objective_value"})
        for test in tables["comparisons"]:
            twin = next(t for t in tables["comparisons"] if t["scope"] == "campaign" and t["metric"] == test["metric"]
                        and t["cohort_id"] == test["cohort_id"])
            self.assertEqual(test["analysis_holm_p_value"], twin["analysis_holm_p_value"])

    def test_missing_pairs_never_get_survivor_inference_or_rank(self):
        tables = analysis.analyze([fixture(missing=True)])
        self.assertEqual(tables["campaigns"][0]["missing_count"], 1)
        absent = next(r for r in tables["runs"] if r["run_id"] == "c1-2-sga")
        self.assertEqual(absent["status"], "missing")
        for test in tables["comparisons"]:
            if test["cohort_id"] == "c1":
                self.assertEqual(test["reason"], "incomplete_or_failed_pairs")
                self.assertIsNone(test["analysis_holm_p_value"])
                self.assertIsNone(test["difference_ci"])
        self.assertTrue(all(g["objective_rank"] is None for g in tables["groups"] if g["cohort_id"] == "c1"))

    def test_event_cost_no_effect_and_convergence_derived_from_rows(self):
        tables = analysis.analyze([fixture(physical=True)])
        self.assertTrue(all(r["replan_evaluation_count"] == 12 for r in tables["runs"]))
        self.assertTrue(all(r["evaluation_count"] == 6 for r in tables["runs"]))
        self.assertTrue(all(r["replan_no_strategy_update"] for r in tables["runs"]))
        self.assertTrue(all(r["first_final_best_generation"] == 1 for r in tables["runs"]))
        text = analysis.markdown(tables)
        self.assertIn("suffix evaluations", text)
        self.assertIn(".025", text)
        self.assertIn("30 vòng", text)
        self.assertIn("không phải optimality gap", text)

    def test_report_only_preserves_denominator_and_does_not_invent_objective_test(self):
        source = fixture(missing=True)
        source["plan"] = None
        tables = analysis.analyze([source])
        self.assertEqual(tables["campaigns"][0]["requested_count"], 8)
        self.assertEqual(tables["campaigns"][0]["missing_count"], 1)
        self.assertEqual(len(tables["runs"]), 7)
        self.assertFalse(any(t["metric"] == "objective_value" for t in tables["comparisons"]))
        self.assertTrue(any("Report-only" in w["warning"] for w in tables["warnings"]))

    def test_load_rejects_live_reports_duplicate_sources_and_invalid_report(self):
        source = fixture()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "report.json").write_text(json.dumps(source["report"]))
            state = {"status": "running", "plan": source["plan"]}
            (root / "campaign.json").write_text(json.dumps(state))
            with self.assertRaisesRegex(ValueError, "đang chạy"):
                analysis.load_inputs([root])
            state["status"] = "completed"
            (root / "campaign.json").write_text(json.dumps(state))
            loaded = analysis.load_inputs([root])
            self.assertEqual(loaded[0]["plan"], source["plan"])
            second = root / "second.json"
            second.write_text(json.dumps(source["report"]))
            with self.assertRaisesRegex(ValueError, "lặp input"):
                analysis.load_inputs([root, second])

    def test_exact_dp_join_matches_configuration_not_stage_seed_or_raw_time(self):
        source = fixture()
        rows = source["report"]["runs"]
        reference = deepcopy(rows[0])
        reference.update(id="dp-other-stage-seed", solver="dp", optimizer_seed=999,
                         objective_value=120., race_time_s=120., reference_type="exact_analytical")
        reference["manifest"]["configuration_hash"] = configuration_hash(reference["manifest"]["configuration"])
        dp_case = {k: reference[k] for k in ("id", "cohort_id", "solver", "pace", "racing_line", "optimizer_seed", "environment_seed", "scenario", "optimizer")}
        source["plan"]["cases"].append(dp_case)
        source["plan"]["stages"].append({"id": "reference", "role": "reference", "case_ids": [dp_case["id"]],
                                        "experiment_plan": {"cases": [dp_case]}})
        rows.append(reference)
        source["report"]["summary"] = summarize_results(rows, cases=source["plan"]["cases"])
        source["report"]["comparisons"] = compare_runs(rows, cases=source["plan"]["cases"])
        tables = analysis.analyze([source])
        daga = next(r for r in tables["exact_reference_join"] if r["run_id"] == "c1-1-daga")
        self.assertEqual(daga["signed_reference_gap_s"], 10)  # Objective130-ref120, not race100-ref120.
        self.assertEqual(daga["reference_run_ids"], ["dp-other-stage-seed"])
        self.assertIsNone(daga["p_value"])
        negative = next(r for r in tables["exact_reference_join"] if r["run_id"] == "c1-1-sga")
        self.assertEqual(negative["signed_reference_gap_s"], -10)
        self.assertEqual(negative["reference_status"], "negative_reference_violation")
        self.assertFalse(negative["eligible_for_gap_interpretation"])
        other = next(r for r in tables["exact_reference_join"] if r["run_id"] == "c2-1-daga")
        self.assertEqual(other["reference_status"], "no_matching_exact_reference")
        self.assertIsNone(other["reference_objective_value"])

    def test_cli_envelope_source_fingerprint_falls_back_to_plan(self):
        source = fixture()
        source["report"].pop("source_fingerprint", None)
        source["plan"]["source_fingerprint"] = "plan-level-verified-source"
        tables = analysis.analyze([source])
        self.assertEqual(tables["campaigns"][0]["source_fingerprint"], "plan-level-verified-source")
        self.assertTrue(all(row["source_fingerprint"] == "plan-level-verified-source" for row in tables["runs"]))

    def test_raw_csv_safe_formulas_and_plot_artifacts(self):
        source = fixture()
        source["report"]["runs"][0]["error"] = "=HYPERLINK(unsafe)"
        tables = analysis.analyze([source])
        with tempfile.TemporaryDirectory() as temp:
            path = analysis.write_outputs(tables, temp, plots=True)
            self.assertTrue(path.is_file())
            raw = (Path(temp) / "runs.csv").read_text(encoding="utf-8-sig")
            self.assertIn("'=HYPERLINK", raw)
            self.assertTrue((Path(temp) / "stage_status.png").is_file())
            self.assertTrue((Path(temp) / "paired_objective.svg").is_file())
            self.assertEqual(len(list(Path(temp).glob("*.csv"))), 8)


if __name__ == "__main__":
    unittest.main()

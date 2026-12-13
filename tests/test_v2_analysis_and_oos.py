from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from f1lab.config import configuration_hash
from f1lab.experiments.statistics import compare_runs, summarize_results
from scripts.evaluate_tyre_oos import evaluate_datasets

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


analysis = _load("v2_mass_analysis", "scripts/analyze_mass_results.py")
plotter = _load("v2_mass_plots", "scripts/plot_mass_report.py")
finalizer = _load("v2_finalizer", "scripts/finalize_report_analysis.py")


def _v2_source_fixture():
    cases, rows = [], []
    policy = {"forecast_mode": "sc_lap", "forecast_sc_laps": 1.0, "min_gain_s": 1.0}
    specs = [
        ("dp", None, None, "v2_analytical_exact_reference", "reference", False, None, 95.0),
        ("daga_v2", "uniform", 100, "v2_analytical_ga_budget_sweep", "tuning", False, "baseline_uniform", 99.0),
        ("daga_v2", "uniform", 400, "v2_analytical_ga_budget_sweep", "tuning", False, "baseline_uniform", 96.5),
        ("daga_v2", "capacity_aware", 100, "v2_analytical_prior_comparison", "tuning", False, "baseline_capacity_aware", 98.0),
        ("daga_v2", "capacity_aware", 400, "v2_analytical_prior_comparison", "tuning", False, "baseline_capacity_aware", 96.0),
        ("sga", None, 100, "v2_analytical_ga_budget_sweep", "tuning", False, "baseline", 100.0),
        ("sga", None, 400, "v2_analytical_ga_budget_sweep", "tuning", False, "baseline", 97.5),
        ("beam", None, 400, "v2_analytical_beam_budget_matched", "tuning", False, "baseline", 95.5),
        ("daga_v2", "uniform", 400, "v2_analytical_clean_ablation", "ablation", False, "no_split_merge", 98.5),
    ]
    stage_cases = {}
    for idx, (solver, prior, budget, stage_id, role, replan, ablation, obj) in enumerate(specs):
        opt = {"population": 20, "generations": 20 if budget == 400 else 5}
        if budget is not None:
            opt["evaluation_budget"] = budget
        if solver == "daga_v2":
            opt["variant"] = "v2"
            if prior is not None:
                opt["init_prior"] = prior
        scenario = {
            "model_mode": "analytical",
            "model_profile": "legacy_monza",
            "track_id": "monza",
            "total_laps": 53,
            "temperature_c": 42,
            "pit_loss_s": 23,
            "replanning_policy": policy if replan else None,
        }
        if not replan:
            scenario.pop("replanning_policy")
        case_id = f"v2-case-{idx}"
        case = {
            "id": case_id,
            "cohort_id": "v2-monza-42-23",
            "solver": solver,
            "pace": "balanced",
            "racing_line": "center",
            "optimizer_seed": 101,
            "environment_seed": 1001,
            "scenario": scenario,
            "replan": replan,
            "ablation_name": ablation or "baseline",
            "optimizer": opt,
        }
        cases.append(case)
        stage_cases.setdefault((stage_id, role), []).append(case)
        cfg = {"model": {"circuit": "monza"}, "total_laps": 53, "temperature_c": 42, "pit_loss": 23}
        rows.append({
            **case,
            "track_id": "monza",
            "model_mode": "analytical",
            "model_profile": "legacy_monza",
            "status": "completed",
            "violations": [],
            "race_time_s": obj,
            "objective_value": obj,
            "reference_type": "exact_analytical" if solver == "dp" else None,
            "runtime_s": 0.5,
            "optimizer_runtime_s": 0.4,
            "simulation_runtime_s": 0.1,
            "evaluation_count": budget or 1200,
            "events": [
                {"kind": "sc_start"},
                {"kind": "replan_decision", "car_id": "candidate", "evaluations": 10, "hysteresis_blocked": True},
            ] if replan else [],
            "history": {"best_so_far": [obj + 1.0, obj], "evaluations": [20, budget or 40]},
            "manifest": {
                "case": deepcopy(case),
                "effective_scenario": scenario,
                "configuration": cfg,
                "configuration_hash": configuration_hash(cfg),
                "realized_event_schedule": [],
            },
        })

    # Share v2-case-2 (baseline_uniform) into v2_analytical_clean_ablation just as plan_campaign deduplicates.
    stage_cases[("v2_analytical_clean_ablation", "ablation")].insert(0, cases[2])

    # Also test a replan row with sc_lap policy + hysteresis_blocked_count
    replan_case = deepcopy(cases[2])
    replan_case.update(id="v2-case-replan", replan=True)
    replan_case["scenario"] = {**replan_case["scenario"], "replanning_policy": policy}
    cases.append(replan_case)
    stage_cases[("v2_30lap_sc_replanning_policies", "replanning")] = [replan_case]
    replan_row = deepcopy(rows[2])
    replan_row.update(
        id="v2-case-replan",
        replan=True,
        scenario=replan_case["scenario"],
        events=[{"kind": "sc_start"}, {"kind": "replan_decision", "car_id": "candidate", "evaluations": 8, "hysteresis_blocked": True}],
    )
    replan_row["manifest"]["case"] = deepcopy(replan_case)
    replan_row["manifest"]["effective_scenario"] = replan_case["scenario"]
    rows.append(replan_row)

    stages = [
        {"id": sid, "role": role, "name": sid, "case_ids": [c["id"] for c in scs], "experiment_plan": {"cases": scs}}
        for (sid, role), scs in stage_cases.items()
    ]
    summary = summarize_results(rows, cases=cases)
    comparisons = compare_runs(rows, cases=cases)
    report = {
        "campaign_id": "campaign-v2test",
        "status": "completed",
        "name": "v2 Fixture",
        "runs": rows,
        "summary": summary,
        "comparisons": comparisons,
        "source_fingerprint": "frozen-v2",
        "stages": [{"id": s["id"], "role": s["role"], "name": s["name"], "status": "completed", "summary": summary, "comparisons": comparisons} for s in stages],
    }
    plan = {"cases": cases, "stages": stages, "requested_stage_runs": len(cases)}
    return {"id": "campaign-v2test", "path": "fixture.json", "checksum": "chk", "status": "completed", "report": report, "plan": plan}


class V2AnalysisPlotsAndOOSTests(unittest.TestCase):
    def test_v2_analyze_plots_and_timestep_audit_rendering(self):
        source = _v2_source_fixture()
        tables = analysis.analyze([source])
        treatments = {r["treatment"] for r in tables["runs"]}
        self.assertTrue(any("prior=capacity_aware" in t for t in treatments))
        self.assertTrue(any("prior=uniform" in t for t in treatments))
        self.assertTrue(any("policy=sc_lap:g=1.0" in t for t in treatments))
        replan_run = next(r for r in tables["runs"] if r["run_id"] == "v2-case-replan")
        self.assertEqual(replan_run["hysteresis_blocked_count"], 1)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            analysis_dir = root / "analysis"
            analysis.write_outputs(tables, analysis_dir, plots=True)
            self.assertEqual(len(list(analysis_dir.glob("*.csv"))), 8)

            audit_json = root / "timestep_audit.json"
            audit_json.write_text(json.dumps({
                "timesteps": [0.05, 0.025, 0.0125],
                "results": [
                    {"solver": "daga_v2", "runs": {"0.05": {"race_time_s": 2500.2}, "0.025": {"race_time_s": 2500.1}, "0.0125": {"race_time_s": 2500.05}}},
                    {"solver": "sga", "runs": {"0.05": {"race_time_s": 2502.3}, "0.025": {"race_time_s": 2502.15}, "0.0125": {"race_time_s": 2502.08}}},
                ],
                "paired_cells": [
                    {"track_id": "monza", "pace": "balanced", "temperature_c": 30, "solver_a": "daga_v2", "solver_b": "sga",
                     "margin_a_minus_b_by_dt": {"0.05": -2.1, "0.025": -2.05, "0.0125": -2.03},
                     "max_margin_drift_s": 0.07, "sign_consistent": True, "resolved_above_discretization": True},
                ],
            }), encoding="utf-8")

            fig_dir = root / "figs"
            manifest = plotter.render(analysis_dir, fig_dir, timestep_audit=audit_json)
            self.assertIn("exact_gap_budget_legacy_monza.png", manifest["artifacts"])
            self.assertIn("budget_pair_outcomes.png", manifest["artifacts"])
            self.assertIn("ablation_paired_deltas.png", manifest["artifacts"])
            self.assertIn("timestep_convergence_audit.png", manifest["artifacts"])
            self.assertTrue((fig_dir / "timestep_audit_summary.csv").is_file())

    def test_finalize_discover_and_v2_args(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            camp_dir = root / "campaigns" / "campaign-abc123"
            camp_dir.mkdir(parents=True)
            review_dir = root / "review"
            audit_file = root / "audit.json"
            oos_file = root / "oos.json"
            audit_file.write_text("{}")
            oos_file.write_text("{}")
            verified = {"campaign_id": "campaign-abc123", "source_fingerprint": "fp-v2",
                        "requested": 10, "successful": 10, "all_trials_successful": True}
            with patch.object(finalizer, "verify", return_value=verified) as v_mock, \
                 patch.object(finalizer.subprocess, "run") as run_mock:
                with patch("sys.argv", [
                    "finalize", "--study-root", str(root), "--review-dir", str(review_dir),
                    "--discover", "--timestep-audit", str(audit_file), "--tyre-oos-summary", str(oos_file),
                ]):
                    finalizer.main()
            v_mock.assert_called_once_with(camp_dir.resolve())
            self.assertEqual(run_mock.call_count, 2)
            ledger = json.loads((review_dir / "FINAL_EVIDENCE_LEDGER.json").read_text(encoding="utf-8"))
            self.assertEqual(ledger["requested_total"], 10)
            self.assertIsNotNone(ledger["timestep_audit_sha256"])
            self.assertIsNotNone(ledger["tyre_oos_summary_sha256"])

    def test_evaluate_tyre_oos_end_to_end(self):
        monza = ROOT / "src" / "data" / "monza_2023" / "clean_laps.parquet"
        if not monza.is_file():
            self.skipTest("monza_2023 clean_laps.parquet not present")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "oos"
            payload = evaluate_datasets(ROOT / "src" / "data", out, circuits=["monza"], make_plots=True)
            self.assertEqual(len(payload["rows"]), 2)
            for fname in (
                "tyre_oos_summary.csv",
                "tyre_oos_summary.json",
                "tab_tyre_oos.tex",
                "fig_tyre_oos_comparison.png",
                "fig_tyre_oos_comparison.svg",
            ):
                self.assertTrue((out / fname).is_file(), msg=f"Missing {fname}")
            tex = (out / "tab_tyre_oos.tex").read_text(encoding="utf-8")
            self.assertIn(r"\label{tab:tyre_oos}", tex)


if __name__ == "__main__":
    unittest.main()

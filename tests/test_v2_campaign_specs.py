import json
from pathlib import Path
import unittest

from f1lab.campaigns.planning import plan_campaign
from f1lab.experiments.runner import expand_experiment, run_case
from scripts.prepare_v2_study import (
    build_v2_analytical_benchmark,
    build_v2_matched_timestep_audit,
    build_v2_physical_30lap_campaign,
)
from scripts.run_matched_timestep_audit import run_matched_audit

ROOT = Path(__file__).resolve().parents[1]
V2_DIR = ROOT / "configs" / "campaigns" / "v2"


class V2CampaignSpecsTests(unittest.TestCase):
    def test_saved_json_specs_match_builders_and_pass_plan_campaign(self):
        expected = {
            "v2_analytical_benchmark.json": build_v2_analytical_benchmark(),
            "v2_physical_30lap_campaign.json": build_v2_physical_30lap_campaign(),
            "v2_matched_timestep_audit.json": build_v2_matched_timestep_audit(),
        }
        for filename, builder_spec in expected.items():
            path = V2_DIR / filename
            self.assertTrue(path.is_file(), msg=f"Missing generated spec {path}")
            disk_spec = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(disk_spec, builder_spec)
            planned = plan_campaign(disk_spec)
            self.assertLessEqual(planned["total_runs"], disk_spec["budget"]["max_cases"])
            self.assertLessEqual(planned["estimated_evaluations"], disk_spec["budget"]["max_evaluations"])
            self.assertTrue(planned["cpu_only"])

    def test_analytical_and_30lap_and_timestep_coverage(self):
        analytic = build_v2_analytical_benchmark()
        analytic_plan = plan_campaign(analytic)
        analytic_solvers = {c["solver"] for c in analytic_plan["cases"]}
        self.assertEqual(analytic_solvers, {"dp", "beam", "greedy", "daga", "daga_v2", "sga"})
        priors = {c["optimizer"].get("init_prior") for c in analytic_plan["cases"] if c["solver"] == "daga_v2"}
        self.assertTrue({"uniform", "capacity_aware"}.issubset(priors))

        phys = build_v2_physical_30lap_campaign()
        phys_plan = plan_campaign(phys)
        modes = {c["scenario"]["model_mode"] for c in phys_plan["cases"]}
        self.assertEqual(modes, {"track_based", "full_2d"})
        policies = {
            c["scenario"].get("replanning_policy", {}).get("forecast_mode")
            for c in phys_plan["cases"]
            if c["replan"]
        }
        self.assertEqual(policies, {"fixed", "sc_lap"})
        mc_envs = {
            c["environment_seed"]
            for stage in phys_plan["stages"]
            if stage["id"] == "v2_30lap_sc_monte_carlo"
            for c in stage["experiment_plan"]["cases"]
        }
        self.assertEqual(len(mc_envs), 50)

        audit = build_v2_matched_timestep_audit()
        audit_plan = plan_campaign(audit)
        dts = {c["scenario"]["timestep_s"] for c in audit_plan["cases"]}
        self.assertEqual(dts, {0.05, 0.025, 0.0125})
        audit_solvers = {c["solver"] for c in audit_plan["cases"]}
        self.assertEqual(audit_solvers, {"daga_v2", "sga", "beam"})


class MatchedTimestepAuditTests(unittest.TestCase):
    def test_matched_audit_runs_both_competitors_across_three_timesteps(self):
        spec = {
            "scenarios": [
                {
                    "model_mode": "full_2d",
                    "model_profile": "synthetic_generic",
                    "track_id": "monza",
                    "total_laps": 2,
                    "temperature_c": 35,
                    "pit_service_s": 2.5,
                    "timestep_s": 0.05,
                    "sample_interval_s": 2.0,
                    "max_time_s": 600,
                    "rules": {"min_stint_length": 1, "max_stops": 1, "cliff_mode": "hard"},
                }
            ],
            "solvers": ["daga_v2", "sga"],
            "paces": ["balanced"],
            "racing_lines": ["center"],
            "optimizer_seeds": [42],
            "environment_seeds": [101],
            "optimizer": {"population": 4, "generations": 1, "evaluation_budget": 4},
        }
        plan = expand_experiment(spec)
        report = {"runs": [run_case(case) for case in plan["cases"]]}
        summary = run_matched_audit(
            report,
            solvers=("daga_v2", "sga"),
            timesteps=(0.05, 0.025, 0.0125),
            tracks=("monza",),
            paces=("balanced",),
            total_laps=2,
            pit_service_s=2.5,
            workers=1,
        )
        self.assertEqual(summary["paired_count"], 1)
        self.assertEqual(len(summary["results"]), 2)
        for item in summary["results"]:
            self.assertEqual(set(item["runs"].keys()), {"0.05", "0.025", "0.0125"})
            self.assertIsNotNone(item["delta_05_025_s"])
            self.assertIsNotNone(item["delta_025_0125_s"])
            self.assertIsNotNone(item["richardson_extrapolated_s"])
        cell = summary["paired_cells"][0]
        self.assertEqual(set(cell["margin_a_minus_b_by_dt"].keys()), {"0.05", "0.025", "0.0125"})
        self.assertIsNotNone(cell["max_margin_drift_s"])


if __name__ == "__main__":
    unittest.main()

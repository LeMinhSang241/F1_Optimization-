"""Generate predeclared v2 Q1/Q2 campaign specifications without modifying frozen v1 configs.

Writes predeclared multi-stage campaign JSON specs under ``configs/campaigns/v2/``:
  1. ``v2_analytical_benchmark.json``      -- 52/53-lap exact DP vs DAGA-v1/v2, SGA, Beam, Greedy & clean ablations
  2. ``v2_physical_30lap_campaign.json``   -- 30-lap track_based, full_2d, SC/VSC replanning, 50-seed MC, Arena, Holdout
  3. ``v2_matched_timestep_audit.json``    -- Matched dt = 0.05 / 0.025 / 0.0125 s competitor audit
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_OUT = ROOT / "configs" / "campaigns" / "v2"
LIMITS = {"max_runs": 10000, "max_evaluations": 100000000}


def _matrix(
    scenarios: List[Dict[str, Any]],
    *,
    solvers: List[str],
    seeds: List[int],
    env: List[int] | None = None,
    paces: List[str] | None = None,
    ablations: List[Dict[str, Any]] | None = None,
    optimizer: Dict[str, Any] | None = None,
    replanning: List[bool] | None = None,
) -> Dict[str, Any]:
    spec: Dict[str, Any] = {
        "scenarios": deepcopy(scenarios),
        "solvers": list(solvers),
        "optimizer_seeds": list(seeds),
        "environment_seeds": list(env) if env is not None else [1001],
        "paces": list(paces) if paces is not None else ["balanced"],
        "racing_lines": ["center"],
        "optimizer": deepcopy(optimizer) if optimizer is not None else {
            "population": 20, "generations": 20, "evaluation_budget": 400,
        },
        "limits": dict(LIMITS),
        "replay_policy": "none",
    }
    if ablations is not None:
        spec["ablations"] = deepcopy(ablations)
    if replanning is not None:
        spec["replanning"] = list(replanning)
    return spec


def _stage(stage_id: str, name: str, role: str, spec: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": stage_id, "name": name, "role": role, "spec": spec}


def _analytical_scenarios() -> List[Dict[str, Any]]:
    return [
        {
            "model_mode": "analytical",
            "model_profile": profile,
            "track_id": track,
            "total_laps": laps,
            "temperature_c": temp,
            "pit_loss_s": pit,
            "rules": {"min_stint_length": 4, "max_stops": 3, "cliff_mode": "hard"},
        }
        for profile, track, laps in (("legacy_monza", "monza", 53), ("legacy_silverstone", "silverstone", 52))
        for temp in (24, 42, 55)
        for pit in (12, 23, 35)
    ]


def build_v2_analytical_benchmark() -> Dict[str, Any]:
    """Predeclared 52/53-lap analytical campaign comparing DP, Beam, DAGA-v1/v2, SGA, Greedy & ablations."""
    analytical = _analytical_scenarios()
    budgets = [
        {"name": f"budget_{b}", "optimizer": {"generations": b // 20, "evaluation_budget": b}}
        for b in (100, 400, 1200)
    ]
    cap_budgets = [
        {"name": f"cap_budget_{b}", "optimizer": {"generations": b // 20, "evaluation_budget": b}}
        for b in (100, 400, 1200)
    ]
    ablation_scenarios = [analytical[0], analytical[4], analytical[13], analytical[17]]
    ablations = [
        {"name": "baseline_uniform", "optimizer": {"init_prior": "uniform"}},
        {"name": "baseline_capacity_aware", "optimizer": {"init_prior": "capacity_aware"}},
        {"name": "no_adaptive", "optimizer": {"adaptive": False}},
        {"name": "no_chaos", "optimizer": {"chaos": False}},
        {"name": "no_split_merge", "optimizer": {"split_merge": False}},
        {"name": "neutral_repair", "optimizer": {"physics_repair": False}},
    ]
    return {
        "schema_version": 1,
        "name": "v2 Analytical Benchmark (DP, Beam, DAGA-v1/v2, SGA, Greedy & Clean Ablations)",
        "description": (
            "Paired full-distance (52/53-lap) analytical comparison with exact DP ground truth, "
            "deterministic Surrogate Beam Search baseline, DAGA-v1 audit control, DAGA-v2 (uniform & "
            "capacity-aware priors), SGA, Greedy, and single-projection/rate-preserving ablations."
        ),
        "budget": {
            "max_cases": 10000,
            "max_evaluations": 50000000,
            "max_wall_time_s": 43200,
            "max_workers": 6,
        },
        "stages": [
            _stage(
                "v2_analytical_exact_reference",
                "Exact DP, full-grid Beam Search & Greedy baselines",
                "reference",
                _matrix(
                    analytical,
                    solvers=["dp", "beam", "greedy"],
                    seeds=[101],
                    optimizer={"beam_width": 16, "length_candidates": 24},
                ),
            ),
            _stage(
                "v2_analytical_beam_budget_matched",
                "Budget-matched deterministic Surrogate Beam Search",
                "tuning",
                _matrix(
                    analytical,
                    solvers=["beam"],
                    seeds=[101],
                    ablations=budgets,
                    optimizer={"beam_width": 16, "length_candidates": 24},
                ),
            ),
            _stage(
                "v2_analytical_ga_budget_sweep",
                "Paired GA budget response (DAGA-v1 vs DAGA-v2 uniform vs SGA)",
                "tuning",
                _matrix(
                    analytical,
                    solvers=["daga", "daga_v2", "sga"],
                    seeds=list(range(101, 121)),
                    ablations=budgets,
                    optimizer={"population": 20},
                ),
            ),
            _stage(
                "v2_analytical_prior_comparison",
                "DAGA-v2 capacity-aware prior across matched budgets",
                "tuning",
                _matrix(
                    analytical,
                    solvers=["daga_v2"],
                    seeds=list(range(101, 121)),
                    ablations=cap_budgets,
                    optimizer={"population": 20, "init_prior": "capacity_aware"},
                ),
            ),
            _stage(
                "v2_analytical_clean_ablation",
                "DAGA-v2 rate-preserving single-projection mechanism ablation",
                "ablation",
                _matrix(
                    ablation_scenarios,
                    solvers=["daga_v2"],
                    seeds=list(range(101, 131)),
                    ablations=ablations,
                    optimizer={"population": 20, "generations": 20, "evaluation_budget": 400},
                ),
            ),
        ],
    }


def build_v2_physical_30lap_campaign() -> Dict[str, Any]:
    """Predeclared 30-lap track_based/full_2d/MC-SC/Arena/Holdout campaign for v2."""
    track_scenarios = [
        {
            "model_mode": "track_based",
            "model_profile": "synthetic_generic",
            "track_id": track,
            "total_laps": 30,
            "temperature_c": temp,
            "pit_loss_s": pit,
            "rules": {"min_stint_length": 3, "max_stops": 3, "cliff_mode": "hard"},
        }
        for track in ("monza", "silverstone", "bahrain", "barcelona")
        for temp in (24, 42, 55)
        for pit in (10, 25)
    ]
    full_scenarios = [
        {
            "model_mode": "full_2d",
            "model_profile": "synthetic_generic",
            "track_id": track,
            "total_laps": 30,
            "temperature_c": temp,
            "pit_service_s": service,
            "timestep_s": 0.05,
            "sample_interval_s": 2.0,
            "max_time_s": 6500,
            "rules": {"min_stint_length": 3, "max_stops": 3, "cliff_mode": "hard"},
        }
        for track in ("monza", "silverstone", "bahrain", "barcelona")
        for temp in (30, 50)
        for service in (2.5, 12.0)
    ]
    sc_base = [
        {
            "model_mode": "full_2d",
            "model_profile": "synthetic_generic",
            "track_id": track,
            "total_laps": 30,
            "temperature_c": 42,
            "timestep_s": 0.05,
            "max_time_s": 7200,
            "rules": {"min_stint_length": 3, "max_stops": 3, "cliff_mode": "hard"},
            "events": [{"kind": kind, "start_s": when, "duration_s": 45}],
        }
        for track in ("monza", "silverstone")
        for kind in ("sc", "vsc")
        for when in (600, 1500, 2200)
    ]
    replan_policies = [
        {"forecast_mode": "fixed", "flag_forecast_s": 20.0, "min_gain_s": 0.0},
        {"forecast_mode": "sc_lap", "forecast_sc_laps": 1.0, "min_gain_s": 0.0},
        {"forecast_mode": "sc_lap", "forecast_sc_laps": 1.0, "min_gain_s": 1.0},
        {"forecast_mode": "sc_lap", "forecast_sc_laps": 1.0, "min_gain_s": 2.5},
    ]
    sc_policy_scenarios = [
        {**deepcopy(base), "replanning_policy": deepcopy(pol)}
        for base in sc_base
        for pol in replan_policies
    ]
    mc_sc_scenarios = [
        {
            "model_mode": "full_2d",
            "model_profile": "synthetic_generic",
            "track_id": track,
            "total_laps": 30,
            "temperature_c": 42,
            "timestep_s": 0.05,
            "max_time_s": 7200,
            "random_sc": True,
            "random_sc_count": 2,
            "replanning_policy": {"forecast_mode": "sc_lap", "forecast_sc_laps": 1.0, "min_gain_s": 1.0},
            "rules": {"min_stint_length": 3, "max_stops": 3, "cliff_mode": "hard"},
        }
        for track in ("monza", "silverstone")
    ]
    field = [
        {"id": "reference-balanced", "strategy": [["Medium", 15], ["Hard", 15]], "pace": "balanced"},
        {"id": "reference-save", "strategy": [["Hard", 18], ["Medium", 12]], "pace": "save"},
    ]
    arena_scenarios = [
        {
            "model_mode": "full_2d",
            "model_profile": "synthetic_generic",
            "race_mode": "arena",
            "track_id": track,
            "total_laps": 30,
            "temperature_c": 42,
            "timestep_s": 0.05,
            "max_time_s": 7200,
            "rules": {"min_stint_length": 3, "max_stops": 3, "cliff_mode": "hard"},
            "reference_field": field,
            "grid_rotation": True,
        }
        for track in ("monza", "bahrain")
    ]
    holdout_scenarios = [
        {
            "model_mode": "full_2d",
            "model_profile": "synthetic_generic",
            "track_id": track,
            "total_laps": 30,
            "temperature_c": 46,
            "timestep_s": 0.05,
            "max_time_s": 7200,
            "random_sc": True,
            "random_sc_count": 3,
            "replanning_policy": {"forecast_mode": "sc_lap", "forecast_sc_laps": 1.0, "min_gain_s": 1.0},
            "rules": {"min_stint_length": 3, "max_stops": 3, "cliff_mode": "hard"},
        }
        for track in ("spa", "suzuka", "red_bull_ring")
    ]
    return {
        "schema_version": 1,
        "name": "v2 Physical 30-Lap Campaign (Surrogate, Full-2D, SC/VSC Monte Carlo, Arena & Holdout)",
        "description": (
            "Predeclared 30-lap campaign evaluating DAGA-v2, Surrogate Beam Search, DAGA-v1, SGA, and Greedy "
            "across track-based surrogates, full-2D integration, designed & 50-seed Monte Carlo SC/VSC "
            "replanning policies (fixed 20s vs sc_lap + min_gain_s hysteresis), fixed-field Arena rotations, "
            "and disjoint unseen-map holdout tracks."
        ),
        "budget": {
            "max_cases": 10000,
            "max_evaluations": 50000000,
            "max_wall_time_s": 86400,
            "max_workers": 6,
        },
        "stages": [
            _stage(
                "v2_30lap_surrogate_deterministic",
                "30-lap surrogate deterministic baselines (Beam & Greedy)",
                "reference",
                _matrix(
                    track_scenarios,
                    solvers=["beam", "greedy"],
                    seeds=[201],
                    paces=["balanced", "push", "save"],
                    optimizer={"beam_width": 8, "length_candidates": 12, "evaluation_budget": 1200},
                ),
            ),
            _stage(
                "v2_30lap_surrogate_ga",
                "30-lap surrogate GA pace/temperature sensitivity (DAGA-v1/v2 & SGA)",
                "sensitivity",
                _matrix(
                    track_scenarios,
                    solvers=["daga", "daga_v2", "sga"],
                    seeds=list(range(201, 211)),
                    paces=["balanced", "push", "save"],
                    optimizer={"population": 20, "generations": 20, "evaluation_budget": 400},
                ),
            ),
            _stage(
                "v2_30lap_full2d_validation",
                "30-lap full-2D physical validation (DAGA-v2, SGA, Greedy)",
                "validation",
                _matrix(
                    full_scenarios,
                    solvers=["daga_v2", "sga", "greedy"],
                    seeds=list(range(301, 307)),
                    paces=["balanced", "push", "save"],
                    optimizer={"population": 20, "generations": 20, "evaluation_budget": 400},
                ),
            ),
            _stage(
                "v2_30lap_full2d_beam_control",
                "30-lap full-2D physical control (Beam Search)",
                "validation",
                _matrix(
                    full_scenarios,
                    solvers=["beam"],
                    seeds=[301],
                    paces=["balanced", "push", "save"],
                    optimizer={"beam_width": 8, "length_candidates": 12, "evaluation_budget": 1200},
                ),
            ),
            _stage(
                "v2_30lap_sc_replanning_committed",
                "30-lap designed SC/VSC committed baseline (replan=False)",
                "replanning",
                _matrix(
                    sc_base,
                    solvers=["daga_v2"],
                    seeds=[401, 402, 403, 404],
                    replanning=[False],
                    optimizer={"population": 20, "generations": 20, "evaluation_budget": 400},
                ),
            ),
            _stage(
                "v2_30lap_sc_replanning_policies",
                "30-lap designed SC/VSC policy sweep (fixed vs sc_lap + min_gain_s)",
                "replanning",
                _matrix(
                    sc_policy_scenarios,
                    solvers=["daga_v2"],
                    seeds=[401, 402, 403, 404],
                    replanning=[True],
                    optimizer={"population": 20, "generations": 20, "evaluation_budget": 400},
                ),
            ),
            _stage(
                "v2_30lap_sc_monte_carlo",
                "30-lap 50-seed Monte Carlo random SC/VSC paired policy evaluation",
                "replanning",
                _matrix(
                    mc_sc_scenarios,
                    solvers=["daga_v2"],
                    seeds=[401, 402],
                    env=list(range(7001, 7051)),
                    replanning=[False, True],
                    optimizer={"population": 20, "generations": 20, "evaluation_budget": 400},
                ),
            ),
            _stage(
                "v2_30lap_arena_ga",
                "30-lap fixed-field Arena grid rotations (DAGA-v2, SGA, Greedy)",
                "arena",
                _matrix(
                    arena_scenarios,
                    solvers=["daga_v2", "sga", "greedy"],
                    seeds=[501, 502, 503, 504],
                    env=[0, 1, 2],
                    optimizer={"population": 20, "generations": 20, "evaluation_budget": 400},
                ),
            ),
            _stage(
                "v2_30lap_arena_beam",
                "30-lap fixed-field Arena grid rotations (Beam Search)",
                "arena",
                _matrix(
                    arena_scenarios,
                    solvers=["beam"],
                    seeds=[501],
                    env=[0, 1, 2],
                    optimizer={"beam_width": 8, "length_candidates": 12, "evaluation_budget": 1200},
                ),
            ),
            _stage(
                "v2_30lap_holdout",
                "30-lap unseen-map disjoint-seed holdout (Spa, Suzuka, Red Bull Ring)",
                "holdout",
                _matrix(
                    holdout_scenarios,
                    solvers=["daga_v2", "sga", "greedy"],
                    seeds=[901, 902, 903, 904],
                    env=list(range(9901, 9909)),
                    optimizer={"population": 20, "generations": 20, "evaluation_budget": 400},
                ),
            ),
        ],
    }


def build_v2_matched_timestep_audit() -> Dict[str, Any]:
    """Predeclared matched fine-timestep audit (dt = 0.05 / 0.025 / 0.0125 s) for both competitors."""
    scenarios = [
        {
            "model_mode": "full_2d",
            "model_profile": "synthetic_generic",
            "track_id": track,
            "total_laps": 30,
            "temperature_c": temp,
            "pit_service_s": 2.5,
            "timestep_s": dt,
            "sample_interval_s": 2.0,
            "max_time_s": 6500,
            "rules": {"min_stint_length": 3, "max_stops": 3, "cliff_mode": "hard"},
        }
        for track in ("monza", "silverstone", "bahrain")
        for temp in (30, 50)
        for dt in (0.05, 0.025, 0.0125)
    ]
    return {
        "schema_version": 1,
        "name": "v2 Matched Fine-Timestep Audit (dt = 0.05 / 0.025 / 0.0125 s)",
        "description": (
            "Paired numerical discretization audit executing both competitors (DAGA-v2 and SGA) plus "
            "Beam Search across identical tracks, temperatures, and paces at dt = 0.05, 0.025, and 0.0125 s."
        ),
        "budget": {
            "max_cases": 500,
            "max_evaluations": 5000000,
            "max_wall_time_s": 28800,
            "max_workers": 4,
        },
        "stages": [
            _stage(
                "v2_matched_timestep_ga",
                "Matched timestep discretization audit (DAGA-v2 vs SGA)",
                "validation",
                _matrix(
                    scenarios,
                    solvers=["daga_v2", "sga"],
                    seeds=[301, 302],
                    paces=["balanced", "push"],
                    optimizer={"population": 20, "generations": 20, "evaluation_budget": 400},
                ),
            ),
            _stage(
                "v2_matched_timestep_beam",
                "Matched timestep discretization control (Beam Search)",
                "validation",
                _matrix(
                    scenarios,
                    solvers=["beam"],
                    seeds=[301],
                    paces=["balanced", "push"],
                    optimizer={"beam_width": 8, "length_candidates": 12, "evaluation_budget": 1200},
                ),
            ),
        ],
    }


def generate_v2_specs(output_dir: Path = DEFAULT_OUT, *, validate: bool = False) -> Dict[str, Any]:
    """Write all three v2 campaign specs to ``output_dir`` and optionally validate via ``plan_campaign``."""
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    builders = {
        "v2_analytical_benchmark.json": build_v2_analytical_benchmark,
        "v2_physical_30lap_campaign.json": build_v2_physical_30lap_campaign,
        "v2_matched_timestep_audit.json": build_v2_matched_timestep_audit,
    }
    results: Dict[str, Any] = {}
    if validate:
        from f1lab.campaigns.planning import plan_campaign
    for filename, fn in builders.items():
        spec = fn()
        path = out / filename
        path.write_text(json.dumps(spec, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        info: Dict[str, Any] = {"path": str(path), "stages": len(spec["stages"])}
        if validate:
            planned = plan_campaign(spec)
            info["unique_cases"] = planned["total_runs"]
            info["requested_stage_runs"] = planned["requested_stage_runs"]
            info["estimated_evaluations"] = planned["estimated_evaluations"]
            info["estimated_car_steps"] = planned["estimated_car_steps"]
            info["plan_hash"] = planned["plan_hash"]
            info["warnings"] = planned["warnings"]
        results[filename] = info
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--validate", action="store_true", help="Run plan_campaign on each generated spec")
    args = parser.parse_args()
    summary = generate_v2_specs(args.output_dir, validate=args.validate)
    print(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()

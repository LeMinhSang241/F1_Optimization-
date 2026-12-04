"""Predeclare supplemental local experiments; never modify locked numerical sources.

Writes study inputs under output/, which is excluded from numerical/source hashes.
A supplement investigates full-distance effects hidden by the 5-lap UI presets.
"""

from copy import deepcopy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/mass_simulation/2026-12-04"
LIMITS = {"max_runs": 10000, "max_evaluations": 50000000}


def matrix(scenarios, *, solvers=None, seeds=None, env=None, paces=None, ablations=None,
           optimizer=None, sweep=None, replanning=None):
    value = {"scenarios": scenarios, "solvers": solvers or ["daga", "sga", "greedy"],
             "optimizer_seeds": seeds or list(range(101, 121)), "environment_seeds": env or [1001],
             "paces": paces or ["balanced"], "racing_lines": ["center"],
             "optimizer": optimizer or {"population": 20, "generations": 20, "evaluation_budget": 400},
             "limits": LIMITS, "replay_policy": "none"}
    if ablations is not None:
        value["ablations"] = ablations
    if sweep is not None:
        value["sweep"] = sweep
    if replanning is not None:
        value["replanning"] = replanning
    return value


def stage(id, role, spec):
    return {"id": id, "name": id.replace("_", " ").title(), "role": role, "spec": spec}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    analytical = [{"model_mode": "analytical", "model_profile": profile, "track_id": track,
                   "total_laps": laps, "temperature_c": temp, "pit_loss_s": pit,
                   "rules": {"min_stint_length": 4, "max_stops": 3, "cliff_mode": "hard"}}
                  for profile, track, laps in [("legacy_monza", "monza", 53),
                                                ("legacy_silverstone", "silverstone", 52)]
                  for temp in (24, 42, 55) for pit in (12, 23, 35)]
    budgets = [{"name": f"budget_{budget}", "optimizer": {"generations": budget // 20,
                                                           "evaluation_budget": budget}}
               for budget in (100, 400, 1200)]
    analytic_ablation = [analytical[4], analytical[13]]
    ablations = [{"name": "baseline"}, {"name": "no_adaptive", "optimizer": {"adaptive": False}},
                 {"name": "no_chaos", "optimizer": {"chaos": False}},
                 {"name": "no_split_merge", "optimizer": {"split_merge": False}},
                 {"name": "neutral_repair", "optimizer": {"physics_repair": False}}]
    track_scenarios = [{"model_mode": "track_based", "model_profile": "synthetic_generic", "track_id": track,
                        "total_laps": 30, "temperature_c": temp, "pit_loss_s": pit,
                        "rules": {"min_stint_length": 3, "max_stops": 3, "cliff_mode": "hard"}}
                       for track in ("monza", "silverstone", "bahrain", "barcelona")
                       for temp in (24, 42, 55) for pit in (10, 25)]
    full_scenarios = [{"model_mode": "full_2d", "model_profile": "synthetic_generic", "track_id": track,
                       "total_laps": 30, "temperature_c": temp, "pit_service_s": service,
                       "timestep_s": .05, "sample_interval_s": 2., "max_time_s": 6500,
                       "rules": {"min_stint_length": 3, "max_stops": 3, "cliff_mode": "hard"}}
                      for track in ("monza", "silverstone", "bahrain", "barcelona")
                      for temp in (30, 50) for service in (2.5, 12)]
    sc_scenarios = [{"model_mode": "full_2d", "model_profile": "synthetic_generic", "track_id": track,
                     "total_laps": 30, "temperature_c": 42, "timestep_s": .05, "max_time_s": 7200,
                     "rules": {"min_stint_length": 3, "max_stops": 3, "cliff_mode": "hard"},
                     "events": [{"kind": "sc", "start_s": when, "duration_s": 45}]}
                    for track in ("monza", "silverstone") for when in (600, 1500)]
    late_flags = [{"model_mode": "full_2d", "model_profile": "synthetic_generic", "track_id": track,
                   "total_laps": 30, "temperature_c": 42, "timestep_s": .05, "max_time_s": 7200,
                   "rules": {"min_stint_length": 3, "max_stops": 3, "cliff_mode": "hard"},
                   "events": [{"kind": kind, "start_s": 2600, "duration_s": duration}]}
                  for track in ("monza", "silverstone") for kind in ("sc", "vsc") for duration in (20, 60)]
    field = [{"id": "reference-balanced", "strategy": [["Medium", 15], ["Hard", 15]], "pace": "balanced"},
             {"id": "reference-save", "strategy": [["Hard", 18], ["Medium", 12]], "pace": "save"}]
    arena = [{"model_mode": "full_2d", "model_profile": "synthetic_generic", "race_mode": "arena",
              "track_id": track, "total_laps": 30, "temperature_c": 42, "timestep_s": .05,
              "max_time_s": 7200, "rules": {"min_stint_length": 3, "max_stops": 3, "cliff_mode": "hard"},
              "reference_field": field, "grid_rotation": True}
             for track in ("monza", "bahrain")]
    holdout = [{"model_mode": "full_2d", "model_profile": "synthetic_generic", "track_id": track,
                "total_laps": 30, "temperature_c": 46, "timestep_s": .05, "max_time_s": 7200,
                "random_sc": True, "random_sc_count": 3,
                "rules": {"min_stint_length": 3, "max_stops": 3, "cliff_mode": "hard"}}
               for track in ("spa", "suzuka", "red_bull_ring")]
    spec = {"schema_version": 1, "name": "Full-distance relevance and robustness study 2026-12-04",
            "description": "Predeclared supplement: 52/53-lap exact analytical comparisons, 30-lap physical wear/pit effects, paired budgets and ablations, event response and disjoint physical holdout. Synthetic physical model; no real-world calibration claim.",
            "budget": {"max_cases": 10000, "max_evaluations": 50000000,
                       "max_wall_time_s": 43200, "max_workers": 6},
            "stages": [
                stage("distance_exact_reference", "reference", matrix(analytical, solvers=["dp", "greedy"], seeds=[101])),
                stage("distance_budget_response", "tuning", matrix(analytical, solvers=["daga", "sga"], ablations=budgets)),
                stage("distance_component_ablation", "ablation", matrix(analytic_ablation, solvers=["daga"], seeds=list(range(101, 131)), ablations=ablations)),
                stage("long_track_pace_sensitivity", "sensitivity", matrix(track_scenarios, seeds=list(range(201, 211)), paces=["balanced", "push", "save"])),
                stage("long_physics_validation", "validation", matrix(full_scenarios, seeds=list(range(301, 307)), paces=["balanced", "push", "save"])),
                stage("long_observed_sc_policy", "replanning", matrix(sc_scenarios, solvers=["daga"], seeds=list(range(401, 405)), replanning=[False, True])),
                stage("late_sc_vsc_stress", "replanning", matrix(late_flags, solvers=["daga"], seeds=list(range(401, 405)), replanning=[False, True])),
                stage("long_fixed_field_arena", "arena", matrix(arena, seeds=list(range(501, 505)), env=[0, 1, 2])),
                stage("long_unseen_map_holdout", "holdout", matrix(holdout, seeds=list(range(901, 905)), env=list(range(9901, 9909)))),
            ]}
    path = OUT / "full_distance_study.json"
    path.write_text(json.dumps(spec, indent=2, allow_nan=False) + "\n")
    print(path)


if __name__ == "__main__":
    main()

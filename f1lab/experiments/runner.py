"""Validated Cartesian experiments, process isolation and resumable coordination.

No worker writes SQLite. A bounded coordinator publishes every final status,
including failures, and retries only cancelled/interrupted/unstarted cases on
resume. Scientific objective and surrogate optimization cost remain separate.
"""
from __future__ import annotations

from collections import Counter
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import itertools
import math
import multiprocessing
import os
from pathlib import Path
import platform
import subprocess
import time
import traceback

from ..config import configuration_hash
from ..schemas import finite_number, integer
from ..storage import json_bytes, safe_id

_SOLVERS = {"daga", "daga_v2", "sga", "beam", "greedy", "dp"}
_PACES = {"balanced", "push", "save"}
_LINES = {"center", "balanced", "late_apex"}
_SCENARIO_KEYS = {"id", "name", "model_profile", "model_mode", "race_mode", "track_id", "track_geometry",
                  "total_laps", "temperature_c", "environment_seed", "pit_loss_s", "pit_service_s",
                  "timestep_s", "sample_interval_s", "max_time_s", "dirty_air", "collisions", "off_track",
                  "random_sc", "random_sc_count", "events", "vehicle", "rules", "model_overrides",
                  "traffic_penalty_s", "reference_field", "grid_rotation", "replan", "retain_frames",
                  "replanning_policy"}
_FINAL = {"completed", "invalid", "dnf", "failed"}
_DEFAULT_OPTIMIZER = {"population": 20, "generations": 10, "evaluation_budget": None,
                      "adaptive": True, "chaos": True, "split_merge": True, "physics_repair": True}
_RATE_KEYS = {"initial_pc", "initial_pm", "min_pc", "min_pm", "elitism_rate", "diversity_threshold"}
_OPT_KEYS = set(_DEFAULT_OPTIMIZER) | _RATE_KEYS | {"variant", "init_prior", "beam_width", "length_candidates"}


def _json_copy(value, context):
    try:
        json_bytes(value)
    except (ValueError, TypeError) as error:
        raise ValueError(f"{context} must be finite JSON data: {error}") from error
    return deepcopy(value)


def _options(spec, name, default):
    values = spec.get(name, default)
    if not isinstance(values, list) or not values:
        raise ValueError(f"{name} must be a nonempty list")
    fingerprints = [configuration_hash({"value": value}) for value in values]
    if len(fingerprints) != len(set(fingerprints)):
        raise ValueError(f"{name} contains duplicates; use distinct seeds for replications")
    return values


def _validate_optimizer(optimizer):
    if not isinstance(optimizer, dict) or set(optimizer) - _OPT_KEYS:
        raise ValueError(f"optimizer accepts only {sorted(_OPT_KEYS)}")
    effective = {**_DEFAULT_OPTIMIZER, **optimizer}
    population = integer("optimizer.population", effective["population"], 2)
    generations = integer("optimizer.generations", effective["generations"], 1)
    if population > 500 or generations > 2000 or population * generations > 1000000:
        raise ValueError("optimizer exceeds local budget (population<=500, generations<=2000, evaluations<=1000000)")
    if effective["evaluation_budget"] is not None:
        integer("optimizer.evaluation_budget", effective["evaluation_budget"], population)
    for key in ("adaptive", "chaos", "split_merge", "physics_repair"):
        if not isinstance(effective[key], bool):
            raise ValueError(f"optimizer.{key} must be boolean")
    for key in _RATE_KEYS:
        if key in effective and not 0 <= finite_number(f"optimizer.{key}", effective[key]) <= 1:
            raise ValueError(f"optimizer.{key} must be between 0 and 1")
    if effective.get("variant", "v1") not in ("v1", "v2"):
        raise ValueError("optimizer.variant must be v1 or v2")
    if effective.get("init_prior") not in (None, "legacy", "uniform", "capacity_aware"):
        raise ValueError("optimizer.init_prior must be legacy, uniform or capacity_aware")
    if "beam_width" in effective:
        integer("optimizer.beam_width", effective["beam_width"], 1)
    if "length_candidates" in effective:
        integer("optimizer.length_candidates", effective["length_candidates"], 2)
    return effective


def _beam_cost(optimizer, max_stops=3):
    """Conservative evaluation upper bound for beam search using max_stops, beam_width, and length_candidates."""
    w = optimizer.get("beam_width", 16)
    k = optimizer.get("length_candidates", 24)
    if max_stops <= 0:
        estimate = 4
    elif max_stops == 1:
        estimate = 3 * k * 3 + 4
    else:
        estimate = (3 * k * 12) + max(0, max_stops - 2) * (w * 3 * k * 12) + (w * 3 * k * 3) + 4
    budget = optimizer.get("evaluation_budget")
    return min(estimate, budget) if budget is not None else estimate


def _set_path(target, path, value):
    if not isinstance(path, str) or not path or any(not segment or segment.startswith("_") for segment in path.split(".")):
        raise ValueError("sweep keys must be public dot-path scenario fields")
    segments = path.split(".")
    if segments[0] == "scenario":
        segments = segments[1:]
    if not segments:
        raise ValueError("sweep must override a field, not the whole scenario")
    current = target
    for segment in segments[:-1]:
        if segment not in current:
            current[segment] = {}
        if not isinstance(current[segment], dict):
            raise ValueError(f"sweep path {path!r} traverses a non-object")
        current = current[segment]
    current[segments[-1]] = deepcopy(value)


def _validate_scenario(scenario):
    from ..config import resolve_model, resolve_rules
    if not isinstance(scenario, dict):
        raise ValueError("each scenario must be an object")
    if set(scenario) - _SCENARIO_KEYS:
        raise ValueError(f"unknown scenario fields (no effect would be applied): {sorted(set(scenario) - _SCENARIO_KEYS)}")
    mode = scenario.setdefault("model_mode", "analytical")
    if mode not in {"analytical", "track_based", "full_2d"}:
        raise ValueError("scenario.model_mode must be analytical, track_based or full_2d")
    scenario.setdefault("model_profile", "legacy_monza" if mode == "analytical" else "synthetic_generic")
    scenario.setdefault("race_mode", "ghost")
    if scenario["race_mode"] not in {"ghost", "arena"}:
        raise ValueError("scenario.race_mode must be ghost or arena")
    if scenario["race_mode"] == "arena":
        if mode != "full_2d":
            raise ValueError("Arena batches require model_mode full_2d")
        field = scenario.get("reference_field")
        if not isinstance(field, list) or not field or len(field) > 15:
            raise ValueError("Arena batch requires scenario.reference_field with 1..15 fixed-strategy cars")
        ids = {"candidate"}
        for car in field:
            if not isinstance(car, dict) or "strategy" not in car or car.get("replan"):
                raise ValueError("reference_field cars require fixed explicit strategies and replan false")
            safe_id(car.get("id"), "reference car id")
            if car["id"] in ids:
                raise ValueError("reference_field car IDs must be unique and must not be 'candidate'")
            ids.add(car["id"])
        if not isinstance(scenario.get("grid_rotation", True), bool):
            raise ValueError("scenario.grid_rotation must be boolean")
    if mode != "analytical" and "total_laps" not in scenario and "total_laps" not in scenario.get("model_overrides", {}):
        scenario["total_laps"] = 5
    model = resolve_model(scenario)
    rules = resolve_rules(scenario)
    scenario.setdefault("track_id", model.profile.circuit.lower() if mode == "analytical" else "monza")
    if not isinstance(scenario["track_id"], str) or not scenario["track_id"]:
        raise ValueError("scenario.track_id must be a nonempty string")
    scenario["total_laps"] = model.total_laps
    if model.total_laps > 500:
        raise ValueError("batch total_laps must not exceed 500")
    if model.total_laps < max(rules.min_stops + 1, rules.min_compounds) * rules.min_stint_length:
        raise ValueError("scenario.rules and total_laps admit no strategy")
    for key in ("dirty_air", "collisions", "off_track", "random_sc"):
        if key in scenario and not isinstance(scenario[key], bool):
            raise ValueError(f"scenario.{key} must be boolean")
    for key in ("timestep_s", "sample_interval_s", "max_time_s"):
        if scenario.get(key) is not None and finite_number(f"scenario.{key}", scenario[key], 0) == 0:
            raise ValueError(f"scenario.{key} must be positive")
    events = scenario.get("events", [])
    if not isinstance(events, list):
        raise ValueError("scenario.events must be a list")
    for event in events:
        if not isinstance(event, dict) or event.get("kind") not in {"sc", "vsc", "temperature"}:
            raise ValueError("scenario.events must contain sc/vsc/temperature event objects")
        finite_number("event.start_s", event.get("start_s"), 0)
        finite_number("event.duration_s", event.get("duration_s"), 0)
        if event["kind"] == "temperature":
            finite_number("event.temperature_c", event.get("temperature_c"))
    if scenario["race_mode"] == "arena":
        from ..strategy.evaluators import validate_strategy
        for car in scenario["reference_field"]:
            report = validate_strategy(car["strategy"], rules, model.total_laps, model.safe_limits)
            if not report["is_valid"]:
                raise ValueError(f"reference_field car {car['id']} violates rules: {report['violations']}")
            if car.get("pace", "balanced") not in _PACES or car.get("racing_line", "center") not in _LINES:
                raise ValueError("unsupported reference_field pace/racing_line")
    if mode == "analytical" and (events or scenario.get("random_sc") or scenario.get("collisions") or scenario.get("off_track")):
        raise ValueError("analytical model does not implement events/random_sc/contact/off-track")
    if mode == "track_based" and (events or scenario.get("random_sc")):
        raise ValueError("static track-based evaluator does not implement time-scheduled events; choose full_2d")
    return scenario


def _treatment(case):
    return {"solver": case.get("solver", "daga"), "pace": case.get("pace", "balanced"), "racing_line": case.get("racing_line", "center"),
            "ablation": case.get("ablation_name", "baseline"), "optimizer": case.get("optimizer", {}),
            "replan": case.get("replan", case.get("scenario", {}).get("replan", False))}


def _case_metadata(case):
    scenario = case.get("scenario", {})
    cohort_scenario = {key: value for key, value in scenario.items() if key not in {"environment_seed", "id", "name", "replan"}}
    cohort_id = case.get("cohort_id") or configuration_hash(cohort_scenario)[:24]
    treatment = _treatment(case)
    return {"id": case["id"], "solver": case.get("solver"), "pace": case.get("pace", "balanced"),
            "racing_line": case.get("racing_line", "center"), "track_id": scenario.get("track_id", "monza"),
            "model_profile": scenario.get("model_profile", "legacy_monza"),
            "model_mode": scenario.get("model_mode", "analytical"),
            "optimizer_seed": case.get("optimizer_seed", 42),
            "environment_seed": case.get("environment_seed", scenario.get("environment_seed", 42)),
            "cohort_id": cohort_id, "config_hash": configuration_hash(case),
            "treatment_id": configuration_hash(treatment)[:20], "treatment": treatment,
            "ablation_name": case.get("ablation_name", "baseline"), "replan": treatment["replan"],
            "strategy": None, "race_time_s": None, "objective_value": None, "runtime_s": 0.0,
            "evaluation_count": 0, "optimality_gap_pct": None, "reference_type": None,
            "violations": [], "history": {}, "lap_records": [], "stint_records": [], "checkpoint_records": [], "events": [],
            "manifest": {"effective_scenario": deepcopy(scenario), "case": deepcopy(case)}, "error": None}


def _implementation_fingerprint():
    root = Path(__file__).resolve().parents[2]
    # Explicit code/data scopes, not git HEAD alone: local uncommitted model edits
    # must not be silently mixed into an existing scientific experiment on resume.
    relative_paths = ["f1lab/config.py", "f1lab/schemas.py", "f1lab/experiments/runner.py",
                      "f1lab/models/tyre.py", "f1lab/strategy/evaluators.py", "f1lab/strategy/adapters.py",
                      "f1lab/strategy/dp.py", "f1lab/strategy/track_evaluator.py", "f1lab/data/model_profiles.json",
                      "thanh_vien_1_algorithm_ga/src/ga_strategy/optimizer.py",
                      "thanh_vien_1_algorithm_ga/src/ga_strategy/operators.py",
                      "thanh_vien_1_algorithm_ga/src/benchmark/run_comparison.py", "tyre/thermal.py", "tyre/derivatives.py"]
    for prefix in ("f1lab/physics", "f1lab/simulation", "f1lab/tracks"):
        relative_paths.extend(str(path.relative_to(root)) for path in sorted((root / prefix).glob("*.py")))
    relative_paths.extend(str(path.relative_to(root)) for path in sorted((root / "configs").glob("*presets.json")))
    return configuration_hash({name: hashlib.sha256((root / name).read_bytes()).hexdigest()
                               for name in sorted(set(relative_paths)) if (root / name).is_file()})


def expand_experiment(spec):
    if not isinstance(spec, dict):
        raise ValueError("experiment spec must be an object")
    spec = _json_copy(spec, "spec")
    allowed = {"name", "description", "scenarios", "solvers", "paces", "racing_lines", "optimizer_seeds",
               "environment_seeds", "sweep", "ablations", "optimizer", "replay_policy", "limits", "replay", "replanning"}
    if set(spec) - allowed:
        raise ValueError(f"unknown experiment fields: {sorted(set(spec) - allowed)}")
    scenarios = _options(spec, "scenarios", [{"model_mode": "analytical", "model_profile": "legacy_monza"}])
    if not all(isinstance(value, dict) for value in scenarios):
        raise ValueError("scenarios must contain only objects")
    solvers = _options(spec, "solvers", ["daga", "sga", "greedy", "dp"])
    paces = _options(spec, "paces", ["balanced"])
    lines = _options(spec, "racing_lines", ["center"])
    optimizer_seeds = _options(spec, "optimizer_seeds", [42])
    environment_seeds = _options(spec, "environment_seeds", [42])
    replanning = _options(spec, "replanning", [None])
    if any(not isinstance(value, bool) and value is not None for value in replanning):
        raise ValueError("replanning must contain only booleans")
    if any(not isinstance(value, str) or value not in _SOLVERS for value in solvers):
        raise ValueError(f"solvers must be drawn from {sorted(_SOLVERS)}")
    if any(not isinstance(value, str) or value not in _PACES for value in paces) or any(not isinstance(value, str) or value not in _LINES for value in lines):
        raise ValueError("unsupported pace or racing_line")
    for value in optimizer_seeds + environment_seeds:
        integer("seed", value)
    optimizer = _validate_optimizer(spec.get("optimizer", {}))
    ablations = spec.get("ablations", [{"name": "baseline"}])
    if isinstance(ablations, dict):
        if not all(isinstance(configuration, dict) for configuration in ablations.values()):
            raise ValueError("named ablation configurations must be objects")
        ablations = [{"name": name, **configuration} for name, configuration in ablations.items()]
    if not isinstance(ablations, list) or not ablations:
        raise ValueError("ablations must be a nonempty list of named optimizer override objects")
    variants, names = [], set()
    for entry in ablations:
        if not isinstance(entry, dict):
            raise ValueError("each ablation must be a named object")
        name = safe_id(entry.get("name"), "ablation name")
        if name in names:
            raise ValueError("ablation names must be unique")
        names.add(name)
        overrides = entry.get("optimizer", {key: value for key, value in entry.items() if key not in {"name", "replan"}})
        if "optimizer" in entry and set(entry) - {"name", "optimizer", "replan"}:
            raise ValueError("ablation optimizer overrides must be nested or flat, not both")
        if not isinstance(overrides, dict):
            raise ValueError("ablation.optimizer must be an object")
        replan = entry.get("replan")
        if replan is not None and not isinstance(replan, bool):
            raise ValueError("ablation.replan must be boolean")
        _validate_optimizer({**optimizer, **overrides})
        variants.append((name, overrides, replan))
    sweep = spec.get("sweep", {})
    if not isinstance(sweep, dict):
        raise ValueError("sweep must be an object of dot-path -> nonempty lists")
    for key, values in sweep.items():
        _options({key: values}, key, None)
        _set_path({}, key, values[0])
    limits = spec.get("limits", {})
    if not isinstance(limits, dict) or set(limits) - {"max_runs", "max_evaluations"}:
        raise ValueError("limits accepts max_runs and max_evaluations")
    max_runs = integer("limits.max_runs", limits.get("max_runs", 500), 1)
    max_evaluations = integer("limits.max_evaluations", limits.get("max_evaluations", 2000000), 1)
    if max_runs > 10000 or max_evaluations > 100000000:
        raise ValueError("requested limits exceed hard safety caps (10000 runs, 100000000 evaluations)")
    total = math.prod([len(scenarios), len(solvers), len(paces), len(lines), len(optimizer_seeds),
                       len(environment_seeds), len(variants), len(replanning), *(len(value) for value in sweep.values())])
    if total > max_runs:
        raise ValueError(f"matrix requests {total} runs, exceeding limits.max_runs={max_runs}")
    policy = spec.get("replay_policy", "all" if spec.get("replay") else "none")
    if isinstance(policy, str):
        policy = {"mode": policy}
    if not isinstance(policy, dict) or set(policy) - {"mode", "run_ids", "count"}:
        raise ValueError("replay_policy accepts mode, run_ids and count")
    if policy.get("mode", "none") not in {"none", "all", "selected", "top"}:
        raise ValueError("replay_policy.mode must be none, all, selected or top")
    if policy.get("mode") == "top":
        integer("replay_policy.count", policy.get("count", 1), 1)
    if policy.get("mode") == "selected" and (not isinstance(policy.get("run_ids"), list) or not all(isinstance(v, str) for v in policy["run_ids"])):
        raise ValueError("selected replay requires replay_policy.run_ids")
    cases, estimated, warnings = [], 0, []
    sweep_keys = sorted(sweep)
    combinations = itertools.product(*(sweep[key] for key in sweep_keys))
    sweep_variants = list(combinations) if sweep else [()]
    for scenario, values in itertools.product(scenarios, sweep_variants):
        effective_scenario = deepcopy(scenario)
        for key, value in zip(sweep_keys, values):
            _set_path(effective_scenario, key, value)
        effective_scenario = _validate_scenario(effective_scenario)
        for solver, pace, line, optimizer_seed, environment_seed, (name, overrides, variant_replan), axis_replan in itertools.product(
                solvers, paces, lines, optimizer_seeds, environment_seeds, variants, replanning):
            if effective_scenario["model_mode"] == "analytical" and (pace != "balanced" or line != "center"):
                raise ValueError("analytical model only represents balanced pace and center racing line")
            case_scenario = {**deepcopy(effective_scenario), "environment_seed": environment_seed}
            resolved_optimizer = _validate_optimizer({**optimizer, **overrides})
            replan = variant_replan if variant_replan is not None else axis_replan if axis_replan is not None else case_scenario.pop("replan", False)
            case_scenario.pop("replan", None)
            if not isinstance(replan, bool) or replan and case_scenario["model_mode"] != "full_2d":
                raise ValueError("replanning true requires full_2d model")
            case = {"scenario": case_scenario, "solver": solver, "pace": pace, "racing_line": line, "replan": replan,
                    "optimizer_seed": optimizer_seed, "environment_seed": environment_seed,
                    "optimizer": resolved_optimizer, "ablation": deepcopy(overrides), "ablation_name": name}
            identity = configuration_hash(case)
            case["id"] = "run-" + identity[:24]
            case["cohort_id"] = _case_metadata({**case, "id": case["id"]})["cohort_id"]
            case["replay"] = policy.get("mode") == "all" or (policy.get("mode") == "selected" and case["id"] in policy["run_ids"])
            case["replay_candidate"] = policy.get("mode") == "top"
            cases.append(case)
            if solver in {"daga", "daga_v2", "sga"}:
                budget = resolved_optimizer["evaluation_budget"]
                pop, gens = resolved_optimizer["population"], resolved_optimizer["generations"]
                estimated += min(gens, budget // pop if budget is not None else gens) * pop + 1
            elif solver == "beam":
                estimated += _beam_cost(resolved_optimizer, max_stops=case_scenario.get("rules", {}).get("max_stops", 3))
            elif solver == "dp":
                # Conservative work estimate for finite stint-level DP; not a claim
                # that its states equal GA strategy-evaluation counts.
                n = case_scenario["total_laps"]
                estimated += 24 * n * n * (case_scenario.get("rules", {}).get("max_stops", 3) + 1)
            else:
                estimated += 1
    if any(case["scenario"]["model_mode"] == "full_2d" for case in cases):
        from ..simulation.engine import RaceEngine
        checked = set()
        for case in cases:
            scenario = case["scenario"]
            if scenario["model_mode"] != "full_2d":
                continue
            identity = configuration_hash(scenario)
            if identity in checked:
                continue
            checked.add(identity)
            engine = RaceEngine(scenario)
            count = 1 + (len(scenario.get("reference_field", [])) if scenario["race_mode"] == "arena" else 0)
            if math.ceil(engine.max_time / engine.dt) * count > 3000000:
                raise ValueError("scenario exceeds engine 3,000,000 car-step bound; lower max_time/laps/roster")
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("matrix contains duplicate effective cases after overrides")
    if policy.get("mode") == "selected":
        unknown = set(policy["run_ids"]) - {case["id"] for case in cases}
        if unknown:
            raise ValueError(f"selected replay run IDs not found in matrix: {sorted(unknown)}")
    if estimated > max_evaluations:
        raise ValueError(f"estimated work {estimated} exceeds limits.max_evaluations={max_evaluations}")
    if any(case["solver"] == "dp" and case["scenario"]["model_mode"] != "analytical" for case in cases):
        warnings.append("DP is unsupported outside the analytical model; those runs will be explicit invalid results.")
    if any(case["scenario"]["model_mode"] == "full_2d" for case in cases):
        warnings.append("Full-2D optimization uses a speed-envelope surrogate; reported race time comes from the separate engine.")
    if len(environment_seeds) > 1 and any(case["scenario"]["model_mode"] == "analytical" for case in cases):
        warnings.append("Analytical environments are deterministic: extra environment seeds are not independent physical observations.")
    if any(solver in {"dp", "greedy"} for solver in solvers) and len(optimizer_seeds) > 1:
        warnings.append("DP/greedy do not use optimizer RNG; repeated seeds are paired controls, not independent baseline trials.")
    if policy.get("mode") == "top":
        warnings.append("Top replay performs a separate deterministic rerun per selected cohort winner; this adds runtime, not optimizer samples.")
    from ..config import resolve_model
    model_fingerprints = {}
    map_fingerprints = {}
    analytical_label_mismatches = set()
    for case in cases:
        scenario = case["scenario"]
        snapshot = resolve_model(scenario).snapshot()
        model_fingerprints[configuration_hash(snapshot)] = snapshot
        if scenario["model_mode"] == "analytical" and scenario["track_id"].lower() != snapshot["circuit"].lower():
            analytical_label_mismatches.add((scenario["track_id"], snapshot["circuit"]))
        if scenario["model_mode"] != "analytical":
            from ..tracks.catalog import track_from_scenario
            track = track_from_scenario(scenario)
            map_fingerprints[track.id] = {"provenance": track.provenance,
                                          "geometry_snapshot_hash": configuration_hash(track.to_dict())}
    for track_label, profile_circuit in sorted(analytical_label_mismatches):
        warnings.append(f"Analytical track label {track_label!r} differs from profile circuit {profile_circuit!r}; map geometry is not used and this is not a calibrated cross-track result.")
    implementation_fingerprint = _implementation_fingerprint()
    dependency_versions = {}
    for distribution in ("numpy", "scipy", "f1-optimization-lab"):
        try:
            dependency_versions[distribution] = importlib.metadata.version(distribution)
        except importlib.metadata.PackageNotFoundError:
            dependency_versions[distribution] = None
    fingerprint = configuration_hash({"implementation": implementation_fingerprint,
                                      "models": model_fingerprints, "maps": map_fingerprints,
                                      "python": platform.python_version(), "dependencies": dependency_versions})
    return {"schema_version": 1, "cases": cases, "total_runs": len(cases), "warnings": warnings,
            "estimated_evaluations": estimated, "estimate_kind": "GA_strategy_evaluations_plus_DP_work_bound",
            "replay_policy": policy, "execution_fingerprint": fingerprint,
            "implementation_fingerprint": implementation_fingerprint,
            "python": platform.python_version(), "dependencies": dependency_versions,
            "model_snapshots": model_fingerprints, "map_provenance": map_fingerprints}


def _code_manifest():
    root = Path(__file__).resolve().parents[2]
    revision = None
    dirty = None
    try:
        revision_process = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, timeout=5)
        if revision_process.returncode == 0:
            revision = revision_process.stdout.strip()
        status_process = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True, timeout=5)
        if status_process.returncode == 0:
            dirty = bool(status_process.stdout.strip())
    except (OSError, subprocess.TimeoutExpired):
        pass  # Explicit null below means version info is unavailable, not verified clean.
    dependencies = {}
    for name in ("numpy", "scipy", "f1-optimization-lab", "matplotlib"):
        try:
            dependencies[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            dependencies[name] = None
    return {"python": platform.python_version(), "platform": platform.platform(), "code_revision": revision,
            "code_dirty": dirty, "dependencies": dependencies,
            "blas_threads": {key: os.environ.get(key) for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}}


def run_case(case):
    """Optimize/evaluate one case and return a complete serializable status record.

    Invalid input/unsupported model choices are invalid. Unexpected errors are
    failed and retain type, message and traceback. No exception turns into an
    invented race time, an exact physical reference, or successful completion.
    """
    started = time.perf_counter()
    case = _json_copy(case, "case")
    if not isinstance(case, dict) or "id" not in case:
        raise ValueError("case must have an id")
    case.setdefault("solver", "daga")
    case.setdefault("pace", "balanced")
    case.setdefault("racing_line", "center")
    safe_id(case["id"], "run id")
    result = _case_metadata(case)
    result["status"] = "running"
    optimizer_started = time.perf_counter()
    try:
        from ..strategy.adapters import optimize_strategy
        scenario = _validate_scenario(deepcopy(case["scenario"]))
        scenario["environment_seed"] = result["environment_seed"]
        result.update(track_id=scenario["track_id"], model_profile=scenario["model_profile"], model_mode=scenario["model_mode"])
        result["manifest"].update(_code_manifest())
        result["manifest"]["implementation_fingerprint"] = _implementation_fingerprint()
        result["manifest"].update({"effective_scenario": scenario, "optimizer_seed": result["optimizer_seed"],
                                   "environment_seed": result["environment_seed"], "units": "SI",
                                   "created_at": datetime.now(timezone.utc).isoformat()})
        outcome = optimize_strategy(scenario, solver=case["solver"], pace=case.get("pace", "balanced"),
                                    racing_line=case.get("racing_line", "center"),
                                    optimizer_seed=result["optimizer_seed"], optimizer=case.get("optimizer", {}))
        details = outcome["details"]
        strategy = outcome["strategy"]
        result.update(strategy=strategy, optimizer_objective_value=outcome["score"],
                      optimizer_runtime_s=outcome.get("runtime_s", time.perf_counter() - optimizer_started),
                      evaluation_count=outcome.get("evaluation_count", 0), history=outcome.get("history", {}),
                      reference_type=outcome.get("reference_type"),
                      race_time_s=details.get("race_time", details.get("pure_race_time")),
                      objective_value=outcome["score"], violations=details.get("violations", []),
                      lap_records=details.get("lap_records", []), stint_records=details.get("stint_records", []),
                      details=details, optimality_gap_pct=outcome.get("optimality_gap_pct"))
        result["manifest"]["configuration"] = outcome.get("configuration", {})
        result["manifest"]["configuration_hash"] = outcome.get("configuration_hash")
        result["status"] = "completed" if details.get("is_valid", not result["violations"]) and not result["violations"] else "invalid"
        if scenario["model_mode"] == "analytical" and case["solver"] == "dp":
            result.update(reference_type="exact_analytical", optimality_gap_pct=0.0)
        if scenario["model_mode"] == "full_2d" and result["status"] == "completed":
            from ..simulation.engine import RaceEngine
            candidate_id = "candidate"
            cars = [{"id": candidate_id, "name": "Candidate", "strategy": strategy,
                     "pace": case.get("pace", "balanced"),
                     "racing_line": case.get("racing_line", "center"), "replan": result["replan"]}]
            if scenario["race_mode"] == "arena":
                cars.extend(deepcopy(scenario["reference_field"]))
                if scenario.get("grid_rotation", True):
                    offset = result["environment_seed"] % len(cars)
                    cars = cars[offset:] + cars[:offset]
                result["manifest"]["reference_field"] = deepcopy(scenario["reference_field"])
                result["manifest"]["grid_assignment"] = [car["id"] for car in cars]
                result["manifest"]["arena_scope"] = "candidate versus fixed field; paired environment/grid; roster-dependent outcomes"
            engine_started = time.perf_counter()
            engine_scenario = {**scenario, "retain_frames": bool(case.get("replay"))}
            replay = RaceEngine(engine_scenario).run(cars)
            result["simulation_runtime_s"] = time.perf_counter() - engine_started
            leaders = replay.get("leaderboard", [])
            candidates = [leader for leader in leaders if leader.get("id") == candidate_id]
            if len(candidates) != 1:
                raise RuntimeError("engine did not return exactly one requested candidate")
            leader = candidates[0]
            result["candidate_id"] = candidate_id
            result["leaderboard"] = leaders
            status = leader.get("status")
            result["status"] = {"finished": "completed", "completed": "completed", "dnf": "dnf",
                                "cancelled": "cancelled", "invalid": "invalid", "interrupted": "interrupted"}.get(status, "dnf")
            result.update(race_time_s=leader.get("race_time_s"),
                          objective_value=leader.get("objective_value", replay.get("summary", {}).get("objective_value")),
                          violations=leader.get("violations", []),
                          lap_records=[record for record in replay.get("lap_records", []) if record.get("car_id", candidate_id) == candidate_id],
                          stint_records=[record for record in replay.get("stint_records", []) if record.get("car_id", candidate_id) == candidate_id],
                          checkpoint_records=[record for record in replay.get("checkpoint_records", []) if record.get("car_id", candidate_id) == candidate_id],
                          events=replay.get("events", []),
                          reference_type="surrogate_track_based_no_exact_reference", optimality_gap_pct=None)
            if result["status"] == "completed" and result["objective_value"] is None:
                # Rule/cliff costs belong to optimizer accounting, not force dynamics.
                penalty = details.get("penalty", 0.0)
                result["objective_value"] = result["race_time_s"] + penalty
                result["objective_accounting"] = "engine_finish_plus_declared_surrogate_rule_penalty"
            candidate_excursions = [event for event in replay.get("events", [])
                                    if event.get("car_id") == candidate_id and event.get("kind") == "model_route_excursion"]
            if candidate_excursions:
                result["violations"] = list(result["violations"]) + ["physical_route_excursion"]
                result["error"] = "candidate left the modelled drivable route; raw finish retained, excluded from ranking"
            if result["violations"] and result["status"] == "completed":
                result["status"] = "invalid"
            result["surrogate_residual_s"] = (result["race_time_s"] - details.get("race_time", details.get("pure_race_time"))) if result["race_time_s"] is not None else None
            result["manifest"]["simulation_configuration"] = replay.get("configuration", {})
            result["manifest"]["track"] = replay.get("track", {})
            result["manifest"]["effective_model"] = replay.get("configuration", {}).get("effective_model", {})
            result["manifest"]["realized_event_schedule"] = replay.get("configuration", {}).get("realized_event_schedule", [])
            result["manifest"]["pit_loss_semantics"] = replay.get("diagnostics", {}).get("pit_loss_semantics")
            result["manifest"]["realized_events"] = replay.get("events", [])
            result["diagnostics"] = replay.get("diagnostics", {})
            if case.get("replay") and result["status"] == "completed":
                result["replay"] = replay
        if result["status"] == "completed":
            for key in ("race_time_s", "objective_value"):
                finite_number(key, result[key], 0)
        result["manifest"]["implementation_fingerprint_after"] = _implementation_fingerprint()
        if result["manifest"]["implementation_fingerprint"] != result["manifest"]["implementation_fingerprint_after"]:
            result.update(status="failed", error="numerical source changed during trial; measurement excluded from ranking")
        json_bytes(result)
    except InterruptedError as error:
        result.update(status="interrupted", error=f"{type(error).__name__}: {error}")
    except (ValueError, TypeError, KeyError) as error:
        result.update(status="invalid", error=f"{type(error).__name__}: {error}")
    except Exception as error:
        result.update(status="failed", error=f"{type(error).__name__}: {error}", traceback=traceback.format_exc())
    result["runtime_s"] = time.perf_counter() - started
    try:
        json_bytes(result)
    except (TypeError, ValueError) as error:
        # A broken backend must still leave a serializable failed trial, not take
        # down persistence or leak NaN into successful-sample calculations.
        result = {**_case_metadata(case), "status": "failed", "runtime_s": result["runtime_s"],
                  "error": f"non-serializable/non-finite backend result: {error}",
                  "traceback": result.get("traceback")}
    return result


def _initialize_worker():
    for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[key] = "1"
    # Spawn imports may initialize NumPy before this callback; limit loaded BLAS too.
    global _THREAD_LIMITER
    try:
        from threadpoolctl import threadpool_limits
        _THREAD_LIMITER = threadpool_limits(limits=1)
    except ImportError:
        _THREAD_LIMITER = None


def _progress(cases, results, running=0):
    counts = Counter(row["status"] for row in results.values())
    terminal = sum(counts.get(status, 0) for status in _FINAL | {"cancelled", "interrupted"})
    return {"total": len(cases), "finished": terminal, "completed": counts.get("completed", 0),
            "failed": counts.get("failed", 0), "invalid": counts.get("invalid", 0), "dnf": counts.get("dnf", 0),
            "cancelled": counts.get("cancelled", 0), "interrupted": counts.get("interrupted", 0),
            "running": running, "pending": max(0, len(cases) - terminal - running)}


class ExperimentRunner:
    def __init__(self, store, workers=2):
        self.store = store
        self.workers = integer("workers", workers, 1)
        if self.workers > min(32, os.cpu_count() or 1):
            raise ValueError(f"workers must not exceed {min(32, os.cpu_count() or 1)}")

    def run(self, spec, experiment_id=None, progress_callback=None, cancel_check=None):
        plan = expand_experiment(spec)
        if experiment_id is None:
            experiment_id = self.store.create_experiment(spec, plan)
        else:
            persisted = self.store.get_experiment(experiment_id)
            if configuration_hash(persisted["spec"]) != configuration_hash(spec):
                raise ValueError("resume spec does not match the original persisted spec")
            if persisted["plan"]["cases"] != plan["cases"] or persisted["plan"].get("execution_fingerprint") != plan.get("execution_fingerprint"):
                raise ValueError("resume plan/model/map/numerical implementation changed; create a new experiment rather than mixing configurations")
            plan = persisted["plan"]
        with self.store.execution_lock(experiment_id):
            return self._run_locked(spec, plan, experiment_id, progress_callback, cancel_check)

    def _run_locked(self, spec, plan, experiment_id, progress_callback, cancel_check):
        from .statistics import summarize_results, compare_runs
        cases = plan["cases"]
        by_id = {case["id"]: case for case in cases}
        results = {row["id"]: row for row in self.store.list_runs(experiment_id)}
        todo = [case for case in cases if results.get(case["id"], {}).get("status") not in _FINAL]
        # Discard cancelled/interrupted stale placeholders before publishing live counts.
        for case in todo:
            results.pop(case["id"], None)
        futures, pool = {}, None
        cancelled = False
        cursor = 0
        self.store.update_experiment(experiment_id, status="running", progress=_progress(cases, results))

        def publish():
            progress = _progress(cases, results, len(futures))
            self.store.update_experiment(experiment_id, status="running", progress=progress)
            if progress_callback is not None:
                progress_callback({"experiment_id": experiment_id, **progress})

        def save(row):
            self.store.save_run(experiment_id, row)
            results[row["id"]] = row

        try:
            for case in todo:
                save({**_case_metadata(case), "status": "queued"})
            publish()
            if todo:
                # Spawn prevents fork-with-threads hazards in the web job coordinator.
                pool = ProcessPoolExecutor(max_workers=self.workers, mp_context=multiprocessing.get_context("spawn"),
                                           initializer=_initialize_worker)
            while cursor < len(todo) or futures:
                if cancel_check is not None and cancel_check():
                    cancelled = True
                    break
                while cursor < len(todo) and len(futures) < self.workers:
                    case = todo[cursor]
                    cursor += 1
                    save({**_case_metadata(case), "status": "running"})
                    try:
                        future = pool.submit(run_case, case)
                    except Exception as error:
                        save({**_case_metadata(case), "status": "failed", "error": f"Worker submission {type(error).__name__}: {error}"})
                    else:
                        futures[future] = case
                publish()
                done, _ = wait(futures, timeout=.1, return_when=FIRST_COMPLETED) if futures else (set(), set())
                for future in done:
                    case = futures.pop(future)
                    try:
                        row = future.result()
                    except Exception as error:
                        row = {**_case_metadata(case), "status": "failed", "error": f"Worker {type(error).__name__}: {error}"}
                    save(row)
                    # A deterministic runner may be changed while the API remains live;
                    # observed code revision is retained in each run instead of assumed.
                if done:
                    publish()
            if cancelled:
                # Never accept a killed worker's partially generated replay as complete.
                for future, case in list(futures.items()):
                    future.cancel()
                    save({**_case_metadata(case), "status": "interrupted", "error": "cancelled while worker was executing; resumable"})
                for case in todo[cursor:]:
                    save({**_case_metadata(case), "status": "cancelled", "error": "cancelled before execution; resumable"})
                if pool is not None:
                    if hasattr(pool, "terminate_workers"):
                        pool.terminate_workers()
                    else:
                        # Older Python has no public termination API. Processes are
                        # explicitly terminated and joined before returning cancellation.
                        processes = list(getattr(pool, "_processes", {}).values())
                        for process in processes:
                            process.terminate()
                        for process in processes:
                            process.join(timeout=5)
                        pool.shutdown(wait=True, cancel_futures=True)
                    pool = None
                futures.clear()
            if pool is not None:
                pool.shutdown(wait=True)
                pool = None
            references = {}
            for row in results.values():
                if row.get("status") == "completed" and row.get("solver") == "dp" and row.get("reference_type") == "exact_analytical":
                    references[row["cohort_id"]] = row["objective_value"]
            for row in list(results.values()):
                reference = references.get(row.get("cohort_id"))
                if reference is not None and reference > 0 and row.get("status") == "completed" and row.get("model_mode") == "analytical":
                    raw_gap_s = row["objective_value"] - reference
                    update = {**row, "reference_type": "exact_analytical", "reference_objective_value": reference,
                              "raw_reference_gap_s": raw_gap_s,
                              "optimality_gap_pct": 0.0 if abs(raw_gap_s) <= 1e-8 else raw_gap_s / reference * 100,
                              "gap_quantity": "declared_penalized_analytical_objective_not_unrestricted_physical_race_time"}
                    if raw_gap_s < -1e-8:
                        update.update(status="invalid", error="objective beats declared exact DP reference beyond tolerance; numerical reference violation",
                                      violations=list(row.get("violations", [])) + ["exact_reference_violation"])
                    save(update)
            # Top-only replays are rerun without replacing the measured optimization
            # sample; generate no replay for failed/incomplete cohorts.
            if not cancelled and plan["replay_policy"].get("mode") == "top":
                groups = {}
                for row in results.values():
                    if row["status"] == "completed" and row["model_mode"] == "full_2d":
                        groups.setdefault(row["cohort_id"], []).append(row)
                count = plan["replay_policy"].get("count", 1)
                for cohort, rows in groups.items():
                    if cancelled:
                        break
                    cohort_results = [result for result in results.values() if result["cohort_id"] == cohort]
                    if not all(result["status"] == "completed" for result in cohort_results):
                        continue
                    for row in sorted(rows, key=lambda value: (value["race_time_s"], value["id"]))[:count]:
                        if cancel_check is not None and cancel_check():
                            cancelled = True
                            break
                        if "replay" in row:
                            continue
                        # These optional reruns are isolated processes too; poll so
                        # cancellation cannot hang behind a full optional replay.
                        pool = ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn"), initializer=_initialize_worker)
                        replay_future = pool.submit(run_case, {**by_id[row["id"]], "replay": True})
                        while not replay_future.done():
                            if cancel_check is not None and cancel_check():
                                cancelled = True
                                break
                            wait([replay_future], timeout=.1)
                        if cancelled:
                            if hasattr(pool, "terminate_workers"):
                                pool.terminate_workers()
                            else:
                                processes = list(getattr(pool, "_processes", {}).values())
                                for process in processes:
                                    process.terminate()
                                for process in processes:
                                    process.join(timeout=5)
                                pool.shutdown(wait=True, cancel_futures=True)
                            pool = None
                            save({**row, "replay_error": "optional replay cancelled; original measured result retained"})
                            break
                        try:
                            rerun = replay_future.result()
                        except Exception as error:
                            rerun = {"status": "failed", "error": f"{type(error).__name__}: {error}"}
                        pool.shutdown(wait=True)
                        pool = None
                        if rerun["status"] == "completed" and isinstance(rerun.get("replay"), dict) and math.isclose(rerun["race_time_s"], row["race_time_s"], rel_tol=0, abs_tol=1e-8):
                            save({**row, "replay": rerun["replay"], "replay_rerun_runtime_s": rerun["runtime_s"]})
                        else:
                            save({**row, "replay_error": f"Replay rerun did not reproduce measured result: {rerun.get('status')}: {rerun.get('error')}"})
            mixed_source = _implementation_fingerprint() != plan.get("implementation_fingerprint")
            for row in results.values():
                observed_fingerprint = row.get("manifest", {}).get("implementation_fingerprint")
                if observed_fingerprint and observed_fingerprint != plan.get("implementation_fingerprint"):
                    mixed_source = True
            if mixed_source:
                # Persist the exclusion, not just a decorated summary. API/export
                # readers recompute summaries and must never recover a false rank.
                for row in list(results.values()):
                    if row.get("status") == "completed":
                        save({**row, "status": "failed", "mixed_source": True,
                              "error": "experiment numerical source differs from persisted plan; measurement excluded from ranking"})
                ordered = [results[case["id"]] for case in cases if case["id"] in results]
            ordered = [results[case["id"]] for case in cases if case["id"] in results]
            summary = summarize_results(ordered, cases=cases)
            if mixed_source:
                summary["warnings"].append("Numerical implementation changed during experiment; this is mixed-source evidence, not a complete reproducible experiment.")
                summary["complete"] = False
                summary["mixed_source"] = True
                for group in summary["groups"]:
                    group.update(eligible_for_ranking=False, rank=None, relative_gap_pct=None)
                for entry in summary["cross_cohort"]:
                    entry.update(eligible_for_cross_cohort_ranking=False, mean_rank=None, mean_relative_gap_pct=None)
            comparisons = compare_runs(ordered, cases=cases)
            if mixed_source:
                for comparison in comparisons:
                    comparison.update(status="not_tested", reason="mixed_numerical_source", p_value=None, adjusted_p_value=None, statistic=None)
            # Summary explicitly carries completeness even on cancelled experiments;
            # it is not a partially written artifact masquerading as a complete run.
            self.store.save_artifact(experiment_id, "summary.json", summary)
            self.store.save_artifact(experiment_id, "comparisons.json", comparisons)
            progress = _progress(cases, results)
            status = "cancelled" if cancelled else "failed" if mixed_source else "completed"
            self.store.update_experiment(experiment_id, status=status, progress=progress,
                                         error="numerical implementation changed during experiment" if mixed_source else None)
            if progress_callback is not None:
                progress_callback({"experiment_id": experiment_id, "status": status, **progress})
            return {"id": experiment_id, "experiment_id": experiment_id, "status": status,
                    "total_runs": len(cases), "progress": progress, "summary": summary,
                    "comparisons": comparisons, "runs": ordered, "warnings": plan["warnings"]}
        except BaseException as error:
            if pool is not None:
                if hasattr(pool, "terminate_workers"):
                    pool.terminate_workers()
                else:
                    pool.shutdown(wait=True, cancel_futures=True)
            for case in cases:
                if results.get(case["id"], {}).get("status") == "running":
                    save({**_case_metadata(case), "status": "interrupted", "error": f"coordinator interrupted: {type(error).__name__}: {error}"})
            self.store.update_experiment(experiment_id, status="interrupted", progress=_progress(cases, results),
                                         error=f"{type(error).__name__}: {error}")
            raise


__all__ = ["expand_experiment", "run_case", "ExperimentRunner"]

"""Bounded, auditable multi-stage campaign plans and deterministic paired shards."""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
import json
import math

from ..config import configuration_hash
from ..experiments.runner import expand_experiment
from ..schemas import finite_number, integer
from ..storage import json_bytes, safe_id
from .sources import config_root, source_manifest

_ROLES = {"reference", "tuning", "ablation", "sensitivity", "validation", "holdout", "arena", "replanning"}
_DEFAULT_BUDGET = {"max_cases": 2000, "max_evaluations": 5000000, "max_wall_time_s": 3600, "max_workers": 2}


def load_campaign_preset(name):
    if name not in {"smoke", "research", "extended"}:
        raise ValueError("Campaign preset must be smoke, research or extended")
    return json.loads((config_root() / f"{name}.json").read_text(encoding="utf-8"))


def list_campaign_presets():
    return [{"id": name, "name": (spec := load_campaign_preset(name))["name"],
             "description": spec.get("description", ""), "budget": spec["budget"],
             "stage_count": len(spec["stages"]), "cpu_only": True}
            for name in ("smoke", "research", "extended")]


def resolve_campaign(spec):
    if not isinstance(spec, dict):
        raise ValueError("Campaign spec must be an object")
    json_bytes(spec)
    spec = deepcopy(spec)
    allowed = {"schema_version", "name", "description", "preset", "stages", "budget"}
    if set(spec) - allowed:
        raise ValueError(f"Unsupported campaign fields: {sorted(set(spec) - allowed)}")
    if "preset" in spec:
        if set(spec) - {"preset", "budget", "name", "description"}:
            raise ValueError("Preset campaigns accept only preset, budget, name and description")
        base = load_campaign_preset(spec.pop("preset"))
        if "budget" in spec:
            if not isinstance(spec["budget"], dict):
                raise ValueError("budget must be an object")
            spec["budget"] = {**base["budget"], **spec["budget"]}
        spec = {**base, **spec}
    if spec.get("schema_version", 1) != 1:
        raise ValueError("Unsupported campaign schema version")
    if not isinstance(spec.get("name"), str) or not 1 <= len(spec["name"]) <= 200:
        raise ValueError("Campaign name must contain 1..200 characters")
    budget = spec.get("budget", {})
    if not isinstance(budget, dict) or set(budget) - set(_DEFAULT_BUDGET):
        raise ValueError(f"budget accepts only {sorted(_DEFAULT_BUDGET)}")
    budget = {**_DEFAULT_BUDGET, **budget}
    for key in ("max_cases", "max_evaluations", "max_workers"):
        integer(f"budget.{key}", budget[key], 1)
    finite_number("budget.max_wall_time_s", budget["max_wall_time_s"], 0)
    if not 0 < budget["max_wall_time_s"] <= 86400 or budget["max_cases"] > 10000 or budget["max_evaluations"] > 100000000 or budget["max_workers"] > 32:
        raise ValueError("Campaign hard limits: 10000 unique cases, 100000000 work units, 86400 wall seconds, 32 workers")
    stages = spec.get("stages")
    if not isinstance(stages, list) or not 1 <= len(stages) <= 32:
        raise ValueError("Campaign requires 1..32 explicit experiment stages")
    ids = set()
    for stage in stages:
        if not isinstance(stage, dict) or set(stage) - {"id", "name", "role", "spec"}:
            raise ValueError("Each stage accepts id, name, role and spec only")
        safe_id(stage.get("id"), "stage id")
        if stage["id"] in ids:
            raise ValueError("Campaign stage ids must be unique")
        ids.add(stage["id"])
        if stage.get("role") not in _ROLES:
            raise ValueError(f"stage.role must be one of {sorted(_ROLES)}")
        if not isinstance(stage.get("name", stage["id"]), str):
            raise ValueError("stage.name must be a string")
        if not isinstance(stage.get("spec"), dict):
            raise ValueError("stage.spec must be an experiment specification")
    spec.update(schema_version=1, budget=budget)
    return spec


def _case_cost(case):
    optimizer = case.get("optimizer", {})
    if case["solver"] == "beam":
        from ..experiments.runner import _beam_cost
        return _beam_cost(optimizer, max_stops=case["scenario"].get("rules", {}).get("max_stops", 3))
    if case["solver"] in {"daga", "daga_v2", "sga"}:
        population, generations = optimizer.get("population", 20), optimizer.get("generations", 10)
        budget = optimizer.get("evaluation_budget")
        return min(generations, budget // population if budget is not None else generations) * population + 1
    if case["solver"] == "dp":
        return 24 * case["scenario"]["total_laps"] ** 2 * (case["scenario"].get("rules", {}).get("max_stops", 3) + 1)
    return 1


def _car_steps(case):
    scenario = case["scenario"]
    if scenario["model_mode"] != "full_2d":
        return 0
    max_time = scenario.get("max_time_s") or scenario["total_laps"] * 400 + 300
    cars = 1 + (len(scenario.get("reference_field", [])) if scenario.get("race_mode") == "arena" else 0)
    return math.ceil(max_time / scenario.get("timestep_s", .05)) * cars


def plan_campaign(spec):
    spec = resolve_campaign(spec)
    stages, all_cases, memberships, warnings = [], {}, defaultdict(list), []
    raw_runs = 0
    evaluation_estimate = 0
    car_steps = 0
    for stage in spec["stages"]:
        plan = expand_experiment(stage["spec"])
        new_cases = []
        for case in plan["cases"]:
            memberships[case["id"]].append(stage["id"])
            if case["id"] in all_cases:
                if all_cases[case["id"]] != case:
                    raise ValueError("Conflicting duplicate case identity across stages")
                continue
            all_cases[case["id"]] = case
            new_cases.append(case)
            evaluation_estimate += _case_cost(case)
            car_steps += _car_steps(case)
        raw_runs += plan["total_runs"]
        stages.append({"id": stage["id"], "name": stage.get("name", stage["id"]), "role": stage["role"],
                       "total_runs": plan["total_runs"], "unique_runs": len(new_cases),
                       "estimated_evaluations": sum(_case_cost(case) for case in new_cases),
                       "estimated_car_steps": sum(_car_steps(case) for case in new_cases),
                       "model_modes": sorted({case["scenario"]["model_mode"] for case in plan["cases"]}),
                       "case_ids": [case["id"] for case in plan["cases"]],
                       "execution_case_ids": [case["id"] for case in new_cases], "experiment_plan": plan,
                       "spec": stage["spec"]})
        warnings.extend(f"{stage['id']}: {warning}" for warning in plan["warnings"])
    budget = spec["budget"]
    if len(all_cases) > budget["max_cases"] or evaluation_estimate > budget["max_evaluations"]:
        raise ValueError(f"Campaign budget exceeded: {len(all_cases)} unique cases / {evaluation_estimate} estimated work units; limits {budget['max_cases']} / {budget['max_evaluations']}")
    holdout = [stage for stage in stages if stage["role"] == "holdout"]
    tuning = [stage for stage in stages if stage["role"] in {"tuning", "ablation", "sensitivity"}]
    tune_optimizer_seeds = {case["optimizer_seed"] for stage in tuning for case in stage["experiment_plan"]["cases"]}
    tune_environment_seeds = {case["environment_seed"] for stage in tuning for case in stage["experiment_plan"]["cases"]}
    tune_maps = {case["scenario"]["track_id"] for stage in tuning for case in stage["experiment_plan"]["cases"]}
    for stage in holdout:
        for case in stage["experiment_plan"]["cases"]:
            if case["optimizer_seed"] in tune_optimizer_seeds or case["environment_seed"] in tune_environment_seeds:
                raise ValueError("Holdout optimizer seeds AND environment seeds must each be disjoint from tuning/ablation/sensitivity")
        if any(case["scenario"]["track_id"] in tune_maps for case in stage["experiment_plan"]["cases"]):
            warnings.append(f"{stage['id']}: holdout seeds are disjoint but some maps are shared; report seed holdout, not unseen-map validation.")
    if not holdout:
        warnings.append("No held-out evaluation stage declared; do not claim out-of-sample generalization.")
    if raw_runs != len(all_cases):
        warnings.append(f"{raw_runs - len(all_cases)} repeated stage memberships reuse exactly identical measurements; they are not additional samples.")
    warnings.extend(["CPU-only solvers: GPU/TPU provides no acceleration; do not request scarce accelerator quota.",
                     "Wall time is a hard execution budget, not a predicted duration. Process/car-step estimates do not guarantee completion.",
                     "Fixed predeclared stages do not auto-tune on holdout outcomes. Every missing/failed case remains in planned denominators."])
    manifest = source_manifest()
    portable = {"spec": spec, "source_fingerprint": manifest["source_fingerprint"],
                "stages": [{"id": stage["id"], "role": stage["role"], "case_ids": stage["case_ids"]} for stage in stages],
                "cases": list(all_cases.values())}
    plan_hash = configuration_hash(portable)
    return {"schema_version": 1, "campaign_id": "campaign-" + plan_hash[:24], "id": "campaign-" + plan_hash[:24],
            "name": spec["name"], "description": spec.get("description", ""), "spec": spec,
            "plan_hash": plan_hash, "source_fingerprint": manifest["source_fingerprint"], "source_manifest": manifest,
            "stages": stages, "cases": list(all_cases.values()), "case_stages": dict(memberships),
            "total_runs": len(all_cases), "requested_stage_runs": raw_runs,
            "estimated_evaluations": evaluation_estimate, "estimated_car_steps": car_steps,
            "max_wall_time_s": budget["max_wall_time_s"], "budget": budget,
            "cpu_only": True, "gpu_acceleration": False, "warnings": warnings}


def shard_plan(plan, shards=1):
    shards = integer("shards", shards, 1)
    if shards > 64:
        raise ValueError("At most64 deterministic compute shards are supported")
    blocks = defaultdict(list)
    for case in plan["cases"]:
        # Keep every treatment sharing both paired seed labels together, including
        # policy/ablation/budget variants and repeated stage memberships.
        key = (case["cohort_id"], case["optimizer_seed"], case["environment_seed"])
        blocks[key].append(case)
    if shards > max(1, len(blocks)):
        raise ValueError(f"shards={shards} exceeds {len(blocks)} indivisible paired blocks")
    assignments = [{"index": index, "case_ids": [], "estimated_evaluations": 0, "estimated_car_steps": 0, "paired_blocks": 0}
                   for index in range(shards)]
    weighted = sorted(blocks.items(), key=lambda pair: (-sum(_case_cost(case) + _car_steps(case) / 100 for case in pair[1]), configuration_hash({"block": pair[0]})))
    for _, cases in weighted:
        target = min(assignments, key=lambda entry: (entry["estimated_evaluations"] + entry["estimated_car_steps"] / 100, entry["index"]))
        target["case_ids"].extend(case["id"] for case in sorted(cases, key=lambda item: item["id"]))
        target["estimated_evaluations"] += sum(_case_cost(case) for case in cases)
        target["estimated_car_steps"] += sum(_car_steps(case) for case in cases)
        target["paired_blocks"] += 1
    for entry in assignments:
        entry["total_runs"] = len(entry["case_ids"])
        entry["shard_hash"] = configuration_hash({"plan_hash": plan["plan_hash"], "index": entry["index"], "case_ids": entry["case_ids"]})
    return {"schema_version": 1, "campaign_id": plan["campaign_id"], "plan_hash": plan["plan_hash"],
            "source_fingerprint": plan["source_fingerprint"], "shard_count": shards, "shards": assignments,
            "algorithm": "paired-block deterministic descending cost greedy balance; ties by hash and shard index"}

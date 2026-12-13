"""Read completed campaign evidence; write cohort-safe Vietnamese analysis artifacts.

Usage: python scripts/analyze_mass_results.py CAMPAIGN_ROOT [REPORT.json ...] --output DIR
No optimization, simulation, source changes, live polling or account operations.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from f1lab.config import configuration_hash
from f1lab.experiments.statistics import compare_runs, holm_adjust, summarize_results, summarize_samples

TERMINAL = {"completed", "failed", "cancelled", "budget_exhausted", "interrupted", "incomplete", "dnf"}
NOTES = [
    "Không gộp trung bình giây đua giữa đường đua, model_mode hoặc cấu hình khác cohort.",
    "Objective gồm phạt luật/rủi ro; race_time_s không gồm phạt. Không chọn thắng chỉ từ thời gian khi phạt khác nhau.",
    "CI/p-value phản ánh mẫu seed đã khai báo, không phải sai số mô hình hay kiểm định dữ liệu F1 thực.",
    "Nhóm thiếu/lỗi/DNF/route-invalid không được xếp hạng từ trung bình người sống sót.",
    "Win/tie là đơn vị suy luận trong so sánh ghép cặp, không phải tổng số ô seed nhân chéo.",
    "Runtime tối ưu, mô phỏng và tổng trial là chi phí khác nhau; tổng elapsed trial không phải CPU-time hay wall-clock campaign. Chạy nhiều worker có contention và coordinator/report overhead; không coi runtime cục bộ là chi phí CPU thuần.",
    "Replanning dùng bounded suffix search, không phải DAGA warm-start; số evaluation trong event báo riêng.",
    "Surrogate residual là engine minus speed-envelope, không phải optimality gap hoặc lỗi so với thực tế.",
    "Tuning/ablation/sensitivity và holdout trình bày riêng; membership lặp không tạo mẫu độc lập.",
]


def _json(path):
    with Path(path).open(encoding="utf-8") as stream:
        return json.load(stream, parse_constant=lambda value: (_ for _ in ()).throw(ValueError(f"JSON chứa số không hữu hạn: {value}")))


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _success(row):
    return row.get("status") == "completed" and not row.get("violations") and _finite(row.get("race_time_s")) and row["race_time_s"] > 0


def _scenario(row):
    return row.get("scenario", row.get("manifest", {}).get("effective_scenario", {}))


def _treatment(row):
    case = row.get("manifest", {}).get("case", {})
    scenario = _scenario(row)
    base = row.get("treatment") or {"solver": row.get("solver"), "pace": row.get("pace", "balanced"),
        "racing_line": row.get("racing_line", "center"), "ablation": row.get("ablation_name", "baseline"),
        "optimizer": row.get("optimizer", case.get("optimizer", {})),
        "replan": row.get("replan", case.get("replan", scenario.get("replan", False)))}
    if base.get("replan") and scenario.get("replanning_policy") is not None and "replanning_policy" not in base:
        base = {**base, "replanning_policy": scenario.get("replanning_policy")}
    return base


def _treatment_id(row):
    return row.get("treatment_id") or configuration_hash(_treatment(row))[:20]


def _cohort(row):
    return row.get("cohort_id") or configuration_hash({"scenario": {
        k: v for k, v in _scenario(row).items() if k not in {"environment_seed", "id", "name", "replan"}},
        "track_id": row.get("track_id"), "model_profile": row.get("model_profile"), "model_mode": row.get("model_mode")})[:24]


def _label(treatment):
    optimizer = treatment.get("optimizer") or {}
    budget = optimizer.get("evaluation_budget")
    parts = [treatment.get("solver"), treatment.get("pace", "balanced"),
             treatment.get("ablation", "baseline"), "replan" if treatment.get("replan") else "fixed",
             f"budget={budget}" if budget is not None else f"pop={optimizer.get('population', '?')},gen={optimizer.get('generations', '?')}"]
    if optimizer.get("init_prior") is not None:
        parts.append(f"prior={optimizer['init_prior']}")
    policy = treatment.get("replanning_policy")
    if treatment.get("replan") and isinstance(policy, dict):
        parts.append(f"policy={policy.get('forecast_mode', 'fixed')}:g={policy.get('min_gain_s', 0.0)}")
    return "/".join(str(v) for v in parts)


def load_inputs(inputs):
    """Use terminal reports only; never read partial worker stores or start jobs."""
    paths = []
    for value in inputs:
        path = Path(value).expanduser().resolve()
        if path.is_file():
            paths.append(path)
        elif path.is_dir():
            if (path / "report.json").is_file():
                paths.append(path / "report.json")
            elif (path / "campaign.json").is_file():
                state = _json(path / "campaign.json")
                raise ValueError(f"Campaign chưa có report cuối: {state.get('status')}")
            else:
                paths.extend(sorted(path.glob("**/campaigns/*/report.json")))
                if (path / "campaigns").is_dir():
                    paths.extend(sorted((path / "campaigns").glob("*/report.json")))
        else:
            raise ValueError(f"Input không tồn tại: {path}")
    reports, seen = [], set()
    for path in dict.fromkeys(paths):
        report = _json(path)
        if not isinstance(report, dict) or not isinstance(report.get("runs"), list) or not isinstance(report.get("summary"), dict):
            raise ValueError(f"Không phải campaign/result report: {path}")
        state_path = path.parent / "campaign.json"
        state = _json(state_path) if state_path.is_file() else {}
        if not state and isinstance(report.get("experiment"), dict):
            state = report["experiment"]
        status = state.get("status", report.get("status"))
        if status not in TERMINAL:
            raise ValueError(f"Không đọc campaign đang chạy: {path} ({status})")
        plan = state.get("plan", report.get("plan"))
        identity = report.get("campaign_id", report.get("id", path.stem))
        if identity in seen:
            raise ValueError(f"Campaign lặp input; không nhân số mẫu: {identity}")
        seen.add(identity)
        reports.append({"path": str(path), "report": report, "plan": plan,
                        "id": identity, "status": status, "checksum": hashlib.sha256(path.read_bytes()).hexdigest()})
    if not reports:
        raise ValueError("Không có report campaign cuối trong input")
    return reports


def _stat(values):
    values = [float(v) for v in values if _finite(v)]
    if not values:
        return None
    summary = summarize_samples(values)
    # Extra optimizer/runtime/residual fields are descriptive; no IID assumption.
    return {"sample_count": len(values), "mean": summary["mean"], "median": summary["median"],
            "p5": summary["p5"], "p95": summary["p95"], "best": summary["best"], "mean_ci": None}


def _counts(rows):
    counts = Counter(row.get("status", "missing") for row in rows)
    return {"requested_count": len(rows), "successful_count": sum(_success(r) for r in rows),
            "failed_count": counts["failed"], "invalid_count": counts["invalid"], "dnf_count": counts["dnf"],
            "missing_count": counts["missing"], "cancelled_count": counts["cancelled"],
            "interrupted_count": counts["interrupted"], "status_counts": dict(counts),
            "route_invalid_count": sum("physical_route_excursion" in r.get("violations", []) for r in rows)}


def _records(report, plan):
    observed = {}
    for row in report["runs"]:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or row["id"] in observed:
            raise ValueError("Run ID thiếu hoặc trùng; không được nhân số mẫu")
        observed[row["id"]] = row
    cases = plan.get("cases") if isinstance(plan, dict) else None
    if cases is None:
        return list(observed.values()), None
    if set(observed) - {case["id"] for case in cases}:
        raise ValueError("Report chứa run ngoài plan")
    return [{**case, **observed.get(case["id"], {}),
             "status": observed.get(case["id"], {}).get("status", "missing")} for case in cases], cases


def _objective_comparisons(records, cases):
    """Reuse seed blocking, missing-pair suppression and tie handling for objective."""
    objective_rows = []
    for row in records:
        value = row.get("objective_value")
        objective_rows.append({**row, "race_time_s": value if _finite(value) and value > 0 else None})
    return compare_runs(objective_rows, cases=cases)


def analyze(reports):
    tables = {name: [] for name in ("campaigns", "stages", "groups", "comparisons", "runs", "map_coverage", "exact_reference_join", "warnings")}
    seen_runs = {}
    exact_candidates = []
    for source in reports:
        report, plan = source["report"], source["plan"]
        campaign = source["id"]
        source_fingerprint = report.get("source_fingerprint") or (plan or {}).get("source_fingerprint")
        records, cases = _records(report, plan)
        summary = report["summary"]
        if cases is not None:
            verified = summarize_results(report["runs"], cases=cases)
            if any(summary.get(k) != verified[k] for k in ("requested_count", "successful_count", "missing_count")):
                raise ValueError("Report summary không khớp persisted plan/runs")
        else:
            tables["warnings"].append({"campaign_id": campaign, "warning": "Report-only: không có plan; mẫu thiếu chỉ xác minh từ summary đã lưu, không suy lại từ survivors."})
        plan_stages = (plan or {}).get("stages", [])
        if plan is not None and not plan_stages and cases is not None:
            plan_stages = [{"id": "experiment", "role": "unclassified", "case_ids": [c["id"] for c in cases],
                            "experiment_plan": {"cases": cases}}]
        stage_definitions = {stage["id"]: stage for stage in plan_stages}
        memberships = defaultdict(list)
        for stage in stage_definitions.values():
            for run_id in stage.get("case_ids", [c["id"] for c in stage.get("experiment_plan", {}).get("cases", [])]):
                memberships[run_id].append(stage["id"])
        if not stage_definitions:
            for row in records:
                memberships[row["id"]] = ["campaign_only"]
        for row in records:
            key = row["id"]
            measured_hash = configuration_hash({k: row.get(k) for k in ("status", "race_time_s", "objective_value", "strategy")})
            previous = seen_runs.setdefault(key, (campaign, measured_hash))
            duplicate = previous[0] != campaign
            if duplicate:
                tables["warnings"].append({"campaign_id": campaign, "warning": f"Run {key} cũng thuộc {previous[0]}; không gộp campaign thành replicate; kết quả {'trùng' if previous[1] == measured_hash else 'khác'}."})
            scenario, treatment = _scenario(row), _treatment(row)
            events = row.get("events", []) or []
            decisions = [e for e in events if e.get("kind") == "replan_decision" and e.get("car_id", row.get("candidate_id", "candidate")) == row.get("candidate_id", "candidate")]
            changes = [e for e in events if e.get("kind") == "strategy_update" and e.get("car_id", "candidate") == row.get("candidate_id", "candidate")]
            flags = [e for e in events if e.get("kind") in {"sc_start", "vsc_start"}]
            realized = row.get("manifest", {}).get("realized_event_schedule", [])
            replan_evals = sum(e.get("evaluations", 0) for e in decisions if _finite(e.get("evaluations")))
            hysteresis_blocked_count = sum(1 for e in decisions if e.get("hysteresis_blocked"))
            race, objective = row.get("race_time_s"), row.get("objective_value")
            penalty = objective - race if _finite(objective) and _finite(race) else None
            model = row.get("manifest", {}).get("configuration", {}).get("model", {})
            source_circuit = model.get("circuit")
            if row.get("model_mode", scenario.get("model_mode")) == "analytical" and source_circuit and source_circuit.lower() != str(row.get("track_id", scenario.get("track_id", ""))).lower():
                warning = {"campaign_id": campaign, "warning": f"Analytical map label khác profile circuit: {row.get('track_id')} / {source_circuit}; hình học không được dùng."}
                if warning not in tables["warnings"]:
                    tables["warnings"].append(warning)
            history = row.get("history") or {}
            best_curve = history.get("best_so_far", history.get("best_time", []))
            finite_curve = [v for v in best_curve if _finite(v)]
            final_best = finite_curve[-1] if finite_curve else None
            reached = next((i + 1 for i, v in enumerate(best_curve) if _finite(v) and final_best is not None and abs(v - final_best) <= 1e-9), None)
            history_evaluations = history.get("evaluations", [])
            flat = {"campaign_id": campaign, "run_id": key, "stage_ids": memberships[key],
                "roles": sorted({stage_definitions[s].get("role", "unknown") for s in memberships[key] if s in stage_definitions}),
                "cohort_id": _cohort(row), "treatment_id": _treatment_id(row), "treatment": _label(treatment),
                "solver": treatment.get("solver"), "pace": treatment.get("pace"), "ablation": treatment.get("ablation"),
                "replan": treatment.get("replan"), "optimizer_seed": row.get("optimizer_seed"), "environment_seed": row.get("environment_seed"),
                "track_id": row.get("track_id", scenario.get("track_id")), "model_profile": row.get("model_profile", scenario.get("model_profile")),
                "model_mode": row.get("model_mode", scenario.get("model_mode")), "race_mode": scenario.get("race_mode", "ghost"),
                "analytical_source_circuit": source_circuit,
                "optimizer_configuration": treatment.get("optimizer", {}),
                "variant": (treatment.get("optimizer") or {}).get("variant"),
                "init_prior": (treatment.get("optimizer") or {}).get("init_prior"),
                "replanning_policy": scenario.get("replanning_policy"),
                "timestep_s": scenario.get("timestep_s"),
                "hysteresis_blocked_count": hysteresis_blocked_count,
                "history_generations": len(best_curve), "final_best_objective": final_best,
                "first_final_best_generation": reached,
                "first_final_best_evaluations": history_evaluations[reached - 1] if reached is not None and len(history_evaluations) >= reached else None,
                "observed_pc_min": min(history.get("pc", [])) if history.get("pc") else None,
                "observed_pc_max": max(history.get("pc", [])) if history.get("pc") else None,
                "observed_pm_min": min(history.get("pm", [])) if history.get("pm") else None,
                "observed_pm_max": max(history.get("pm", [])) if history.get("pm") else None,
                "observed_chaos_events": len(history.get("chaos_events", [])),
                "total_laps": scenario.get("total_laps"), "temperature_c": scenario.get("temperature_c"),
                "pit_loss_s": scenario.get("pit_loss_s"), "pit_service_s": scenario.get("pit_service_s"),
                "status": row.get("status"), "is_successful": _success(row), "race_time_s": race,
                "objective_value": objective, "penalty_s": penalty, "runtime_s": row.get("runtime_s"),
                "optimizer_runtime_s": row.get("optimizer_runtime_s"), "simulation_runtime_s": row.get("simulation_runtime_s"),
                "evaluation_count": row.get("evaluation_count"), "replan_evaluation_count": replan_evals,
                "replan_decision_count": len(decisions), "strategy_update_count": len(changes),
                "realized_flag_count": len(flags), "scheduled_flag_count": sum(e.get("kind") in {"sc", "vsc"} for e in realized),
                "replan_no_decision": bool(treatment.get("replan")) and not decisions,
                "replan_no_strategy_update": bool(treatment.get("replan")) and not changes,
                "surrogate_residual_s": row.get("surrogate_residual_s"), "optimality_gap_pct": row.get("optimality_gap_pct"),
                "raw_reference_gap_s": row.get("raw_reference_gap_s"), "reference_type": row.get("reference_type"),
                "violations": row.get("violations", []), "route_invalid": "physical_route_excursion" in row.get("violations", []),
                "error": row.get("error"), "duplicate_other_campaign": duplicate, "strategy": row.get("strategy"),
                "config_hash": row.get("config_hash"), "source_fingerprint": source_fingerprint}
            tables["runs"].append(flat)
            if flat["model_mode"] == "analytical":
                configuration = row.get("manifest", {}).get("configuration")
                observed_hash = row.get("manifest", {}).get("configuration_hash")
                actual_hash = configuration_hash(configuration) if isinstance(configuration, dict) else None
                if actual_hash and observed_hash and actual_hash != observed_hash:
                    tables["warnings"].append({"campaign_id": campaign, "warning": f"Run {key}: evaluator configuration hash không khớp snapshot; không join DP."})
                    actual_hash = None
                exact_candidates.append({"flat": flat, "configuration_hash": actual_hash,
                    "configuration": configuration, "source_fingerprint": source_fingerprint,
                    "implementation_fingerprint": row.get("manifest", {}).get("implementation_fingerprint"),
                    "reference_type": row.get("reference_type")})
        tables["campaigns"].append({"campaign_id": campaign, "name": report.get("name"), "status": source["status"],
            **{k: summary.get(k) for k in ("requested_count", "executed_count", "successful_count", "failed_count", "invalid_count", "dnf_count", "missing_count", "complete")},
            "unique_observed_runs": len(report["runs"]), "requested_stage_runs": (plan or {}).get("requested_stage_runs"),
            "cohort_count": summary.get("cohort_count"), "source_fingerprint": source_fingerprint,
            "input_path": source["path"], "input_sha256": source["checksum"]})
        for stage in report.get("stages", []):
            tables["stages"].append({"campaign_id": campaign, "stage_id": stage["id"], "name": stage.get("name"),
                "role": stage.get("role"), "status": stage.get("status"),
                **{k: stage["summary"].get(k) for k in ("requested_count", "executed_count", "successful_count", "failed_count", "invalid_count", "dnf_count", "missing_count", "complete")}})
        scopes = [("campaign", "all_roles_not_pooled", records, cases, summary, report.get("comparisons", []))]
        for stage_id, definition in stage_definitions.items():
            stage_cases = definition.get("experiment_plan", {}).get("cases", [])
            stage_ids = {c["id"] for c in stage_cases}
            stage_rows = [r for r in records if r["id"] in stage_ids]
            stored = next((s for s in report.get("stages", []) if s["id"] == stage_id), {})
            scopes.append((stage_id, definition.get("role", "unknown"), stage_rows, stage_cases,
                stored.get("summary") or summarize_results(stage_rows, cases=stage_cases),
                stored.get("comparisons") if "comparisons" in stored else compare_runs(stage_rows, cases=stage_cases)))
        for scope, role, rows, scope_cases, stored_summary, stored_comparisons in scopes:
            _groups(tables, campaign, scope, role, rows, stored_summary)
            objective_tests = _objective_comparisons(rows, scope_cases) if scope_cases is not None or (
                stored_summary.get("requested_count") == len(rows) and all(_success(r) for r in rows)) else []
            for metric, tests in (("race_time_s", stored_comparisons), ("objective_value", objective_tests)):
                for comparison in tests:
                    selected = [r["id"] for r in rows if _cohort(r) == comparison["cohort_id"] and _treatment_id(r)
                                in {comparison["left_treatment_id"], comparison["right_treatment_id"]}]
                    contrast = _comparison(campaign, scope, role, metric, comparison)
                    contrast["evidence_hash"] = configuration_hash(sorted(selected))
                    tables["comparisons"].append(contrast)
        for warning in list(report.get("scientific_notes", [])) + list(summary.get("warnings", [])):
            tables["warnings"].append({"campaign_id": campaign, "warning": warning})
    _join_exact_references(tables, exact_candidates)
    _finish_tables(tables)
    return tables


def _join_exact_references(tables, candidates):
    references = defaultdict(list)
    for item in candidates:
        row = item["flat"]
        if row["solver"] == "dp" and row["is_successful"] and item["reference_type"] == "exact_analytical" and item["configuration_hash"] and _finite(row["objective_value"]):
            references[item["configuration_hash"]].append(item)
    for item in candidates:
        row, digest = item["flat"], item["configuration_hash"]
        matches = [ref for ref in references.get(digest, [])
                   if ref["flat"]["campaign_id"] == row["campaign_id"] or (
                       item["source_fingerprint"] and item["source_fingerprint"] == ref["source_fingerprint"]
                       and item["implementation_fingerprint"] and item["implementation_fingerprint"] == ref["implementation_fingerprint"])]
        values = [ref["flat"]["objective_value"] for ref in matches]
        consistent = bool(values) and max(values) - min(values) <= 1e-8
        reference = values[0] if consistent else None
        objective = row["objective_value"]
        delta = objective - reference if reference is not None and _finite(objective) else None
        violation = delta is not None and delta < -1e-8
        joined = {"campaign_id": row["campaign_id"], "run_id": row["run_id"], "stage_ids": row["stage_ids"],
            "cohort_id": row["cohort_id"], "solver": row["solver"], "treatment": row["treatment"],
            "model_profile": row["model_profile"], "track_id": row["track_id"], "total_laps": row["total_laps"],
            "configuration_hash": digest, "objective_value": objective, "race_time_s": row["race_time_s"],
            "reference_objective_value": reference, "signed_reference_gap_s": delta,
            "signed_reference_gap_pct": delta / reference * 100 if delta is not None and reference > 0 else None,
            "reference_run_ids": sorted({ref["flat"]["run_id"] for ref in matches}),
            "reference_campaigns": sorted({ref["flat"]["campaign_id"] for ref in matches}),
            "reference_status": "negative_reference_violation" if violation else "matched_exact_analytical" if reference is not None else "conflicting_dp_values" if values else "no_matching_exact_reference",
            "is_successful": row["is_successful"], "eligible_for_gap_interpretation": row["is_successful"] and reference is not None and not violation,
            "comparison_quantity": "penalized_objective_not_raw_race_time", "p_value": None}
        tables["exact_reference_join"].append(joined)
        if violation or values and not consistent:
            tables["warnings"].append({"campaign_id": row["campaign_id"], "warning": f"Run {row['run_id']}: {joined['reference_status']}; giữ signed gap, không tuyên bố vượt exact DP."})


def _groups(tables, campaign, scope, role, records, summary):
    grouped = defaultdict(list)
    for row in records:
        grouped[_cohort(row), _treatment_id(row)].append(row)
    for group in summary.get("groups", []):
        rows = grouped.get((group["cohort_id"], group["treatment_id"]), [])
        timing = group.get("race_time") or group.get("race_time_s") or {}
        values = {}
        for metric in ("objective_value", "optimizer_runtime_s", "simulation_runtime_s", "runtime_s", "evaluation_count", "surrogate_residual_s"):
            eligible = rows if metric in {"optimizer_runtime_s", "simulation_runtime_s", "runtime_s", "evaluation_count"} else [r for r in rows if _success(r)]
            values[metric] = _stat([r.get(metric) for r in eligible if r.get("status") not in {"missing", "queued", "running", "cancelled"}])
        penalties = [r["objective_value"] - r["race_time_s"] for r in rows
                     if _success(r) and _finite(r.get("objective_value"))]
        count = {k: group.get(k) for k in ("requested_count", "executed_count", "successful_count", "invalid_count", "dnf_count", "missing_count", "failed_count")}
        penalty = _stat(penalties)
        extra = {metric + "_" + statistic: (value or {}).get(statistic) for metric, value in values.items()
                 for statistic in ("sample_count", "mean", "median", "p5", "p95")}
        tables["groups"].append({"campaign_id": campaign, "scope": scope, "role": role,
            "cohort_id": group["cohort_id"], "treatment_id": group["treatment_id"], "treatment": _label(group.get("treatment", group)),
            "solver": group.get("solver", group.get("treatment", {}).get("solver")),
            "track_id": sorted({r.get("track_id", _scenario(r).get("track_id", "unknown")) for r in rows}),
            "model_mode": sorted({r.get("model_mode", _scenario(r).get("model_mode", "unknown")) for r in rows}),
            **count, "eligible_for_race_ranking": group.get("eligible_for_ranking", False),
            "race_rank": group.get("rank"), "race_relative_gap_pct": group.get("relative_gap_pct"),
            "race_time_mean_s": timing.get("mean"), "race_time_ci": timing.get("mean_ci"),
            "independent_sample_count": timing.get("independent_sample_count"), "sampling_unit": timing.get("sampling_unit"),
            "penalty_mean_s": (penalty or {}).get("mean"),
            "objective_rank": None, "warnings": group.get("warnings", []), **extra})


def _comparison(campaign, scope, role, metric, value):
    interval = (value.get("difference_summary") or {}).get("mean_ci")
    left, right = value.get("left_treatment", {}), value.get("right_treatment", {})
    return {"campaign_id": campaign, "scope": scope, "role": role, "metric": metric,
        "cohort_id": value["cohort_id"], "left_treatment_id": value["left_treatment_id"],
        "right_treatment_id": value["right_treatment_id"], "left": _label(left), "right": _label(right),
        "left_solver": left.get("solver"), "right_solver": right.get("solver"),
        "left_ablation": left.get("ablation"), "right_ablation": right.get("ablation"),
        "left_replan": left.get("replan"), "right_replan": right.get("replan"),
        "requested_pair_count": value.get("requested_pair_count"), "matched_successful_pair_count": value.get("matched_successful_pair_count"),
        "missing_pair_count": value.get("missing_pair_count"), "inference_pair_count": value.get("pair_count"),
        "inference_unit": value.get("inference_unit"), "left_faster_count": value.get("left_faster_count"),
        "right_faster_count": value.get("right_faster_count"), "tie_count": value.get("tie_count"),
        "mean_difference": value.get("mean_difference"), "median_difference": value.get("median_difference"),
        "difference_ci": interval, "rank_biserial_correlation": value.get("rank_biserial_correlation"),
        "status": value.get("status"), "reason": value.get("reason"), "p_value": value.get("p_value"),
        "stored_holm_p_value": value.get("adjusted_p_value"), "analysis_holm_p_value": None,
        "ci_scope": "seed_sampling_only", "warnings": value.get("warnings", [])}


def _finish_tables(tables):
    # One family per source campaign and quantity. Stage overlap is not another test.
    families = defaultdict(dict)
    for test in tables["comparisons"]:
        key = (test["cohort_id"], test["left_treatment_id"], test["right_treatment_id"], test["evidence_hash"])
        families[test["campaign_id"], test["metric"]].setdefault(key, test)
    adjusted = {}
    for family, tests in families.items():
        keys = list(tests)
        for key, p in zip(keys, holm_adjust([tests[key]["p_value"] for key in keys])):
            adjusted[family + key] = p
    for test in tables["comparisons"]:
        key = (test["campaign_id"], test["metric"], test["cohort_id"], test["left_treatment_id"], test["right_treatment_id"], test["evidence_hash"])
        test["analysis_holm_p_value"] = adjusted[key]
        test["holm_family"] = "unique_cohort_treatment_pairs_per_campaign_and_quantity"
    cohorts = defaultdict(list)
    for group in tables["groups"]:
        cohorts[group["campaign_id"], group["scope"], group["cohort_id"]].append(group)
    for groups in cohorts.values():
        if not all(g["eligible_for_race_ranking"] and _finite(g.get("objective_value_mean")) for g in groups):
            continue
        for group in groups:
            group["objective_rank"] = 1 + sum(other["objective_value_mean"] < group["objective_value_mean"] - 1e-9 for other in groups)
            if group["race_rank"] != group["objective_rank"] and any((other.get("penalty_mean_s") or 0) > 1e-9 for other in groups):
                group["warnings"] = list(group["warnings"]) + ["Thứ hạng race-time khác objective; không dùng raw-time làm kết luận thắng."]
    coverage = defaultdict(list)
    for row in tables["runs"]:
        for stage in row["stage_ids"]:
            coverage[row["campaign_id"], stage, row["track_id"], row["model_mode"]].append(row)
    for (campaign, stage, track, mode), rows in coverage.items():
        tables["map_coverage"].append({"campaign_id": campaign, "stage_id": stage, "track_id": track,
            "model_mode": mode, **_counts(rows), "optimizer_seed_count": len({r["optimizer_seed"] for r in rows}),
            "environment_seed_count": len({r["environment_seed"] for r in rows})})


def _number(value):
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.6g}"
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def _markdown_table(rows, columns):
    if not rows:
        return "Không có dữ liệu phù hợp.\n"
    header = "| " + " | ".join(label for _, label in columns) + " |\n"
    header += "| " + " | ".join("---" for _ in columns) + " |\n"
    return header + "\n".join("| " + " | ".join(_number(row.get(key)).replace("|", "\\|").replace("\n", " ") for key, _ in columns) + " |" for row in rows) + "\n"


def _exact_summary(rows):
    groups = defaultdict(list)
    for row in rows:
        for stage in row["stage_ids"]:
            groups[row["campaign_id"], stage, row["configuration_hash"], row["treatment"]].append(row)
    result = []
    for (campaign, stage, digest, treatment), values in groups.items():
        gaps = [v["signed_reference_gap_s"] for v in values if v["is_successful"] and _finite(v["signed_reference_gap_s"])]
        summary = _stat(gaps) or {}
        result.append({"campaign_id": campaign, "scope": stage, "configuration_hash": digest,
            "treatment": treatment, "solver": values[0]["solver"], "matched_count": len(gaps),
            "unmatched_count": sum(v["reference_status"] == "no_matching_exact_reference" for v in values),
            "violation_count": sum(v["reference_status"] == "negative_reference_violation" for v in values),
            "median_signed_gap_s": summary.get("median"), "max_signed_gap_s": max(gaps) if gaps else None})
    return result


def _convergence(rows):
    groups = defaultdict(list)
    for row in rows:
        if row.get("first_final_best_generation") is not None:
            for stage in row["stage_ids"]:
                groups[row["campaign_id"], stage, row["cohort_id"], row["treatment"]].append(row)
    return [{"campaign_id": campaign, "scope": stage, "cohort_id": cohort, "treatment": treatment,
             "solver": values[0]["solver"], "count": len(values),
             "reached_generation_1": sum(v["first_final_best_generation"] == 1 for v in values),
             "max_first_final_generation": max(v["first_final_best_generation"] for v in values),
             "observed_pc": sorted({v["observed_pc_min"] for v in values if v["observed_pc_min"] is not None}
                                   | {v["observed_pc_max"] for v in values if v["observed_pc_max"] is not None}),
             "observed_pm": sorted({v["observed_pm_min"] for v in values if v["observed_pm_min"] is not None}
                                   | {v["observed_pm_max"] for v in values if v["observed_pm_max"] is not None})}
            for (campaign, stage, cohort, treatment), values in groups.items()]


def markdown(tables, plots=()):
    lines = ["# Phân tích thực nghiệm cục bộ", "", "## Phạm vi và mẫu", "",
        "Mỗi campaign trình bày riêng. Không cộng membership stage thành replicate; không gộp giây giữa các cohort.", "",
        _markdown_table(tables["campaigns"], [("campaign_id", "Campaign"), ("status", "Status"), ("requested_count", "Yêu cầu"),
            ("successful_count", "Thành công"), ("invalid_count", "Invalid"), ("dnf_count", "DNF"), ("missing_count", "Thiếu"), ("complete", "Complete")]),
        "## Stage: tuning và holdout tách riêng", "",
        _markdown_table(tables["stages"], [("stage_id", "Stage"), ("role", "Role"), ("requested_count", "Yêu cầu"),
            ("successful_count", "Thành công"), ("failed_count", "Lỗi"), ("invalid_count", "Invalid"), ("dnf_count", "DNF"), ("missing_count", "Thiếu")]),
        "## Exact analytical DP: join giữa các stage", "",
        "Join bằng toàn bộ effective evaluator configuration hash (model, nhiệt độ, pit, số vòng, rules). "
        "Không tự ghép p-value khi seed DP/GA không khớp. Gap dùng penalized objective, không dùng raw race time; negative gap >1e-8 là vi phạm reference cần điều tra, không phải vượt optimum.", "",
        _markdown_table(_exact_summary(tables["exact_reference_join"]), [("campaign_id", "Campaign"), ("scope", "Stage"),
            ("configuration_hash", "Configuration"), ("solver", "Solver"), ("treatment", "Treatment"),
            ("matched_count", "n match"), ("unmatched_count", "Không match"), ("violation_count", "Violation"),
            ("median_signed_gap_s", "Median gap s"), ("max_signed_gap_s", "Max gap s")]),
        "## So sánh ghép cặp theo stage và cohort", "",
        "Delta dương: bên trái chậm hơn/ objective lớn hơn. Win/tie theo đơn vị suy luận; Holm áp dụng các cặp cohort/treatment duy nhất trong từng campaign và quantity. Ties hoặc thiếu mẫu không tạo p-value.", ""]
    tests = [t for t in tables["comparisons"] if t["scope"] != "campaign"]
    if not tests:
        tests = tables["comparisons"]
    columns = [("scope", "Stage"), ("cohort_id", "Cohort"), ("metric", "Quantity"), ("left", "Left"), ("right", "Right"),
        ("inference_pair_count", "n suy luận"), ("missing_pair_count", "Thiếu cặp"), ("left_faster_count", "Left win"),
        ("tie_count", "Tie"), ("right_faster_count", "Right win"), ("mean_difference", "Delta"), ("difference_ci", "95% CI"),
        ("rank_biserial_correlation", "Effect r"), ("analysis_holm_p_value", "Holm p"), ("reason", "Không test")]
    for role in sorted({test["role"] for test in tests}):
        selected = [test for test in tests if test["role"] == role]
        lines.extend([f"### {role}", "", _markdown_table(selected[:60], columns)])
        if len(selected) > 60:
            lines.append(f"Hiện 60/{len(selected)} dòng; bảng đầy đủ trong comparisons.csv. Không chọn theo p-value.\n")
    rows = tables["runs"]
    sc = [r for r in rows if r["replan"]]
    failures = [r for r in rows if r["status"] in {"failed", "invalid", "dnf", "interrupted"}]
    lines.extend(["## SC / replanning và hiệu ứng bằng 0", "",
        f"{len(sc)} trial bật replanning; {sum(r['replan_no_decision'] for r in sc)} không có quyết định; "
        f"{sum(r['replan_no_strategy_update'] for r in sc)} không đổi kế hoạch; "
        f"{sum(r['replan_evaluation_count'] for r in sc)} suffix evaluations ghi trong event. "
        "Không có thay đổi không chứng minh policy vô dụng ngoài cấu hình đã thử. Các cặp hòa được giữ nguyên.", "",
        "## Ngân sách và hội tụ quan sát", "",
        _markdown_table(_convergence(rows), [("campaign_id", "Campaign"), ("scope", "Stage"), ("cohort_id", "Cohort"),
            ("solver", "Solver"), ("treatment", "Treatment"), ("count", "n history"),
            ("reached_generation_1", "Tốt nhất ở gen1"), ("max_first_final_generation", "Gen đạt cuối lớn nhất"),
            ("observed_pc", "Pc quan sát"), ("observed_pm", "Pm quan sát")]),
        "Tốt nhất cuối run đã đạt sớm là saturation quan sát trong ngân sách này, không chứng minh đã tìm global optimum. "
        "SGA dùng fixed rates; requested adaptive/chaos không được coi là effective nếu history không thể hiện. "
        "So sánh budget phải giữ solver/cohort/seed và nhìn objective; không chỉ nhìn điểm cuối một run.", "",
        "## Lỗi, DNF và độ phủ", "",
        f"{len(failures)} trial lỗi/invalid/DNF/interrupted; {sum(r['route_invalid'] for r in rows)} route-invalid. "
        "Giá trị finish còn lưu của invalid không đủ điều kiện xếp hạng. Raw CSV giữ error/violations và trial thiếu.", "",
        _markdown_table(tables["map_coverage"], [("stage_id", "Stage"), ("track_id", "Map label"), ("model_mode", "Model"),
            ("requested_count", "Yêu cầu"), ("successful_count", "Thành công"), ("route_invalid_count", "Route-invalid"),
            ("dnf_count", "DNF"), ("missing_count", "Thiếu")]), "## Diễn giải và giới hạn", ""])
    lines.extend("- " + note for note in NOTES)
    lines.extend(["- Chênh lệch full_2d nhỏ chưa chứng minh hơn nhau nếu chưa kiểm tra hội tụ timestep trên cùng plan/cấu hình. "
        "Mốc <0,16% của smoke 3 vòng không phải noise bound cho 30 vòng; kết quả .05 s cần đối chiếu .025 s hậu kiểm riêng.",
        "- Cross-cohort mean rank có thể null khi treatment không cùng phủ mọi cohort; không thay null bằng 0.",
        "- Analytical dùng hệ số profile, không hình học map; label đường đua có thể khác circuit nguồn. Xem warning và model_profile trong runs.csv."])
    lines.extend("- " + str(item["warning"]) for item in tables["warnings"][:35])
    if plots:
        lines.extend(["", "## Biểu đồ mô tả", ""])
        lines.extend(f"![{Path(path).stem}](<{Path(path).name}>)" for path in plots if str(path).endswith(".png"))
    lines.extend(["", "## Tệp chi tiết", "", "- runs.csv: từng trial, objective/race, runtime riêng, event cost, trạng thái và seed.",
        "- groups.csv: chỉ trong cohort, CI từ summary gốc; objective/risk và runtime không nhập nhằng.",
        "- comparisons.csv: delta/CI/effect/win/tie/missing/Holm với role và quantity rõ ràng.",
        "- exact_reference_join.csv: DP join theo effective configuration, signed objective gap và reference violations.",
        "- stages.csv, map_coverage.csv, campaigns.csv, warnings.csv: denominators, provenance và giới hạn."])
    return "\n".join(lines) + "\n"


def _plots(tables, destination):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as error:
        raise RuntimeError("Biểu đồ cần matplotlib; dùng --no-plots hoặc cài extra plots") from error
    artifacts = []
    stages = tables["stages"]
    if stages:
        fig, ax = plt.subplots(figsize=(11, max(3, len(stages) * .38)))
        labels = [r["campaign_id"][-6:] + "/" + r["stage_id"] for r in stages]
        successful = [r.get("successful_count") or 0 for r in stages]
        unsuccessful = [(r.get("requested_count") or 0) - s for r, s in zip(stages, successful)]
        y = range(len(stages))
        ax.barh(y, successful, label="Successful")
        ax.barh(y, unsuccessful, left=successful, label="Unsuccessful / missing", color="#d88072")
        ax.set_yticks(list(y), labels); ax.set_xlabel("Planned trials (stage membership, not unique replicates)"); ax.legend()
        fig.tight_layout()
        for suffix in ("png", "svg"):
            path = destination / ("stage_status." + suffix); fig.savefig(path, dpi=140); artifacts.append(path)
        plt.close(fig)
    tests = [t for t in tables["comparisons"] if t["scope"] != "campaign" and t["metric"] == "objective_value" and _finite(t["mean_difference"])]
    if tests:
        fig, ax = plt.subplots(figsize=(11, max(3, min(len(tests), 30) * .35)))
        selected = tests[:30]  # ponytail: fixed-size overview; all contrasts remain in CSV, never p-selected.
        for i, test in enumerate(selected):
            ci = test["difference_ci"]
            ax.plot(test["mean_difference"], i, "o", color="#32629a")
            if ci:
                ax.plot(ci, [i, i], color="#32629a")
        ax.set_yticks(list(range(len(selected))), [t["scope"] + "/" + t["cohort_id"][:6] + "/" + t["left_solver"] + " - " + t["right_solver"] for t in selected])
        ax.axvline(0, color="black", linewidth=.8); ax.set_xlabel("Paired objective delta s; left minus right (distinct cohorts, no pooling)")
        fig.tight_layout()
        for suffix in ("png", "svg"):
            path = destination / ("paired_objective." + suffix); fig.savefig(path, dpi=140); artifacts.append(path)
        plt.close(fig)
    return artifacts


def write_outputs(tables, output, *, plots=True):
    destination = Path(output).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        columns = list(dict.fromkeys(key for row in rows for key in row)) or ["no_records"]
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            portable = {}
            for key, value in row.items():
                if isinstance(value, (dict, list, tuple)):
                    value = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
                if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
                    value = "'" + value  # Prevent source/error text from becoming spreadsheet formulas.
                portable[key] = value
            writer.writerow(portable)
        (destination / f"{name}.csv").write_text(stream.getvalue(), encoding="utf-8-sig")
    artifacts = _plots(tables, destination) if plots else []
    report = destination / "analysis.md"
    report.write_text(markdown(tables, artifacts), encoding="utf-8")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Phân tích report campaign đã kết thúc; không chạy mô phỏng")
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args(argv)
    try:
        tables = analyze(load_inputs(args.inputs))
        print(write_outputs(tables, args.output, plots=not args.no_plots))
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as error:
        parser.exit(2, f"error: {error}\n")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

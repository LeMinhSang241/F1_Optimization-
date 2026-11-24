"""Statistical summaries that never invent significance on test failure."""

from collections import Counter, defaultdict
from itertools import combinations
import math
import warnings

from ..config import configuration_hash

import numpy as np
from scipy import stats


def summarize_samples(values, confidence=.95):
    if not 0 < confidence < 1:
        raise ValueError("confidence must lie strictly between 0 and 1")
    array = np.asarray(values, dtype=float)
    if array.ndim != 1 or not len(array) or not np.all(np.isfinite(array)):
        raise ValueError("samples must be a nonempty finite one-dimensional array")
    n = len(array)
    mean = float(np.mean(array))
    std = float(np.std(array, ddof=1)) if n > 1 else None
    margin = float(stats.t.ppf((1 + confidence) / 2, n - 1) * std / math.sqrt(n)) if n > 1 else None
    return {"sample_count": n, "mean": mean, "std": std,
            "median": float(np.median(array)), "best": float(np.min(array)),
            "p5": float(np.percentile(array, 5)), "p95": float(np.percentile(array, 95)),
            "confidence": confidence, "ci_method": "student_t_mean" if n > 1 else None,
            "mean_ci": [mean - margin, mean + margin] if margin is not None else None}


def compare_paired(left, right, *, alternative="two-sided", tolerance=1e-9):
    """Wilcoxon on explicitly paired observations, with auditable non-test states.

    Positive differences mean left is slower. Equal floating-point optima within
    tolerance are treated as ties rather than evidence for either optimizer.
    """
    if alternative not in ("two-sided", "greater", "less"):
        raise ValueError("invalid alternative")
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be finite and nonnegative")
    a, b = np.asarray(left, dtype=float), np.asarray(right, dtype=float)
    if a.ndim != 1 or b.ndim != 1 or len(a) != len(b):
        raise ValueError("paired samples must be one-dimensional and have equal lengths")
    if not np.all(np.isfinite(a)) or not np.all(np.isfinite(b)):
        raise ValueError("paired samples must be finite; report failures separately, do not drop them silently")
    difference = a - b
    difference[np.abs(difference) <= tolerance] = 0.0
    nonzero = difference[difference != 0]
    ranks = stats.rankdata(np.abs(nonzero)) if len(nonzero) else np.array([])
    rank_total = float(np.sum(ranks))
    effect = float(np.sum(ranks * np.sign(nonzero)) / rank_total) if rank_total else None
    result = {"method": "wilcoxon", "alternative": alternative, "pair_count": len(a),
              "nonzero_pair_count": int(np.count_nonzero(difference)),
              "mean_difference": float(np.mean(difference)) if len(a) else None,
              "median_difference": float(np.median(difference)) if len(a) else None,
              "difference_summary": summarize_samples(difference) if len(a) else None,
              "rank_biserial_correlation": effect,
              "left_faster_count": int(np.sum(difference < 0)), "right_faster_count": int(np.sum(difference > 0)),
              "tie_count": int(np.sum(difference == 0)), "tolerance": tolerance,
              "statistic": None, "p_value": None, "status": "not_tested", "reason": None,
              "warnings": []}
    if len(a) < 2:
        result["reason"] = "insufficient_pairs"
    elif not np.any(difference):
        result["reason"] = "all_differences_within_tolerance"
    else:
        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                test = stats.wilcoxon(difference, alternative=alternative, zero_method="wilcox")
            result["warnings"] = [str(item.message) for item in caught]
            if not math.isfinite(float(test.pvalue)):
                result["reason"] = "nonfinite_test_result"
            else:
                result.update(status="ok", statistic=float(test.statistic), p_value=float(test.pvalue))
        except ValueError as error:
            result["reason"] = str(error)
    return result


def holm_adjust(p_values):
    """Holm familywise correction, retaining non-test None entries in place."""
    values = list(p_values)
    tested = []
    for index, value in enumerate(values):
        if value is None:
            continue
        if isinstance(value, bool) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError("p-values must be None or finite numbers in [0,1]")
        tested.append((float(value), index))
    tested.sort()
    adjusted = [None] * len(values)
    previous = 0.0
    for rank, (value, index) in enumerate(tested):
        previous = max(previous, min(1.0, (len(tested) - rank) * value))
        adjusted[index] = previous
    return adjusted


def _metadata(row):
    scenario = row.get("scenario", row.get("manifest", {}).get("effective_scenario", {}))
    cohort = row.get("cohort_id") or configuration_hash({
        "scenario": {key: value for key, value in scenario.items() if key not in {"environment_seed", "id", "name", "replan"}},
        "track_id": row.get("track_id"), "model_profile": row.get("model_profile"),
        "model_mode": row.get("model_mode"),
    })[:24]
    treatment = row.get("treatment") or {
        "solver": row.get("solver"), "pace": row.get("pace", "balanced"),
        "racing_line": row.get("racing_line", "center"),
        "ablation": row.get("ablation_name", "baseline"),
        "optimizer": row.get("optimizer", row.get("manifest", {}).get("case", {}).get("optimizer", {})),
        "replan": row.get("replan", scenario.get("replan", False)),
    }
    treatment_id = row.get("treatment_id") or configuration_hash(treatment)[:20]
    return cohort, treatment_id, treatment


def _prepare(results, cases):
    results = list(results)
    seen = set()
    observed = {}
    for row in results:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise ValueError("each run must be an object with a unique string id")
        if row["id"] in seen:
            raise ValueError(f"duplicate run id {row['id']}")
        seen.add(row["id"])
        observed[row["id"]] = row
    expected = list(cases) if cases is not None else results
    expected_ids = [row["id"] for row in expected]
    if len(expected_ids) != len(set(expected_ids)):
        raise ValueError("cases contain duplicate ids")
    if cases is not None and set(observed) - set(expected_ids):
        raise ValueError("results contain runs outside the expected case plan")
    records = []
    for case in expected:
        row = observed.get(case["id"])
        merged = {**case, **(row or {})}
        merged["status"] = row.get("status", "missing") if row else "missing"
        records.append(merged)
    return records


def _successful(row):
    value = row.get("race_time_s")
    return (row.get("status") == "completed" and not row.get("violations") and
            isinstance(value, (int, float)) and not isinstance(value, bool) and
            math.isfinite(value) and value > 0)


def _counts(rows):
    statuses = Counter(row.get("status", "missing") for row in rows)
    successful = sum(_successful(row) for row in rows)
    bad_measurements = sum(row.get("status") == "completed" and not _successful(row) for row in rows)
    return {"requested_count": len(rows),
            "executed_count": sum(row.get("status") not in {"missing", "queued", "running", "cancelled"} for row in rows),
            "successful_count": successful,
            "failed_count": sum(statuses.get(status, 0) for status in ("failed", "invalid", "dnf", "interrupted")) + bad_measurements,
            "unsuccessful_count": len(rows) - successful,
            "not_executed_count": sum(statuses.get(status, 0) for status in ("missing", "queued", "cancelled")),
            "error_count": statuses.get("failed", 0), "invalid_count": statuses.get("invalid", 0) + bad_measurements,
            "dnf_count": statuses.get("dnf", 0), "cancelled_count": statuses.get("cancelled", 0),
            "interrupted_count": statuses.get("interrupted", 0),
            "missing_count": statuses.get("missing", 0),
            "pending_count": statuses.get("queued", 0) + statuses.get("running", 0),
            "nonfinite_or_invalid_completed_count": bad_measurements, "status_counts": dict(statuses)}


def _wilson(success, total, confidence):
    if not total:
        return None
    z = float(stats.norm.ppf((1 + confidence) / 2))
    p = success / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return [max(0.0, center - half), min(1.0, center + half)]


def _timing_summary(records, confidence):
    successful = [row for row in records if _successful(row)]
    if not successful:
        return None
    timing = summarize_samples([row["race_time_s"] for row in successful], confidence)
    first = records[0]
    scenario = first.get("scenario", first.get("manifest", {}).get("effective_scenario", {}))
    mode = first.get("model_mode", scenario.get("model_mode"))
    solver = first.get("solver")
    static = mode == "analytical" or (mode in {"track_based", "full_2d"} and scenario.get("race_mode", "ghost") == "ghost" and not scenario.get("random_sc"))
    units = defaultdict(list)
    for row in successful:
        if static:
            key = 0 if solver in {"dp", "greedy"} else row.get("optimizer_seed")
            unit = "deterministic_control" if solver in {"dp", "greedy"} else "optimizer_seed"
        elif scenario.get("race_mode") == "arena" and not scenario.get("random_sc"):
            key = row.get("environment_seed", 0) % (len(scenario.get("reference_field", [])) + 1) if scenario.get("grid_rotation", True) else 0
            unit = "unique_rotated_grid"
        else:
            environments = {item.get("environment_seed") for item in successful}
            key = row.get("environment_seed") if len(environments) > 1 else row.get("optimizer_seed")
            unit = "environment" if len(environments) > 1 else "optimizer_seed_conditional_on_environment"
        units[key].append(row["race_time_s"])
    sampling = summarize_samples([float(np.mean(values)) for values in units.values()], confidence)
    timing.update(independent_sample_count=len(units), sampling_unit=unit,
                  mean_ci=sampling["mean_ci"], ci_method="student_t_sampling_unit_mean" if sampling["mean_ci"] else None,
                  ci_center=sampling["mean"], sampling_unit_summary=sampling)
    if len(successful) != len(records):
        timing.update(mean_ci=None, ci_method=None,
                      ci_unavailable_reason="incomplete_group_conditional_success_descriptive_only")
    elif unit == "unique_rotated_grid":
        # Rotated positions are a finite design, not IID random environments.
        timing.update(mean_ci=None, ci_method=None,
                      ci_unavailable_reason="finite_deterministic_grid_design_not_iid_sampling")
    return timing


def summarize_results(results, *, cases=None, confidence=.95, tolerance=1e-9):
    """Complete planned denominators, with ranking only inside complete cohorts.

    Completion-conditioned timing is descriptive when any run is missing/failed.
    Raw seconds are never pooled across cohorts; cross-cohort summaries use only
    within-cohort ranks and relative gaps. CIs are not model-error bounds.
    """
    if not 0 < confidence < 1:
        raise ValueError("confidence must lie strictly between 0 and 1")
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be finite and nonnegative")
    rows = _prepare(results, cases)
    grouped = defaultdict(list)
    metadata = {}
    for row in rows:
        cohort, treatment_id, treatment = _metadata(row)
        grouped[cohort, treatment_id].append(row)
        metadata[cohort, treatment_id] = treatment
    groups, warnings_out = [], []
    for (cohort, treatment_id), records in sorted(grouped.items()):
        counts = _counts(records)
        values = [row["race_time_s"] for row in records if _successful(row)]
        timing = _timing_summary(records, confidence)
        runtime = [row["runtime_s"] for row in records if row.get("status") not in {"missing", "queued", "running", "cancelled"}
                   and isinstance(row.get("runtime_s"), (int, float)) and not isinstance(row["runtime_s"], bool)
                   and math.isfinite(row["runtime_s"]) and row["runtime_s"] > 0]
        evaluation = [row["evaluation_count"] for row in records if row.get("status") not in {"missing", "queued", "running", "cancelled", "interrupted"}
                      and isinstance(row.get("evaluation_count"), (int, float)) and not isinstance(row["evaluation_count"], bool)
                      and math.isfinite(row["evaluation_count"]) and row["evaluation_count"] >= 0]
        eligible = bool(values) and counts["successful_count"] == counts["requested_count"]
        group_warnings = []
        if not eligible:
            group_warnings.append("Incomplete/failed group: timing is conditional on success and ineligible for mean-time ranking.")
        environments = {row.get("environment_seed") for row in records}
        optimizers = {row.get("optimizer_seed") for row in records}
        scenario = records[0].get("scenario", records[0].get("manifest", {}).get("effective_scenario", {}))
        mode = records[0].get("model_mode", scenario.get("model_mode"))
        if mode == "analytical" and len(environments) > 1:
            group_warnings.append("Analytical environment seeds repeat a deterministic problem, not independent physical evidence.")
        if metadata[cohort, treatment_id].get("solver") in {"dp", "greedy"} and len(optimizers) > 1:
            group_warnings.append("Deterministic baseline repeated over optimizer seeds; CI is descriptive, not optimizer variation.")
        groups.append({"cohort_id": cohort, "treatment_id": treatment_id,
                       "treatment": metadata[cohort, treatment_id], **metadata[cohort, treatment_id], **counts,
                       "race_time": timing, "race_time_s": timing, "runtime": summarize_samples(runtime, confidence) if runtime else None,
                       "evaluation_count": summarize_samples(evaluation, confidence) if evaluation else None,
                       "runtime_quantity": "observed_execution_cost_not_performance_quality",
                       "success_rate": counts["successful_count"] / len(records) if records else None,
                       "success_rate_ci": _wilson(counts["successful_count"], len(records), confidence),
                       "success_ci_method": "wilson_binomial_descriptive", "confidence": confidence,
                       "unique_environment_count": len(environments), "unique_optimizer_seed_count": len(optimizers),
                       "eligible_for_ranking": eligible, "rank": None, "relative_gap_pct": None,
                       "summary_quantity": "successful_race_time_s" if eligible else "successful_only_conditional_race_time_s",
                       "warnings": group_warnings})
    cohorts = defaultdict(list)
    for group in groups:
        cohorts[group["cohort_id"]].append(group)
    for cohort_groups in cohorts.values():
        if not all(group["eligible_for_ranking"] for group in cohort_groups):
            for group in cohort_groups:
                group["eligible_for_ranking"] = False
                group["warnings"].append("Incomplete cohort: no survivor-mean ranking is published.")
            continue
        means = [group["race_time"]["mean"] for group in cohort_groups]
        ranks = [None] * len(means)
        ordered = sorted(range(len(means)), key=means.__getitem__)
        start = 0
        while start < len(ordered):
            end = start + 1
            while end < len(ordered) and means[ordered[end]] - means[ordered[start]] <= tolerance:
                end += 1
            for index in ordered[start:end]:
                ranks[index] = (start + 1 + end) / 2
            start = end
        best = min(means)
        for group, rank, mean in zip(cohort_groups, ranks, means):
            group["rank"] = float(rank)
            group["relative_gap_pct"] = (mean - best) / best * 100
    aggregation = defaultdict(list)
    for group in groups:
        aggregation[group["treatment_id"]].append(group)
    normalized = []
    all_cohorts = len(cohorts)
    for treatment_id, entries in sorted(aggregation.items()):
        eligible = [entry for entry in entries if entry["eligible_for_ranking"]]
        normalized.append({"treatment_id": treatment_id, "treatment": entries[0]["treatment"],
                           "cohort_count": len(entries), "eligible_cohort_count": len(eligible),
                           "total_cohort_count": all_cohorts,
                           "eligible_for_cross_cohort_ranking": len(eligible) == all_cohorts,
                           "mean_rank": float(np.mean([entry["rank"] for entry in eligible])) if len(eligible) == all_cohorts else None,
                           "mean_relative_gap_pct": float(np.mean([entry["relative_gap_pct"] for entry in eligible])) if len(eligible) == all_cohorts else None})
    if cases is None:
        warnings_out.append("Requested denominator inferred from observed results; supply cases=plan['cases'] for unstarted/missing runs.")
    warnings_out.append("Intervals describe declared seed samples, not independent physical/model validation.")
    return {"schema_version": 1, **_counts(rows), "confidence": confidence, "groups": groups,
            "cohort_count": len(cohorts), "cross_cohort": normalized,
            "complete": bool(rows) and all(_successful(row) for row in rows),
            "denominator_source": "persisted_plan" if cases is not None else "observed_results",
            "rank_tolerance_s": tolerance, "warnings": warnings_out}


def compare_runs(results, *, cases=None, confidence=.95, tolerance=1e-9, alternative="two-sided"):
    """Seed-matched differences, missing-pair diagnostics and Holm correction.

    Infer on environment blocks (average optimizer seeds within an environment).
    With one environment, infer on optimizer seeds conditional on that scenario.
    Incomplete expected pairs yield descriptive deltas but no p-value.
    """
    if not 0 < confidence < 1:
        raise ValueError("confidence must lie strictly between 0 and 1")
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be finite and nonnegative")
    if alternative not in {"two-sided", "greater", "less"}:
        raise ValueError("invalid alternative")
    rows = _prepare(results, cases)
    cohorts = defaultdict(lambda: defaultdict(list))
    treatments = {}
    for row in rows:
        cohort, treatment_id, treatment = _metadata(row)
        cohorts[cohort][treatment_id].append(row)
        treatments[treatment_id] = treatment
    comparisons = []
    for cohort, grouped in sorted(cohorts.items()):
        for left_id, right_id in combinations(sorted(grouped), 2):
            left, right = grouped[left_id], grouped[right_id]
            def pairing(records):
                pairs = {}
                for row in records:
                    key = (row.get("optimizer_seed"), row.get("environment_seed"))
                    if key in pairs:
                        raise ValueError("duplicate seed pair within a cohort/treatment")
                    pairs[key] = row
                return pairs
            a, b = pairing(left), pairing(right)
            expected = sorted(set(a) | set(b), key=lambda item: (str(item[1]), str(item[0])))
            valid = [key for key in expected if key in a and key in b and _successful(a[key]) and _successful(b[key])]
            missing = [{"optimizer_seed": key[0], "environment_seed": key[1],
                        "left_status": a.get(key, {}).get("status", "missing"),
                        "right_status": b.get(key, {}).get("status", "missing")}
                       for key in expected if key not in valid]
            raw_left = [a[key]["race_time_s"] for key in valid]
            raw_right = [b[key]["race_time_s"] for key in valid]
            environment_blocks = defaultdict(list)
            for key in valid:
                environment_blocks[key[1]].append(key)
            multiple_environment = len(environment_blocks) > 1
            scenario = left[0].get("scenario", left[0].get("manifest", {}).get("effective_scenario", {}))
            mode = left[0].get("model_mode", scenario.get("model_mode"))
            static_ghost = mode == "analytical" or (mode in {"track_based", "full_2d"} and scenario.get("race_mode", "ghost") == "ghost" and not scenario.get("random_sc"))
            infer_blocks = environment_blocks
            inference_unit = "environment_block_mean" if multiple_environment else "optimizer_seed_conditional_on_environment"
            if static_ghost:
                # Common deterministic schedules repeated under new seed labels are
                # not new random observations: collapse by optimizer seed instead.
                infer_blocks = defaultdict(list)
                for key in valid:
                    infer_blocks[key[0]].append(key)
                inference_unit = "optimizer_seed_mean_over_repeated_static_environments"
            elif scenario.get("race_mode") == "arena" and not scenario.get("random_sc"):
                infer_blocks = defaultdict(list)
                field_size = len(scenario.get("reference_field", [])) + 1
                for key in valid:
                    block = key[1] % field_size if scenario.get("grid_rotation", True) else 0
                    infer_blocks[block].append(key)
                inference_unit = "unique_rotated_grid_block_mean"
            if len(infer_blocks) > 1 or static_ghost or inference_unit == "unique_rotated_grid_block_mean":
                left_values = [float(np.mean([a[key]["race_time_s"] for key in keys])) for _, keys in sorted(infer_blocks.items(), key=lambda item: str(item[0]))]
                right_values = [float(np.mean([b[key]["race_time_s"] for key in keys])) for _, keys in sorted(infer_blocks.items(), key=lambda item: str(item[0]))]
            else:
                left_values, right_values = raw_left, raw_right
            if treatments[left_id].get("solver") in {"dp", "greedy"} and treatments[right_id].get("solver") in {"dp", "greedy"} and static_ghost and valid:
                left_values, right_values = [float(np.mean(raw_left))], [float(np.mean(raw_right))]
                inference_unit = "single_deterministic_control_comparison"
            comparison = compare_paired(left_values, right_values, tolerance=tolerance, alternative=alternative)
            if inference_unit == "unique_rotated_grid_block_mean":
                comparison.update(status="not_tested", reason="finite_deterministic_grid_design_not_iid_sampling", p_value=None, statistic=None)
                if comparison.get("difference_summary"):
                    comparison["difference_summary"].update(mean_ci=None, ci_method=None)
            comparison.update(cohort_id=cohort, left_treatment_id=left_id, right_treatment_id=right_id,
                              left_treatment=treatments[left_id], right_treatment=treatments[right_id],
                              requested_pair_count=len(expected), matched_successful_pair_count=len(valid),
                              missing_pair_count=len(missing), missing_pairs=missing,
                              inference_unit=inference_unit,
                              raw_pair_delta_summary=summarize_samples(np.asarray(raw_left) - np.asarray(raw_right), confidence) if valid else None,
                              adjusted_p_value=None, correction="holm", correction_family="all_tested_experiment_comparisons")
            if comparison.get("raw_pair_delta_summary"):
                comparison["raw_pair_delta_summary"].update(
                    mean_ci=None, ci_method=None,
                    ci_unavailable_reason="raw_pairs_are_descriptive_use_declared_inference_unit_summary")
            if missing:
                comparison.update(status="not_tested", reason="incomplete_or_failed_pairs", statistic=None, p_value=None)
            if comparison.get("difference_summary"):
                comparison["difference_summary"] = summarize_samples(np.asarray(left_values) - np.asarray(right_values), confidence)
                if missing or inference_unit == "unique_rotated_grid_block_mean":
                    comparison["difference_summary"].update(mean_ci=None, ci_method=None)
            comparison["warnings"].append("Positive delta means left is slower; CI quantifies seed sampling only, not physical/model uncertainty.")
            comparisons.append(comparison)
    for comparison, value in zip(comparisons, holm_adjust([item["p_value"] for item in comparisons])):
        comparison["adjusted_p_value"] = value
    return comparisons

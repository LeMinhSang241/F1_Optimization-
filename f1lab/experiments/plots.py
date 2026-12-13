"""Headless publication plots: cohort-separated data with explicit denominators.

Matplotlib is optional and imported only when a plot is requested. No plot fills
in missing telemetry or substitutes invented data. SVG/PNG are returned as bytes.
"""
from __future__ import annotations

from collections import defaultdict
import io
import math
import threading

from .statistics import summarize_results, compare_runs, _metadata

_LOCK = threading.RLock()
KINDS = ("distribution", "convergence", "paired_delta", "success", "runtime", "wear", "pit", "speed",
         "lap_time", "cumulative_delta", "heatmap", "sensitivity", "ablation", "monte_carlo_fan", "ecdf")


def _label(group):
    treatment = group.get("treatment", group)
    label = f"{treatment.get('solver', '?')} / {treatment.get('pace', 'balanced')} / {treatment.get('racing_line', 'center')}"
    if treatment.get("ablation", "baseline") != "baseline":
        label += " / " + str(treatment["ablation"])
    if treatment.get("replan"):
        label += " / replan"
    return label


def _message(axis, message):
    axis.text(.5, .5, message, ha="center", va="center", transform=axis.transAxes, wrap=True)
    axis.set_xticks([])
    axis.set_yticks([])


def _flatten(value, prefix=""):
    items = {}
    if isinstance(value, dict):
        for key, child in value.items():
            if key in {"environment_seed", "retain_frames", "id", "name"}:
                continue
            items.update(_flatten(child, f"{prefix}.{key}" if prefix else key))
    else:
        items[prefix] = value
    return items


def _sensitivity(figure, axis, summary, results, cases):
    """Plot sweep parameters as actual x values, faceting all other changes."""
    scenarios = {}
    for row in list(cases or []) + results:
        scenario = row.get("scenario", row.get("manifest", {}).get("effective_scenario", {}))
        if row.get("cohort_id") and scenario:
            scenarios[row["cohort_id"]] = _flatten(scenario)
    keys = sorted(set().union(*(value.keys() for value in scenarios.values()))) if scenarios else []
    varying = [key for key in keys if len({repr(value.get(key)) for value in scenarios.values()}) > 1]
    numeric = [key for key in varying if all(isinstance(value.get(key), (int, float)) and not isinstance(value.get(key), bool)
                                           and math.isfinite(value[key]) for value in scenarios.values())]
    if not numeric:
        _message(axis, "No numeric scenario sweep available. Sensitivity requires varying temperature_c, pit_service_s, rules or model coefficients.")
        return
    x_key = numeric[0]
    facets = defaultdict(list)
    for group in summary["groups"]:
        scenario = scenarios.get(group["cohort_id"])
        if not scenario:
            continue
        fixed = tuple((key, repr(scenario.get(key))) for key in varying if key != x_key)
        facets[group["treatment_id"], fixed].append((scenario[x_key], group))
    plotted = 0
    for (_, fixed), entries in sorted(facets.items(), key=lambda item: repr(item[0])):
        entries.sort(key=lambda item: item[0])
        if len(entries) < 2:
            continue
        label = _label(entries[0][1])
        if fixed:
            label += " | " + ", ".join(f"{key}={value}" for key, value in fixed)
        x = [value for value, _ in entries]
        y = [group["race_time"]["mean"] if group["eligible_for_ranking"] and group["race_time"] else float("nan") for _, group in entries]
        axis.plot(x, y, "o-", alpha=.8, label=label)
        plotted += 1
    axis.set_xlabel(x_key + " (actual scenario values)")
    axis.set_ylabel("Within-cohort successful mean race time (s)")
    axis.set_title("Scenario sensitivity; other parameters and treatments held fixed per line; no cross-map ranking")
    if plotted:
        axis.legend(fontsize=9)
        axis.grid(alpha=.2)
    else:
        _message(axis, "No repeated treatment with other parameters held fixed; cannot infer a sweep curve.")


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _monte_carlo_points(row, source):
    if source == "convergence":
        history = row.get("history")
        if not isinstance(history, dict):
            return []
        values = history.get("best_so_far")
        if not isinstance(values, list):
            values = history.get("best_time", [])
        if not isinstance(values, list):
            return []
        return [(index, value) for index, value in enumerate(values) if _finite(value)]
    records = row.get("lap_records")
    if not isinstance(records, list):
        return []
    points = {}
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            continue
        lap = record.get("lap")
        if not _finite(lap):
            lap = index + 1
        value = record.get("lap_time_s")
        if not _finite(value):
            value = record.get("lap_time")
        if not _finite(value) and _finite(record.get("running_time")):
            pit = record.get("pit_loss")
            traffic = record.get("traffic_loss")
            value = record["running_time"] + (pit if _finite(pit) else 0) + (traffic if _finite(traffic) else 0)
        if _finite(value):
            points[lap] = value
    return sorted(points.items())


def _fan_summary(series):
    import numpy as np

    samples = defaultdict(list)
    for points in series:
        for x, value in points:
            samples[x].append(value)
    return [(x, len(values), np.percentile(values, [5, 25, 50, 75, 95]))
            for x, values in sorted(samples.items())]


def _compact_labels(groups):
    solvers = [str(group.get("solver", "unknown")).upper() for group in groups]
    raw_qualifiers = []
    for group in groups:
        treatment = group.get("treatment", group)
        opt = treatment.get("optimizer") if isinstance(treatment.get("optimizer"), dict) else {}
        parts = []
        if opt.get("init_prior"):
            parts.append(str(opt["init_prior"]))
        ablation = treatment.get("ablation", group.get("ablation", "baseline"))
        if ablation and ablation != "baseline":
            parts.append(str(ablation))
        if treatment.get("replan"):
            parts.append("replan")
        pace = treatment.get("pace", group.get("pace", "balanced"))
        if pace and pace != "balanced":
            parts.append(str(pace))
        budget = opt.get("evaluation_budget")
        if budget is not None and any(
            (other.get("treatment", other).get("optimizer") or {}).get("evaluation_budget") != budget
            for other in groups
        ):
            parts.append(f"B={budget}")
        raw_qualifiers.append(", ".join(parts))

    bases = []
    for solver, qual in zip(solvers, raw_qualifiers):
        same_solver = sum(1 for s in solvers if s == solver)
        bases.append(f"{solver} ({qual})" if (same_solver > 1 and qual) else solver)

    labels = []
    for index, group in enumerate(groups):
        matching_ids = sorted(other["treatment_id"] for other, base in zip(groups, bases)
                              if base == bases[index])
        label = bases[index]
        if len(matching_ids) > 1:
            label += f" [{matching_ids.index(group['treatment_id']) + 1}]"
        labels.append(label)
    return labels


def _condition_label(rows, index):
    row = rows[0] if rows else {}
    scenario = row.get("scenario") or row.get("manifest", {}).get("effective_scenario", {})
    parts = [f"Condition {index + 1}"]
    track = row.get("track_id") or scenario.get("track_id")
    mode = row.get("model_mode") or scenario.get("model_mode")
    if track:
        parts.append(str(track).replace("_", " ").title())
    if mode:
        parts.append(str(mode).replace("_", " "))
    if _finite(scenario.get("total_laps")):
        parts.append(f"{scenario['total_laps']:g} laps")
    if _finite(scenario.get("temperature_c")):
        parts.append(f"{scenario['temperature_c']:g} °C")
    return " - ".join(parts)


def _monte_carlo_axes(axes, rows, groups, kind, condition):
    import numpy as np
    from matplotlib.ticker import MaxNLocator

    colors = ("#1D4ED8", "#D63A24", "#0F766E", "#D97706", "#6D28D9", "#334155")
    linestyles = ("-", "--", "-.", ":", (0, (5, 2, 1, 2)), (0, (3, 1, 1, 1)))
    labels = _compact_labels(groups)
    for axis, source in zip(axes, ("convergence", "lap")):
        plotted = False
        notes = []
        if kind == "monte_carlo_fan":
            title = "GA convergence" if source == "convergence" else "Lap progression"
        else:
            title = "Final objective - ECDF" if source == "convergence" else "Mean lap time - ECDF"
        axis.set_title(f"{title}\n{condition}")
        for index, group in enumerate(groups):
            matching = [row for row in rows if row["treatment_id"] == group["treatment_id"]]
            series = [_monte_carlo_points(row, source) for row in matching
                      if row.get("status") == "completed" and not row.get("violations")]
            series = [points for points in series if points]
            if not series:
                continue
            plotted = True
            color = colors[index % len(colors)]
            label = f"{labels[index]} (n={len(series)}/{group['requested_count']})"
            if kind == "monte_carlo_fan":
                for points in series:
                    x, values = zip(*points)
                    axis.plot(x, values, color=color, alpha=.18, linewidth=.6,
                              marker="." if len(points) == 1 else None)
                summary = _fan_summary(series)
                x = [point[0] for point in summary]
                percentiles = np.array([point[2] for point in summary]).T
                axis.fill_between(x, percentiles[0], percentiles[4], color=color, alpha=.10)
                axis.fill_between(x, percentiles[1], percentiles[3], color=color, alpha=.20)
                counts = [point[1] for point in summary]
                notes.append(f"{labels[index]}: samples/index={min(counts)}–{max(counts)}")
                axis.plot(x, percentiles[2], color=color, linewidth=1.8,
                          marker="." if len(x) == 1 else None,
                          label=label)
            else:
                outcomes = [points[-1][1] if source == "convergence"
                            else sum(value for _, value in points) / len(points) for points in series]
                values, counts = np.unique(outcomes, return_counts=True)
                probabilities = np.cumsum(counts) / len(outcomes)
                margin = max(.01, float(values[-1] - values[0]) * .04)
                p5, p50, p95 = np.percentile(outcomes, [5, 50, 95])
                notes.append(f"{labels[index]} - p5/p50/p95: {p5:.3f} / {p50:.3f} / {p95:.3f}")
                axis.step([values[0] - margin, *values, values[-1] + margin],
                          [0, *probabilities, 1], where="post", color=color,
                          linestyle=linestyles[index % len(linestyles)],
                          linewidth=2.2 if index == 0 else 1.8, alpha=.92,
                          label=label)
                for value in (p5, p50, p95):
                    axis.axvline(value, color=color, alpha=.4, linestyle="--", linewidth=.7)
        if kind == "monte_carlo_fan":
            axis.set_xlabel("Generation (0-based)" if source == "convergence" else "Lap")
            axis.set_ylabel("Best objective (s)" if source == "convergence" else "Lap time (s)")
            notes.insert(0, "Median - IQR p25–p75 - p5–p95; available samples at each index.")
            axis.yaxis.set_major_locator(MaxNLocator(nbins=5))
        else:
            axis.set_xlabel("Final objective (s)" if source == "convergence" else "Mean lap time (s)")
            axis.set_ylabel("Cumulative probability")
            axis.set_ylim(0, 1.03)
        axis.ticklabel_format(axis="both", style="plain", useOffset=False)
        axis.xaxis.set_major_locator(MaxNLocator(nbins=5, integer=kind == "monte_carlo_fan"))
        axis.grid(axis="y", alpha=.2)
        axis.tick_params(labelsize=11, labelcolor="#334155")
        if plotted:
            axis.legend(fontsize=9, loc="best")
            axis.text(0, -.25, "\n".join(notes), transform=axis.transAxes, fontsize=8.5, va="top")
        else:
            _message(axis, "No completed runs with finite recorded series; missing telemetry is not synthesized.")


def render_plot(results, kind="distribution", format="svg", *, cases=None):
    if kind not in KINDS:
        raise ValueError(f"unknown plot kind {kind!r}; choose from {KINDS}")
    if format not in {"svg", "png"}:
        raise ValueError("plot format must be svg or png")
    try:
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        import numpy as np
    except ImportError as error:
        raise RuntimeError("Plot export requires optional dependency matplotlib") from error
    results = list(results)
    if len(results) > 10000:
        raise ValueError("plot input exceeds10000 runs; select a smaller experiment")
    normalized = []
    for row in results:
        cohort, treatment_id, _ = _metadata(row)
        normalized.append({**row, "cohort_id": cohort, "treatment_id": treatment_id})
    results = normalized
    summary = summarize_results(results, cases=cases)
    comparisons = compare_runs(results, cases=cases) if kind == "paired_delta" else []
    cohorts = defaultdict(list)
    for group in summary["groups"]:
        cohorts[group["cohort_id"]].append(group)
    cohort_ids = sorted(cohorts)
    if len(cohort_ids) > 40:
        raise ValueError("plot exceeds40 comparable cohort panels; filter or split the experiment before exporting")
    with _LOCK:
        monte_carlo = kind in {"monte_carlo_fan", "ecdf"}
        panels_per_cohort = 2 if monte_carlo else 1
        panels = 1 if kind == "sensitivity" else max(1, len(cohort_ids)) * panels_per_cohort
        figure = Figure(figsize=(11, min(80, 3.7 * panels)), constrained_layout=True)
        FigureCanvasAgg(figure)
        axes = figure.subplots(panels, 1, squeeze=False).ravel()
        if not cohort_ids:
            for axis in axes:
                _message(axis, "No planned runs to plot")
        if kind == "sensitivity":
            _sensitivity(figure, axes[0], summary, results, cases)
        for panel_index, cohort in enumerate(cohort_ids if kind != "sensitivity" else []):
            axis = axes[panel_index * panels_per_cohort]
            groups = cohorts[cohort]
            rows = [row for row in results if row.get("cohort_id") == cohort]
            if monte_carlo:
                cohort_axes = axes[panel_index * 2:panel_index * 2 + 2]
                _monte_carlo_axes(cohort_axes, rows, groups, kind, _condition_label(rows, panel_index))
                continue
            by_treatment = defaultdict(list)
            for row in rows:
                by_treatment[row.get("treatment_id")].append(row)
            labels = [_label(group) for group in groups]
            axis.set_title(f"{kind.replace('_', ' ').title()} - cohort {cohort[:10]} - requested n={sum(group['requested_count'] for group in groups)}")
            if kind in {"distribution", "ablation", "runtime"}:
                key = "runtime_s" if kind == "runtime" else "race_time_s"
                any_data = False
                for index, group in enumerate(groups):
                    values = [row[key] for row in by_treatment[group["treatment_id"]]
                              if isinstance(row.get(key), (int, float)) and math.isfinite(row[key]) and
                              (kind == "runtime" or row.get("status") == "completed" and not row.get("violations"))]
                    if values:
                        any_data = True
                        axis.scatter([index] * len(values), values, alpha=.65, s=20)
                        average = float(np.mean(values))
                        interval = (group["runtime"] if kind == "runtime" else group["race_time"]) or {}
                        ci = interval.get("mean_ci")
                        center = interval.get("ci_center", average)
                        if ci:
                            axis.plot([index, index], ci, color="#152b49", linewidth=1.4)
                            axis.plot([index], [center], marker="D", color="#152b49", markersize=5)
                        else:
                            axis.plot([index], [average], marker="D", color="#152b49", markersize=5)
                    axis.annotate(f"{group['successful_count']}/{group['requested_count']} completed",
                                  (index, .02), xycoords=("data", "axes fraction"), ha="center", fontsize=10,
                                  rotation=15)
                axis.set_xticks(range(len(groups)), labels, rotation=20, ha="right")
                axis.set_ylabel("Runtime (s), all recorded statuses" if kind == "runtime" else "Race time (s), successful only; mean ± Student-t CI")
                if not any_data:
                    _message(axis, "No finite successful timings recorded")
            elif kind == "success":
                x = list(range(len(groups)))
                rates = [group["success_rate"] for group in groups]
                lower = [rate - group["success_rate_ci"][0] for rate, group in zip(rates, groups)]
                upper = [group["success_rate_ci"][1] - rate for rate, group in zip(rates, groups)]
                axis.bar(x, rates, color="#398a72", alpha=.8)
                axis.errorbar(x, rates, yerr=[lower, upper], fmt="none", capsize=4, color="#152b49")
                axis.set_xticks(x, [f"{label}\n{group['successful_count']}/{group['requested_count']}" for label, group in zip(labels, groups)], rotation=15, ha="right")
                axis.set_ylim(0, 1.1)
                axis.set_ylabel("Successful / requested (Wilson descriptive CI)")
            elif kind == "convergence":
                plotted = 0
                for row in rows:
                    history = row.get("history", {})
                    values = history.get("best_so_far", history.get("best_time", []))
                    if values:
                        evaluations = history.get("evaluations", list(range(1, len(values) + 1)))
                        axis.plot(evaluations[:len(values)], values, alpha=.65,
                                  label=f"{row.get('solver')} / {row.get('ablation_name', 'baseline')} / seed {row.get('optimizer_seed')}")
                        plotted += 1
                axis.set_xlabel("Cumulative strategy evaluations")
                axis.set_ylabel("Surrogate/analytical objective (s); not physical finish time")
                if plotted:
                    axis.legend(fontsize=9)
                else:
                    _message(axis, "No optimizer history in these runs (e.g. deterministic baselines)")
            elif kind == "paired_delta":
                comparisons_here = [item for item in comparisons if item["cohort_id"] == cohort]
                plotted = []
                for item in comparisons_here:
                    delta = item.get("difference_summary")
                    if not delta:
                        continue
                    index = len(plotted)
                    ci = delta["mean_ci"]
                    axis.errorbar(index, delta["mean"], yerr=[[delta["mean"] - ci[0]], [ci[1] - delta["mean"]]] if ci else None,
                                  fmt="o", capsize=4, color="#bc684a")
                    plotted.append(f"{_label(item['left_treatment'])}\n− {_label(item['right_treatment'])}\n{item['matched_successful_pair_count']}/{item['requested_pair_count']} matched; {item['status']}")
                axis.axhline(0, color="#333333", linewidth=.8)
                axis.set_ylabel("Paired left − right (s), mean ± conditional CI")
                axis.set_xticks(range(len(plotted)), plotted, rotation=15, ha="right")
                if not plotted:
                    _message(axis, "No finite matched pairs; no effect or p-value invented")
            elif kind in {"lap_time", "cumulative_delta"}:
                def series(row):
                    records = row.get("lap_records", [])
                    output = []
                    total = 0.0
                    for record in sorted(records, key=lambda item: item.get("lap", 0)):
                        lap = record.get("lap")
                        value = record.get("lap_time_s", record.get("running_time"))
                        if not isinstance(lap, (int, float)) or not isinstance(value, (int, float)) or not math.isfinite(value):
                            continue
                        total += value + record.get("pit_loss", 0) + record.get("traffic_loss", 0)
                        elapsed = record.get("elapsed_time", record.get("time_s", total))
                        output.append((lap, value, elapsed))
                    return output
                baseline = {}
                plotted = 0
                for row in sorted(rows, key=lambda item: (str(item.get("solver")), item.get("id", ""))):
                    key = (row.get("optimizer_seed"), row.get("environment_seed"))
                    points = series(row)
                    if not points:
                        continue
                    label = f"{row.get('solver')} seed {row.get('optimizer_seed')} env {row.get('environment_seed')}"
                    if kind == "lap_time":
                        axis.plot([point[0] for point in points], [point[1] for point in points], label=label, alpha=.75)
                    else:
                        if key not in baseline:
                            baseline[key] = (row.get("solver"), {point[0]: point[2] for point in points})
                            continue
                        base_name, times = baseline[key]
                        matched = [point for point in points if point[0] in times]
                        axis.plot([point[0] for point in matched], [point[2] - times[point[0]] for point in matched],
                                  label=label + f" − {base_name} (same seeds)", alpha=.75)
                    plotted += 1
                axis.set_xlabel("Completed race lap")
                axis.set_ylabel("Lap duration (s)" if kind == "lap_time" else "Paired cumulative elapsed delta (s)")
                if kind == "cumulative_delta":
                    axis.axhline(0, color="#333333", linewidth=.8)
                if plotted:
                    axis.legend(fontsize=9)
                else:
                    _message(axis, "No completed lap records/matched seed baseline; cumulative timing is never synthesized.")
            elif kind in {"wear", "pit", "speed"}:
                plotted = 0
                for row in rows:
                    if kind == "pit":
                        stints = row.get("stint_records", [])
                        for stint in stints[:-1]:
                            lap = stint.get("end_lap")
                            if isinstance(lap, (int, float)):
                                axis.scatter(lap, plotted, marker="v", s=45)
                        if stints:
                            axis.text(0, plotted, f"{row.get('solver')} seed {row.get('optimizer_seed')}", fontsize=9)
                            plotted += 1
                    else:
                        frames = row.get("replay", {}).get("frames", []) if isinstance(row.get("replay"), dict) else []
                        candidate = row.get("candidate_id", row.get("id"))
                        telemetry = [(frame["time_s"], car) for frame in frames for car in frame.get("cars", []) if car.get("id") == candidate]
                        field = "wear" if kind == "wear" else "speed_mps"
                        points = [(timestamp, car[field]) for timestamp, car in telemetry if isinstance(car.get(field), (int, float)) and math.isfinite(car[field])]
                        if points:
                            axis.plot([point[0] for point in points], [point[1] for point in points],
                                      label=f"{row.get('solver')} seed {row.get('optimizer_seed')}", alpha=.8)
                            plotted += 1
                axis.set_xlabel("Race lap" if kind == "pit" else "Simulation time (s)")
                axis.set_ylabel({"pit": "Run (pit boundary markers)", "speed": "Speed (m/s)", "wear": "Modelled tyre wear (fraction)"}[kind])
                if not plotted:
                    _message(axis, "No recorded telemetry for this plot. Select replay_policy all/top/selected; telemetry is never synthesized.")
                elif kind != "pit":
                    axis.legend(fontsize=9)
            else:  # solver × pace; remaining treatment settings are explicit facets.
                import json
                solvers = sorted({group["solver"] for group in groups})
                facets = sorted({(group["pace"], group["racing_line"], str(group.get("ablation", "baseline")),
                                 bool(group.get("replan", False)), json.dumps(group.get("optimizer", {}), sort_keys=True)) for group in groups})
                matrix = np.full((len(solvers), len(facets)), np.nan)
                for group in groups:
                    facet = (group["pace"], group["racing_line"], str(group.get("ablation", "baseline")),
                             bool(group.get("replan", False)), json.dumps(group.get("optimizer", {}), sort_keys=True))
                    if group["eligible_for_ranking"]:
                        matrix[solvers.index(group["solver"]), facets.index(facet)] = group["race_time"]["mean"]
                image = axis.imshow(matrix, aspect="auto", cmap="viridis")
                figure.colorbar(image, ax=axis, label="Within-cohort valid mean race time (s); incomplete cells blank")
                axis.set_yticks(range(len(solvers)), solvers)
                axis.set_xticks(range(len(facets)), [f"{pace}/{line}/{ablation}/replan={replan}\n{settings}" for pace, line, ablation, replan, settings in facets], rotation=20, ha="right", fontsize=9)
            axis.grid(axis="y", alpha=.2)
        figure.suptitle("F1 Optimization Lab - descriptive seed uncertainty, not physical validation", fontsize=12)
        stream = io.BytesIO()
        metadata = {"Creator": "F1 Optimization Lab"} if format == "svg" else {"Software": "F1 Optimization Lab"}
        if monte_carlo:
            descriptions = []
            for cohort in cohort_ids:
                groups_here = cohorts[cohort]
                for label, group in zip(_compact_labels(groups_here), groups_here):
                    descriptions.append(f"{cohort}: {label} = {group.get('treatment', group)}")
            metadata["Description"] = "\n".join(descriptions)
        figure.savefig(stream, format=format, dpi=300 if monte_carlo else 150,
                       metadata=metadata)
        return stream.getvalue()


def plot_experiment(store, experiment_id, kind="distribution", format="svg"):
    experiment = store.get_experiment(experiment_id)
    payload = render_plot(store.list_runs(experiment_id), kind, format, cases=experiment["plan"]["cases"])
    return store.save_artifact(experiment_id, f"plot-{kind}.{format}", payload)


__all__ = ["render_plot", "plot_experiment", "KINDS"]

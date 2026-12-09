"""Paper-sized descriptive figures from analyzed CSV evidence; never runs solvers.

Usage: python scripts/plot_mass_report.py ANALYSIS_DIR --output FIGURE_DIR
Exact-reference panels preserve profile/temperature/pit cells. No p-values or
confidence intervals are computed here; all plotted rows remain in companion CSV.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics


def _rows(directory, name):
    with (directory / (name + ".csv")).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _float(row, key):
    value = row.get(key)
    if value in {None, ""}:
        return None
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"Non-finite {key}")
    return value


def _success(row):
    return row.get("status") == "completed" and row.get("is_successful") == "True"


def load_evidence(directory):
    directory = Path(directory).resolve()
    runs = _rows(directory, "runs")
    if len({(row["campaign_id"], row["run_id"]) for row in runs}) != len(runs):
        raise ValueError("Duplicate campaign/run evidence")
    exact = _rows(directory, "exact_reference_join")
    index = {(row["campaign_id"], row["run_id"]): row for row in runs}
    joined = []
    for row in exact:
        key = (row["campaign_id"], row["run_id"])
        if key not in index:
            raise ValueError("Exact gap references an absent run")
        if row.get("reference_status") == "negative_reference_violation":
            raise ValueError("Negative exact-reference violation must be investigated, not graphed as a success")
        if row.get("eligible_for_gap_interpretation") == "True" and _success(index[key]):
            joined.append({**index[key], **row})
    return runs, joined


def budget_pairs(runs, lower, upper):
    indexed = {}
    for row in runs:
        if "distance_budget_response" not in json.loads(row.get("stage_ids") or "[]"):
            continue
        optimizer = json.loads(row.get("optimizer_configuration") or "{}")
        budget = optimizer.get("evaluation_budget")
        key = (row["campaign_id"], row["cohort_id"], row["solver"], row["optimizer_seed"], row["environment_seed"], budget)
        if key in indexed:
            raise ValueError("Duplicate paired budget sample")
        indexed[key] = row
    pairs = []
    for key, row in indexed.items():
        if key[-1] != lower:
            continue
        other = indexed.get((*key[:-1], upper))
        if other is None or not _success(row) or not _success(other):
            continue
        delta = _float(other, "objective_value") - _float(row, "objective_value")
        pairs.append({"campaign_id": row["campaign_id"], "cohort_id": row["cohort_id"], "solver": row["solver"],
                      "track_id": row["track_id"], "optimizer_seed": row["optimizer_seed"],
                      "environment_seed": row["environment_seed"], "lower_budget": lower, "upper_budget": upper,
                      "delta_s": delta, "outcome": "improved" if delta < -1e-8 else "worse" if delta > 1e-8 else "tie"})
    return pairs


def _csv(path, rows):
    keys = list(dict.fromkeys(key for row in rows for key in row)) or ["no_records"]
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def render(directory, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    directory, output = Path(directory).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    runs, exact = load_evidence(directory)
    artifacts = []
    caption_notes = []

    def save(figure, name):
        for suffix in ("svg", "png"):
            path = output / f"{name}.{suffix}"
            figure.savefig(path, dpi=160, bbox_inches="tight")
            artifacts.append(path.name)
        plt.close(figure)

    # One panel is one exact evaluator condition; never average raw race seconds
    # across profiles, temperature or pit costs in a primary figure.
    budget_rows = [row for row in exact if "distance_budget_response" in json.loads(row["stage_ids"])]
    by_profile = defaultdict(list)
    for row in budget_rows:
        by_profile[row["model_profile"]].append(row)
    panel_data = []
    for profile, selected in sorted(by_profile.items()):
        temperatures = sorted({_float(row, "temperature_c") for row in selected})
        pits = sorted({_float(row, "pit_loss_s") for row in selected})
        fig, axes = plt.subplots(len(temperatures), len(pits), figsize=(3.5 * len(pits), 2.8 * len(temperatures)), squeeze=False, constrained_layout=True)
        for i, temperature in enumerate(temperatures):
            for j, pit in enumerate(pits):
                ax = axes[i, j]
                cell = [row for row in selected if _float(row, "temperature_c") == temperature and _float(row, "pit_loss_s") == pit]
                for solver, color in (("daga", "#24648a"), ("sga", "#b05a32")):
                    groups = defaultdict(list)
                    for row in cell:
                        if row["solver"] == solver:
                            groups[json.loads(row["optimizer_configuration"])["evaluation_budget"]].append(_float(row, "signed_reference_gap_s"))
                    budgets = sorted(groups)
                    medians = [statistics.median(groups[budget]) for budget in budgets]
                    means = [statistics.mean(groups[budget]) for budget in budgets]
                    ax.plot(budgets, medians, "o-", color=color, label=solver.upper() + " median")
                    ax.plot(budgets, means, ":", color=color, alpha=.7, label=solver.upper() + " mean")
                    for budget in budgets:
                        values = groups[budget]
                        panel_data.append({"profile": profile, "temperature_c": temperature, "pit_loss_s": pit,
                                           "solver": solver, "budget": budget, "n": len(values),
                                           "median_gap_s": statistics.median(values), "mean_gap_s": statistics.mean(values),
                                           "exact_hit_count": sum(abs(value) <= 1e-8 for value in values), "max_gap_s": max(values)})
                ax.axhline(0, color="#555555", linewidth=.7)
                ax.set_xscale("log")
                ax.set_xticks(sorted({json.loads(row["optimizer_configuration"])["evaluation_budget"] for row in cell}))
                ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
                ax.set_title(f"{temperature:g} C | pit {pit:g} s")
                ax.set_xlabel("Strategy-evaluation budget")
                ax.set_ylabel("Exact objective gap (s)")
                ax.grid(alpha=.2)
        axes[0, 0].legend(fontsize=7)
        fig.suptitle(profile + " | hard-cliff analytical subset | n=20 seeds per budget/solver/cell")
        save(fig, "exact_gap_budget_" + profile)
    _csv(output / "exact_gap_cells.csv", panel_data)
    caption_notes.append("Exact-gap panels: complete evaluator cells remain separate; dashed/dotted summaries are descriptive seed distributions, not cross-scenario inference. Missing/nonmatched/invalid exact evidence is excluded and remains in original counts.")

    pair_rows = [row for lower, upper in ((100, 400), (400, 1200)) for row in budget_pairs(runs, lower, upper)]
    if pair_rows:
        fig, axes = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
        for axis, solver in zip(axes, ("daga", "sga")):
            labels, counts = [], []
            for lower, upper in ((100, 400), (400, 1200)):
                values = [row for row in pair_rows if row["solver"] == solver and row["lower_budget"] == lower]
                labels.append(f"{lower} to {upper}\nn={len(values)} declared pairs")
                counts.append(Counter(row["outcome"] for row in values))
            bottom = np.zeros(len(labels))
            for outcome, color in (("improved", "#3b8c6e"), ("tie", "#b9bec5"), ("worse", "#bd6b56")):
                heights = [count[outcome] for count in counts]
                axis.bar(range(len(labels)), heights, bottom=bottom, color=color, label=outcome)
                for x, height, y in zip(range(len(labels)), heights, bottom):
                    if height:
                        axis.text(x, y + height / 2, str(height), ha="center", va="center", fontsize=9)
                bottom += heights
            axis.set_xticks(range(len(labels)), labels)
            axis.set_ylabel("Matched scenario/seed pairs (not IID maps)")
            axis.set_title(solver.upper())
        axes[0].legend(fontsize=8)
        fig.suptitle("Budget response | same scenario and seed; larger G changes DAGA schedule")
        save(fig, "budget_pair_outcomes")
        _csv(output / "budget_pair_outcomes.csv", pair_rows)
        caption_notes.append("Budget counts are finite design summaries over all18declared scenarios and20seeds; not pooled raw race-time means. DAGA cross-budget trajectories are not nested because the adaptive cooling schedule depends on total generations.")

    ablation_rows = [row for row in runs if "distance_component_ablation" in json.loads(row["stage_ids"]) and _success(row)]
    if ablation_rows:
        base = {(row["campaign_id"], row["cohort_id"], row["optimizer_seed"], row["environment_seed"]): row for row in ablation_rows if row["ablation"] == "baseline"}
        profiles = sorted({row["model_profile"] for row in ablation_rows})
        names = sorted({row["ablation"] for row in ablation_rows} - {"baseline"})
        fig, axes = plt.subplots(1, len(profiles), figsize=(5 * len(profiles), 4), squeeze=False, constrained_layout=True)
        deltas = []
        for axis, profile in zip(axes.ravel(), profiles):
            for i, name in enumerate(names):
                values = []
                for row in ablation_rows:
                    if row["model_profile"] == profile and row["ablation"] == name:
                        key = (row["campaign_id"], row["cohort_id"], row["optimizer_seed"], row["environment_seed"])
                        reference = base.get(key)
                        if reference:
                            delta = _float(row, "objective_value") - _float(reference, "objective_value")
                            values.append(delta)
                            deltas.append({"profile": profile, "ablation": name, "optimizer_seed": row["optimizer_seed"], "delta_s": delta})
                if values:
                    axis.scatter([i] * len(values), values, color="#54748c", s=17, alpha=.45)
                    axis.plot(i, statistics.mean(values), "D", color="#a44d35")
                    axis.plot(i, statistics.median(values), "_", color="#222222", markersize=13)
            axis.axhline(0, color="#555555", linewidth=.8)
            axis.set_xticks(range(len(names)), names, rotation=20, ha="right")
            axis.set_ylabel("Paired ablation minus baseline objective (s)")
            axis.set_title(profile + " | 42 C, pit 23 s | n=30")
            axis.grid(alpha=.2)
        fig.suptitle("Long-race component ablations | dots=paired seeds, diamond=mean, dash=median")
        save(fig, "ablation_paired_deltas")
        _csv(output / "ablation_paired_deltas.csv", deltas)
        caption_notes.append("Ablation dots retain paired seed deltas within each profile. No CI or p-value is recomputed; consult the analyzed cohort comparison CSV and declared multiplicity family.")

    sensitivity = [row for row in runs if "long_track_pace_sensitivity" in json.loads(row["stage_ids"]) and _success(row)]
    heat_rows = []
    for track in sorted({row["track_id"] for row in sensitivity}):
        for pace in sorted({row["pace"] for row in sensitivity if row["track_id"] == track}):
            cell_rows = [row for row in sensitivity if row["track_id"] == track and row["pace"] == pace]
            temperatures = sorted({_float(row, "temperature_c") for row in cell_rows})
            pits = sorted({_float(row, "pit_loss_s") for row in cell_rows})
            grouped = defaultdict(dict)
            for row in cell_rows:
                key = (_float(row, "temperature_c"), _float(row, "pit_loss_s"), row["optimizer_seed"], row["environment_seed"])
                if row["solver"] in grouped[key]:
                    raise ValueError("Duplicate sensitivity cell/seed/solver")
                grouped[key][row["solver"]] = row
            matrix = np.full((len(temperatures), len(pits)), np.nan)
            for i, temperature in enumerate(temperatures):
                for j, pit in enumerate(pits):
                    pairs = [value for key, value in grouped.items() if key[:2] == (temperature, pit) and "daga" in value and "sga" in value]
                    if pairs:
                        values = [_float(value["daga"], "objective_value") - _float(value["sga"], "objective_value") for value in pairs]
                        matrix[i, j] = statistics.mean(values)
                        heat_rows.append({"track_id": track, "pace": pace, "temperature_c": temperature, "pit_loss_s": pit,
                                          "paired_count": len(values), "mean_daga_minus_sga_s": statistics.mean(values),
                                          "median_daga_minus_sga_s": statistics.median(values)})
            fig, axis = plt.subplots(figsize=(4.8, 4), constrained_layout=True)
            limit = max(.001, float(np.nanmax(np.abs(matrix)))) if np.any(np.isfinite(matrix)) else 1.
            image = axis.imshow(matrix, cmap="coolwarm", vmin=-limit, vmax=limit, aspect="auto")
            for i in range(len(temperatures)):
                for j in range(len(pits)):
                    if math.isfinite(matrix[i, j]):
                        axis.text(j, i, f"{matrix[i,j]:+.3f}", ha="center", va="center", color="#111111")
            axis.set_xticks(range(len(pits)), [f"{v:g}" for v in pits]); axis.set_xlabel("Scalar pit loss (s)")
            axis.set_yticks(range(len(temperatures)), [f"{v:g}" for v in temperatures]); axis.set_ylabel("Track temperature (C)")
            axis.set_title(f"{track} | {pace} | 30-lap surrogate\nPaired DAGA minus SGA, n=10 per cell")
            fig.colorbar(image, ax=axis, label="Mean paired objective delta (s); descriptive")
            save(fig, f"sensitivity_{track}_{pace}")
    _csv(output / "sensitivity_cells.csv", heat_rows)
    if heat_rows:
        caption_notes.append("Sensitivity heatmaps retain map, pace, temperature and pit cells; colors show paired optimizer deltas only within each cell. Do not compare raw finish times or infer a global winner from panel colors.")

    files = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (directory / "runs.csv", directory / "exact_reference_join.csv")}
    manifest = {"schema_version": 1, "source_tables_sha256": files, "artifacts": artifacts,
                "scope": "descriptive figures from existing analyzed CSV; no new solver/simulation/inference",
                "caption_notes": caption_notes}
    (output / "figure_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (output / "captions.md").write_text("# Figure scope and captions\n\n" + "\n\n".join(caption_notes) + "\n")
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        manifest = render(args.analysis, args.output)
    except (ValueError, KeyError, OSError) as error:
        parser.exit(2, f"error: {error}\n")
    print(json.dumps({"figures": len(manifest["artifacts"]), "output": str(args.output.resolve())}))


if __name__ == "__main__":
    main()

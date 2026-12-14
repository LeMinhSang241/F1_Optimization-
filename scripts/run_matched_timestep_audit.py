"""Matched same-plan multi-timestep discretization audit (dt = 0.05 / 0.025 / 0.0125 s).

Evaluates the exact frozen strategy produced by BOTH competitors (e.g. DAGA-v2 and SGA)
across paired tracks, temperatures, and paces without re-optimizing, quantifying both
numerical convergence (Richardson extrapolation) and pairwise winner-margin stability.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import sys
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _dt_key(dt: float) -> str:
    return f"{float(dt):.4g}"


def select_matched_pairs(
    report: Dict[str, Any],
    *,
    solvers: Sequence[str] = ("daga_v2", "sga"),
    tracks: Sequence[str] = ("monza", "silverstone", "bahrain"),
    paces: Sequence[str] = ("balanced", "push"),
    total_laps: int = 30,
    pit_service_s: float = 2.5,
    all_seeds: bool = False,
) -> List[Dict[str, Any]]:
    """Select completed no-event full_2d runs where every requested solver is present on the same cell."""
    if len(solvers) != 2:
        raise ValueError("select_matched_pairs expects exactly 2 competitor solvers")
    solver_set = set(solvers)
    track_set = set(tracks)
    pace_set = set(paces)

    buckets: Dict[Tuple[str, str, Any, Any], Dict[str, Dict[str, Any]]] = defaultdict(dict)
    for row in report.get("runs", []):
        manifest = row.get("manifest", {})
        scenario = manifest.get("effective_scenario", {})
        if (
            row.get("status") != "completed"
            or row.get("model_mode") != "full_2d"
            or scenario.get("total_laps") != total_laps
            or scenario.get("race_mode", "ghost") != "ghost"
            or scenario.get("events")
            or scenario.get("random_sc")
            or row.get("solver") not in solver_set
            or row.get("track_id") not in track_set
            or row.get("pace") not in pace_set
        ):
            continue
        if pit_service_s is not None and scenario.get("pit_service_s") != pit_service_s:
            continue
        key = (
            row["track_id"],
            row["pace"],
            scenario.get("temperature_c"),
            row.get("optimizer_seed"),
        )
        buckets[key].setdefault(row["solver"], row)

    selected: List[Dict[str, Any]] = []
    seen_conditions = set()
    for key in sorted(buckets, key=lambda k: (str(k[0]), str(k[1]), float(k[2] or 0.0), int(k[3] or 0))):
        by_solver = buckets[key]
        if not solver_set.issubset(by_solver):
            continue
        cond_key = key[:3]
        if not all_seeds and cond_key in seen_conditions:
            continue
        seen_conditions.add(cond_key)
        for solver in solvers:
            selected.append(by_solver[solver])
    return selected


def audit_strategy_timesteps(
    row: Dict[str, Any],
    timesteps: Sequence[float] = (0.05, 0.025, 0.0125),
) -> Dict[str, Any]:
    """Rerun a frozen recorded strategy across ``timesteps`` on RaceEngine."""
    from f1lab.simulation.engine import RaceEngine

    sorted_dts = sorted((float(dt) for dt in timesteps), reverse=True)
    if len(sorted_dts) < 2:
        raise ValueError("audit_strategy_timesteps requires at least 2 distinct timesteps")

    config = deepcopy(row["manifest"]["simulation_configuration"])
    base_scenario = config["scenario"]
    cars = config["cars"]
    target_id = row.get("candidate_id") or cars[0]["id"]

    runs: Dict[str, Dict[str, Any]] = {}
    for dt in sorted_dts:
        key = _dt_key(dt)
        scenario = deepcopy(base_scenario)
        scenario["timestep_s"] = dt
        scenario["sample_interval_s"] = max(dt, float(scenario.get("sample_interval_s", 2.0)))
        scenario["retain_frames"] = False
        try:
            result = RaceEngine(scenario).run(deepcopy(cars))
            candidate = next(car for car in result["leaderboard"] if car["id"] == target_id)
            runs[key] = {
                "timestep_s": dt,
                "status": candidate["status"],
                "race_time_s": candidate["race_time_s"],
                "strategy": candidate["strategy"],
                "diagnostics": result["diagnostics"],
            }
        except Exception as exc:
            runs[key] = {
                "timestep_s": dt,
                "status": "failed",
                "race_time_s": None,
                "error": f"{type(exc).__name__}: {exc}",
            }

    t_coarse = runs[_dt_key(sorted_dts[0])].get("race_time_s")
    t_mid = runs[_dt_key(sorted_dts[1])].get("race_time_s") if len(sorted_dts) >= 2 else None
    t_fine = runs[_dt_key(sorted_dts[-1])].get("race_time_s")

    delta_05_025 = None
    delta_025_0125 = None
    if t_coarse is not None and t_mid is not None:
        delta_05_025 = float(t_mid - t_coarse)
    if len(sorted_dts) >= 3 and t_mid is not None and t_fine is not None:
        delta_025_0125 = float(t_fine - t_mid)
    elif len(sorted_dts) == 2 and t_coarse is not None and t_fine is not None:
        delta_025_0125 = float(t_fine - t_coarse)

    conv_ratio: Optional[float] = None
    if delta_05_025 is not None and delta_025_0125 is not None and abs(delta_025_0125) > 1e-12:
        conv_ratio = float(abs(delta_05_025) / abs(delta_025_0125))

    richardson: Optional[float] = None
    if len(sorted_dts) >= 2 and t_fine is not None and runs[_dt_key(sorted_dts[-2])].get("race_time_s") is not None:
        dt_prev = sorted_dts[-2]
        dt_last = sorted_dts[-1]
        t_prev = float(runs[_dt_key(dt_prev)]["race_time_s"])
        r = dt_prev / dt_last
        if r > 1.0:
            # First-order forward/semi-implicit Euler Richardson extrapolation: (r * T(h/r) - T(h)) / (r - 1)
            richardson = float((r * t_fine - t_prev) / (r - 1.0))

    return {
        "run_id": row["id"],
        "solver": row.get("solver"),
        "track_id": row.get("track_id"),
        "pace": row.get("pace"),
        "temperature_c": base_scenario.get("temperature_c"),
        "optimizer_seed": row.get("optimizer_seed"),
        "original_timestep_s": base_scenario.get("timestep_s"),
        "original_race_time_s": row.get("race_time_s"),
        "strategy": row.get("strategy"),
        "runs": runs,
        "delta_05_025_s": delta_05_025,
        "delta_025_0125_s": delta_025_0125,
        "convergence_ratio": conv_ratio,
        "richardson_extrapolated_s": richardson,
        "note": "Same frozen strategy rerun across timesteps; numerical discretization audit only.",
    }


def _audit_worker(args: Tuple[Dict[str, Any], Tuple[float, ...]]) -> Dict[str, Any]:
    row, timesteps = args
    return audit_strategy_timesteps(row, timesteps)


def summarize_matched_audit(
    row_results: Sequence[Dict[str, Any]],
    *,
    solvers: Sequence[str] = ("daga_v2", "sga"),
    timesteps: Sequence[float] = (0.05, 0.025, 0.0125),
) -> Dict[str, Any]:
    """Compute paired competitor margin drift and sign consistency across all timesteps."""
    if len(solvers) != 2:
        raise ValueError("summarize_matched_audit expects exactly 2 competitor solvers")
    solver_a, solver_b = solvers
    sorted_dts = sorted((float(dt) for dt in timesteps), reverse=True)
    dt_keys = [_dt_key(dt) for dt in sorted_dts]

    grouped: Dict[Tuple[Any, Any, Any, Any], Dict[str, Dict[str, Any]]] = defaultdict(dict)
    for item in row_results:
        key = (
            item.get("track_id"),
            item.get("pace"),
            item.get("temperature_c"),
            item.get("optimizer_seed"),
        )
        grouped[key][item["solver"]] = item

    paired_cells: List[Dict[str, Any]] = []
    for key in sorted(grouped, key=lambda k: (str(k[0]), str(k[1]), float(k[2] or 0.0), int(k[3] or 0))):
        by_solver = grouped[key]
        if solver_a not in by_solver or solver_b not in by_solver:
            continue
        row_a, row_b = by_solver[solver_a], by_solver[solver_b]
        margin_by_dt: Dict[str, Optional[float]] = {}
        for dk in dt_keys:
            ta = row_a["runs"].get(dk, {}).get("race_time_s")
            tb = row_b["runs"].get(dk, {}).get("race_time_s")
            margin_by_dt[dk] = None if (ta is None or tb is None) else float(ta - tb)

        finite_margins = [v for v in margin_by_dt.values() if v is not None]
        if len(finite_margins) == len(dt_keys):
            drift = float(max(finite_margins) - min(finite_margins))
            signs = {1 if v > 1e-9 else (-1 if v < -1e-9 else 0) for v in finite_margins}
            sign_consistent = len(signs) == 1
            finest_margin = margin_by_dt[dt_keys[-1]]
            resolved = bool(finest_margin is not None and abs(finest_margin) > 2.0 * drift)
        else:
            drift = None
            sign_consistent = None
            resolved = False

        paired_cells.append({
            "track_id": key[0],
            "pace": key[1],
            "temperature_c": key[2],
            "optimizer_seed": key[3],
            "solver_a": solver_a,
            "solver_b": solver_b,
            "margin_a_minus_b_by_dt": margin_by_dt,
            "max_margin_drift_s": drift,
            "sign_consistent": sign_consistent,
            "resolved_above_discretization": resolved,
        })

    drifts = [c["max_margin_drift_s"] for c in paired_cells if c["max_margin_drift_s"] is not None]
    consistent_vals = [c["sign_consistent"] for c in paired_cells if c["sign_consistent"] is not None]
    return {
        "scope": "Matched same-plan discretization audit for both competitors",
        "solvers": list(solvers),
        "timesteps": sorted_dts,
        "paired_count": len(paired_cells),
        "all_signs_consistent": bool(consistent_vals) and all(consistent_vals),
        "resolved_count": sum(1 for c in paired_cells if c["resolved_above_discretization"]),
        "max_observed_margin_drift_s": max(drifts) if drifts else None,
        "paired_cells": paired_cells,
        "results": list(row_results),
    }


def run_matched_audit(
    report: Dict[str, Any],
    *,
    solvers: Sequence[str] = ("daga_v2", "sga"),
    timesteps: Sequence[float] = (0.05, 0.025, 0.0125),
    tracks: Sequence[str] = ("monza", "silverstone", "bahrain"),
    paces: Sequence[str] = ("balanced", "push"),
    total_laps: int = 30,
    pit_service_s: float = 2.5,
    all_seeds: bool = False,
    workers: int = 1,
) -> Dict[str, Any]:
    """Select matched competitor rows from a campaign report and audit across ``timesteps``."""
    selected = select_matched_pairs(
        report,
        solvers=solvers,
        tracks=tracks,
        paces=paces,
        total_laps=total_laps,
        pit_service_s=pit_service_s,
        all_seeds=all_seeds,
    )
    if not selected:
        raise ValueError("No matching paired full_2d runs found for the requested solvers/conditions")
    ts_tuple = tuple(float(dt) for dt in timesteps)
    if workers <= 1:
        rows = [audit_strategy_timesteps(row, ts_tuple) for row in selected]
    else:
        with ProcessPoolExecutor(max_workers=max(1, min(8, int(workers)))) as pool:
            rows = list(pool.map(_audit_worker, [(row, ts_tuple) for row in selected]))
    return summarize_matched_audit(rows, solvers=solvers, timesteps=ts_tuple)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="Completed campaign or experiment report.json")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--solvers", nargs=2, default=["daga_v2", "sga"])
    parser.add_argument("--timesteps", nargs="+", type=float, default=[0.05, 0.025, 0.0125])
    parser.add_argument("--tracks", nargs="+", default=["monza", "silverstone", "bahrain"])
    parser.add_argument("--paces", nargs="+", default=["balanced", "push"])
    parser.add_argument("--total-laps", type=int, default=30)
    parser.add_argument("--pit-service-s", type=float, default=2.5)
    parser.add_argument("--all-seeds", action="store_true")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()

    report = json.loads(args.report.read_text(encoding="utf-8"))
    summary = run_matched_audit(
        report,
        solvers=args.solvers,
        timesteps=args.timesteps,
        tracks=args.tracks,
        paces=args.paces,
        total_laps=args.total_laps,
        pit_service_s=args.pit_service_s,
        all_seeds=args.all_seeds,
        workers=args.workers,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Matched fine-timestep audit saved to {args.output} ({summary['paired_count']} paired cells)")


if __name__ == "__main__":
    main()

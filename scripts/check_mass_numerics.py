"""Post-study same-plan timestep audit; not new optimizer replications.

Selects predeclared hot/nominal balanced/push cells from a completed campaign.
No tuning or source mutation. Each exact recorded plan is rerun at dt=.025 and
compared to its original .05 actual physical finish, preserving failures.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def audit(row):
    from f1lab.simulation.engine import RaceEngine
    config = deepcopy(row["manifest"]["simulation_configuration"])
    scenario = config["scenario"]
    scenario["timestep_s"] = .025
    scenario["retain_frames"] = False
    try:
        result = RaceEngine(scenario).run(config["cars"])
        candidate = next(car for car in result["leaderboard"] if car["id"] == row.get("candidate_id", "candidate"))
        coarse, fine = row["race_time_s"], candidate["race_time_s"]
        return {"run_id": row["id"], "track_id": row["track_id"], "pace": row["pace"],
                "temperature_c": scenario.get("temperature_c"), "status_coarse": row["status"],
                "status_fine": candidate["status"], "coarse_s": coarse, "fine_s": fine,
                "difference_s": None if fine is None or coarse is None else fine - coarse,
                "difference_pct": None if fine is None or coarse is None else (fine - coarse) / coarse * 100,
                "strategy": row["strategy"], "fine_strategy": candidate["strategy"],
                "coarse_diagnostics": row.get("diagnostics", {}), "fine_diagnostics": result["diagnostics"],
                "note": "Same frozen plan, no new optimization; numerical sensitivity not physical calibration."}
    except Exception as error:
        return {"run_id": row["id"], "status_fine": "failed", "error": f"{type(error).__name__}: {error}"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    report = json.loads(args.report.read_text())
    seen, selected = set(), []
    for row in report.get("runs", []):
        scenario = row.get("manifest", {}).get("effective_scenario", {})
        if (row.get("status") != "completed" or row.get("model_mode") != "full_2d" or
                scenario.get("total_laps") != 30 or scenario.get("race_mode", "ghost") != "ghost" or
                scenario.get("events") or scenario.get("random_sc") or row.get("solver") != "daga" or
                row.get("track_id") not in ("monza", "bahrain", "silverstone") or
                row.get("pace") not in ("balanced", "push") or scenario.get("pit_service_s") != 2.5):
            continue
        key = (row["track_id"], row["pace"], scenario.get("temperature_c"))
        if key not in seen:
            seen.add(key)
            selected.append(row)
    if not selected:
        parser.error("No matching completed long-physics cells in the report")
    with ProcessPoolExecutor(max_workers=max(1, min(4, args.workers))) as pool:
        rows = list(pool.map(audit, selected))
    comparable = [abs(row["difference_s"]) for row in rows if row.get("difference_s") is not None]
    result = {"scope": "Fixed recorded strategy dt=.05 versus .025, not independent solver samples",
              "selection": "first recorded DAGA per map/pace/temperature, nominal service, no events",
              "requested": len(selected), "max_observed_abs_difference_s": max(comparable) if comparable else None,
              "interpretation": "Margins comparable to twice within-condition observed timestep difference are numerically unresolved; no universal error bound.",
              "results": rows}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False))
    print("Same-plan timestep audit saved", args.output)


if __name__ == "__main__":
    main()

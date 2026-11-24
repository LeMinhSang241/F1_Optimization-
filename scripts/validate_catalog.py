"""Optional real dynamics smoke sweep over cached maps, with raw residual evidence."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run_track(track_id):
    from f1lab.simulation.engine import RaceEngine
    from f1lab.strategy.adapters import build_evaluator
    from time import perf_counter
    start = perf_counter()
    scenario = {"track_id": track_id, "model_profile": "synthetic_generic", "model_mode": "full_2d", "total_laps": 3,
                "retain_frames": False, "rules": {"min_stint_length": 1, "max_stops": 2}}
    plan = [["Soft", 2], ["Medium", 1]]
    try:
        reference = build_evaluator(scenario).evaluate_strategy(plan)[0]
        result = RaceEngine(scenario).run([{"id": "validation", "strategy": plan}])
        car = result["leaderboard"][0]
        observed = car["race_time_s"]
        return {"track_id": track_id, "status": car["status"], "race_time_s": observed,
                "surrogate_time_s": reference, "residual_s": None if observed is None else observed - reference,
                "residual_pct": None if observed is None else (observed - reference) / observed * 100,
                "completed_laps": car["completed_laps"], "stops": car["stops"],
                "diagnostics": result["diagnostics"], "runtime_s": perf_counter() - start}
    except Exception as error:
        return {"track_id": track_id, "status": "failed", "error": f"{type(error).__name__}: {error}",
                "runtime_s": perf_counter() - start}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--output", type=Path, default=ROOT / "output/validation/catalog_smoke.json")
    parser.add_argument("--tracks", nargs="*")
    args = parser.parse_args()
    from f1lab.tracks.catalog import TrackCatalog
    ids = args.tracks or [track["id"] for track in TrackCatalog().list_tracks()]
    with ProcessPoolExecutor(max_workers=max(1, min(4, args.workers))) as pool:
        rows = list(pool.map(run_track, ids))
    payload = {"scope": "3-lap dry one-car physics smoke, uncalibrated, no real-world validation",
               "strategy": [["Soft", 2], ["Medium", 1]], "results": rows,
               "finished": sum(row["status"] == "finished" for row in rows), "requested": len(ids)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(f"Catalog dynamics smoke: {payload['finished']}/{len(ids)} finished; {args.output}")
    if payload["finished"] != len(ids):
        sys.exit(1)


if __name__ == "__main__":
    main()

"""Bounded offline reproducibility capsule, not the missing paper-table generator.

Re-evaluates analytical DP/SC plans and historical timing/fidelity evidence.
Never calls GA.optimize(), downloads data, rewrites paper tables or changes models.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path, PurePosixPath
import platform
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from f1lab.config import configuration_hash


def load_json(path):
    def reject(value):
        raise ValueError(f"Non-finite JSON constant: {value}")
    return json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=reject)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rows(path):
    """Minimal parser for this supplied report's tabular rows; not general TeX."""
    result = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if "&" in line and "\\\\" in line and not line.lstrip().startswith("%"):
            result.append((number, [part.strip() for part in line.split("\\\\", 1)[0].split("&")]))
    return result


def number(cell):
    plain = cell.replace("\\,", "").replace("$", "").strip()
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", plain):
        raise ValueError(f"Not a plain numeric table cell: {cell!r}")
    return float(plain)


def select(table, prefix):
    matches = [(line, cells) for line, cells in table if cells[:len(prefix)] == prefix]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one table row {prefix!r}; found {len(matches)}")
    return matches[0]


def check(checks, name, actual, expected, tolerance, *, table=None, line=None):
    passed = (isinstance(actual, (int, float)) and not isinstance(actual, bool)
              and math.isfinite(actual) and abs(actual - expected) <= tolerance)
    checks.append({"name": name, "actual": actual, "expected": expected, "tolerance": tolerance,
                   "passed": bool(passed), "table": table, "line": line})


def verify_assets(assets):
    """Verify every recovered regular file before parsing; never execute snapshots."""
    root = Path(assets).resolve()
    manifest_path = root / "RECOVERY_MANIFEST.json"
    manifest = load_json(manifest_path)
    seen = set()
    for entry in manifest["files"]:
        relative = PurePosixPath(entry["path"])
        if relative.is_absolute() or ".." in relative.parts or "\\" in entry["path"] or entry["path"] in seen:
            raise ValueError("Unsafe/duplicate historical manifest path")
        seen.add(entry["path"])
        path = root / str(relative)
        if path.is_symlink() or any(parent.is_symlink() for parent in path.parents if parent != root and parent.is_relative_to(root)):
            raise ValueError("Historical assets must not contain symlink paths")
        if not path.resolve().is_relative_to(root) or not path.is_file() or digest(path) != entry["sha256"]:
            raise ValueError(f"Historical asset missing or checksum mismatch: {relative}")
    return {"revision": manifest["revision"], "manifest_sha256": digest(manifest_path), "file_count": len(seen)}


def numerical(checks, report_dir):
    from f1lab.models.tyre import AnalyticalTyreModel
    from f1lab.strategy.evaluators import AnalyticalEvaluator
    from f1lab.strategy.dp import AnalyticalDPSolver
    from thanh_vien_1_algorithm_ga.src.ga_strategy.optimizer import AdaptiveGAOptimizer

    outputs = {"profiles": {}, "temperature": [], "sc": []}
    profile_rows = [("legacy_monza", "Monza", "nominal"), ("legacy_silverstone", "Silverstone", "nominal"),
                    ("artifact_monza", "Monza", "shipped fit"), ("artifact_silverstone", "Silverstone", "shipped fit")]
    for profile, circuit, kind in profile_rows:
        sim = AnalyticalEvaluator(tyre_model=AnalyticalTyreModel(profile))
        dp = AnalyticalDPSolver(sim)
        started = time.perf_counter(); score, plan = dp.solve(); elapsed = time.perf_counter() - started
        line, cells = select(rows(report_dir / "tables/tab_bench_new.tex"), [circuit, kind])
        check(checks, f"DP/{profile}", score, number(cells[2]), .00051, table="tab_bench_new.tex", line=line)
        outputs["profiles"][profile] = {"objective_s": score, "strategy": plan, "states_evaluated": dp.states_evaluated,
            "observed_runtime_s": elapsed, "configuration": sim.snapshot(), "configuration_hash": sim.configuration_hash}
    for profile, circuit, temperatures in (("legacy_monza", "Monza", (22, 30, 40)), ("legacy_silverstone", "Silverstone", (20, 28, 38))):
        for temperature in temperatures:
            sim = AnalyticalEvaluator(tyre_model=AnalyticalTyreModel(profile, t_track=temperature))
            score, plan = AnalyticalDPSolver(sim).solve(max_stops=2)
            line, cells = select(rows(report_dir / "tables/tab_temp.tex"), [circuit, str(temperature)])
            check(checks, f"temperature/{profile}/{temperature}", score, number(cells[3]), .00051, table="tab_temp.tex", line=line)
            outputs["temperature"].append({"profile": profile, "temperature_c": temperature, "objective_s": score,
                "strategy": plan, "max_stops": 2, "configuration_hash": sim.configuration_hash})
    sim = AnalyticalEvaluator()
    # Explicit plans, not a fresh GA run: isolate tied-order/state dependence.
    for label, base in (("S14_M20_M19", [("Soft", 14), ("Medium", 20), ("Medium", 19)]),
                        ("M20_S14_M19", [("Medium", 20), ("Soft", 14), ("Medium", 19)])):
        opt = AdaptiveGAOptimizer(sim, pop_size=2, generations=1)
        for lap in (18, 25, 32):
            started = time.perf_counter()
            plan, score, detail = opt.warm_start_optimize(lap, current_strategy=base,
                sc_pit_loss=12.5, warm_generations=15, seed=42)
            elapsed = time.perf_counter() - started
            if label == "S14_M20_M19":
                line, cells = select(rows(report_dir / "tables/tab_sc.tex"), [str(lap)])
                check(checks, f"SC/{label}/{lap}/score", score, number(cells[3]), .00051, table="tab_sc.tex", line=line)
                advice = "Box" if detail["pit_at_sc"] else "Stay out"
                check(checks, f"SC/{label}/{lap}/advice", int(advice == cells[1]), 1, 0, table="tab_sc.tex", line=line)
            outputs["sc"].append({"baseline": label, "baseline_strategy": base, "lap": lap, "seed": 42,
                "warm_generations": 15, "sc_pit_loss_s": 12.5, "strategy": plan, "objective_s": score,
                "penalty": detail["penalty"], "pit_at_sc": detail["pit_at_sc"], "recommendation": detail["recommendation"],
                "scope": detail["warm_start_scope"], "observed_single_runtime_s": elapsed})
    return outputs


def historical(checks, assets, report_dir, official):
    try:
        import pandas as pd
        import numpy as np
    except ImportError as error:
        raise RuntimeError("Historical verification needs pandas and a parquet engine; install data extra") from error
    from f1lab.models.tyre import AnalyticalTyreModel
    from tyre.fitter import WLSFitter, isolate_response_variable

    outputs = {}
    for index, circuit in enumerate(("monza", "silverstone"), 1):
        folder = assets / "src/data" / (circuit + "_2023")
        raw = pd.read_parquet(folder / "raw_laps.parquet")
        clean = pd.read_parquet(folder / "clean_laps.parquet")
        weather = pd.read_parquet(folder / "weather_telemetry.parquet")
        required = {"Driver", "LapNumber", "LapTime", "TyreLife", "Compound", "TrackStatus", "PitDuration"}
        if required - set(raw):
            raise ValueError("Historical lap schema missing expected columns")
        table = rows(report_dir / "tables/tab_funnel.tex")
        funnel = [len(raw)]
        x = raw.loc[raw.TrackStatus.astype("string").str.strip() == "1"].copy(); funnel.append(len(x))
        x = x.loc[x.PitDuration.isna()].copy(); funnel.append(len(x))
        x = x.loc[pd.to_numeric(x.LapNumber) > 1].copy(); funnel.append(len(x))
        x["seconds"] = x.LapTime.dt.total_seconds()
        x = x.dropna(subset=["seconds", "LapNumber"]); funnel.append(len(x))
        x = x.loc[x.seconds <= 1.07 * x.groupby("Compound").seconds.transform("median")].copy(); funnel.append(len(x))
        data_rows = [(line, cells) for line, cells in table if len(cells) == 3 and re.fullmatch(r"\d+", cells[1])]
        if len(data_rows) != len(funnel):
            raise ValueError("Unexpected paper funnel rows")
        for actual, (line, cells) in zip(funnel, data_rows):
            check(checks, f"funnel/{circuit}/{cells[0]}", actual, number(cells[index]), 0, table="tab_funnel.tex", line=line)
        check(checks, f"clean/{circuit}/stored_count", len(clean), funnel[-1], 0)
        model = AnalyticalTyreModel("legacy_" + circuit)
        details = {"raw_rows": len(raw), "clean_rows": len(clean), "funnel": funnel, "drivers": raw.Driver.nunique(),
            "max_lap": float(raw.LapNumber.max()), "missing_lap_times": int(raw.LapTime.isna().sum()),
            "pit_median_s": float(raw.PitDuration.dt.total_seconds().median()), "weather_rows": len(weather),
            "track_temperature": {"mean": float(weather.TrackTemp.mean()), "min": float(weather.TrackTemp.min()), "max": float(weather.TrackTemp.max())},
            "fidelity": {}, "artifact_provenance": {}, "top_three": {}}
        for compound, group in clean.groupby("Compound"):
            compound = str(compound).title()
            age, lap, truth = group.TyreLife.to_numpy(float), group.LapNumber.to_numpy(int), group.LapTimeSeconds.to_numpy(float)
            predicted = np.array([model.predict_lap_time(compound, a, i) for a, i in zip(age, lap)])
            delta = truth - predicted
            fit = WLSFitter(solver="legacy_clipped").fit(age, isolate_response_variable(truth, lap, model.total_laps, model.alpha_fuel, model.gamma_track), model.safe_limits[compound])
            bias, rmse, r2 = float(delta.mean()), float(np.sqrt(np.mean(delta ** 2))), float(fit["metrics"]["r2"])
            line, cells = select(rows(report_dir / "tables/tab_fidelity.tex"), [circuit.title(), compound])
            for name, actual, column, tol in (("n", len(group), 2, 0), ("bias", bias, 3, .0051), ("rmse", rmse, 4, .0051), ("r2", r2, 5, .0051)):
                check(checks, f"fidelity/{circuit}/{compound}/{name}", actual, number(cells[column]), tol, table="tab_fidelity.tex", line=line)
            line, cells = select(rows(report_dir / "tables/tab_refit.tex"), [circuit.title(), compound])
            for name, column, tol in (("t_base", 5, .0051), ("d1", 6, .000051), ("d2", 7, .0000051)):
                check(checks, f"refit/{circuit}/{compound}/{name}", fit[name], number(cells[column]), tol, table="tab_refit.tex", line=line)
            details["fidelity"][compound] = {"n": len(group), "bias_s": bias, "rmse_s": rmse,
                "refit": {k: fit[k] for k in ("t_base", "d1", "d2")}, "refit_r2": r2}
        artifact = load_json(assets / "models" / f"tyre_params_{circuit}.json")
        for compound, parameters in artifact["compounds"].items():
            check(checks, f"synthetic_flag/{circuit}/{compound}", int(parameters.get("data_source") == "synthetic"), 1, 0)
            details["artifact_provenance"][compound] = parameters.get("data_source")
        if circuit == "monza":
            ground_truth = load_json(folder / "ground_truth_monza.json")
            for record in official["top_three"]:
                code = record["abbreviation"]; group = raw.loc[raw.Driver == code].sort_values("LapNumber")
                total = float(group.LapTime.dt.total_seconds().sum())
                check(checks, f"official/{code}/lap_count", len(group), official["classified_race_laps"], 0)
                check(checks, f"official/{code}/no_missing_times", int(group.LapTime.isna().sum()), 0, 0)
                check(checks, f"official/{code}/elapsed", total, record["elapsed_s"], 1e-8)
                archived = next(value for value in ground_truth["drivers"].values() if value["abbreviation"] == code)
                for stint in archived["stints"]:
                    stint_rows = group.loc[group.LapNumber.between(stint["lap_start"], stint["lap_end"])]
                    check(checks, f"GT/{code}/{stint['stint']}/count", len(stint_rows), stint["lap_count"], 0)
                    check(checks, f"GT/{code}/{stint['stint']}/compound", int(stint_rows.Compound.eq(stint["compound"]).all()), 1, 0)
                details["top_three"][code] = {"elapsed_s": total, "laps": len(group), "stints": archived["stints"]}
        outputs[circuit] = details
    return outputs


def verify(assets, report_dir, official_path):
    assets, report_dir, official_path = Path(assets).resolve(), Path(report_dir).resolve(), Path(official_path).resolve()
    provenance = verify_assets(assets)
    official = load_json(official_path)
    if official.get("classified_race_laps") != 51 or not isinstance(official.get("top_three"), list):
        raise ValueError("Expected saved official Italy 2023 classification evidence")
    checks = []
    numerical_result = numerical(checks, report_dir)
    historical_result = historical(checks, assets, report_dir, official)
    source_paths = ["f1lab/config.py", "f1lab/schemas.py", "f1lab/data/model_profiles.json", "f1lab/models/tyre.py",
        "f1lab/strategy/evaluators.py", "f1lab/strategy/dp.py", "tyre/derivatives.py", "tyre/thermal.py", "tyre/fitter.py", "tyre/metrics.py",
        "thanh_vien_1_algorithm_ga/src/ga_strategy/optimizer.py", "thanh_vien_1_algorithm_ga/src/ga_strategy/operators.py",
        "tyre/models/tyre_params_monza.json", "tyre/models/tyre_params_silverstone.json"]
    fingerprints = {name: digest(ROOT / name) for name in source_paths}
    dependencies = {}
    for name in ("numpy", "scipy", "pandas", "pyarrow"):
        try:
            dependencies[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            dependencies[name] = None
    failed = [item for item in checks if not item["passed"]]
    return {"schema_version": 1, "status": "passed" if not failed else "failed", "generated_at": datetime.now(timezone.utc).isoformat(),
        "check_count": len(checks), "failed_check_count": len(failed), "checks": checks,
        "scope": "Bounded sequential offline evidence verifier; 10 analytical DP solves, 6 pinned SC suffix searches, two historical parquet datasets; no GA.optimize, network or paper-table writes.",
        "numerical": numerical_result, "historical": historical_result,
        "historical_provenance": provenance, "source_files": fingerprints,
        "source_fingerprint": configuration_hash(fingerprints), "python": platform.python_version(), "dependencies": dependencies,
        "report_sources": {"main.tex": digest(report_dir / "main.tex"), "refs.bib": digest(report_dir / "refs.bib"),
            **{str(path.relative_to(report_dir)): digest(path) for path in sorted((report_dir / "tables").glob("*.tex"))}},
        "official_classification": {"source_url": official["source_url"], "retrieved_date": official["retrieved_date"],
            "file_sha256": digest(official_path), "classified_race_laps": 51, "top_three": official["top_three"]},
        "not_verified": ["Historical raw seven-repeat timings and paired-seed GA benchmark hits/p-values are not recreated.",
            "This is not reproduce/make_tables.py and does not regenerate or rewrite the supplied paper tables.",
            "Runtime observations are a single current measurement, not a match to historical median/min/max.",
            "Fidelity/refit is descriptive in-sample on the archived cleaner output; pit out-laps were not independently excluded.",
            "Official classification JSON is a saved cited observation, not a fresh network fetch or authenticated attestation.",
            "Paper rounded values use explicit last-decimal tolerances; matching them is not real-world model calibration."]}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Bounded offline report evidence verification; no GA optimization or downloads")
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--report-dir", type=Path, required=True)
    parser.add_argument("--official", type=Path, help="Saved official Italy classification JSON; default report-dir/../verification/official_italy_2023.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    official = args.official or args.report_dir.parent / "verification/official_italy_2023.json"
    try:
        result = verify(args.assets, args.report_dir, official)
        target = args.output.expanduser().resolve()
        protected = (args.assets.resolve(), args.report_dir.resolve())
        if any(target.is_relative_to(path) for path in protected) or target == official.resolve():
            raise ValueError("Output must not overwrite paper, recovered historical assets or saved official evidence")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise ValueError("Output already exists; choose a fresh rerun JSON path")
        target.write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
        print(json.dumps({"status": result["status"], "checks": result["check_count"], "failed": result["failed_check_count"], "output": str(target)}))
        return 0 if result["status"] == "passed" else 1
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as error:
        parser.exit(2, f"error: {error}\n")

if __name__ == "__main__":
    raise SystemExit(main())

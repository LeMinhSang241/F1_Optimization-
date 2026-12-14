"""Out-of-sample multi-circuit tyre degradation evaluation (Exact NNLS + Driver FE + LODO & Held-Out Stint CV).

Scans cleaned parquet race datasets under ``--data-root`` (default ``src/data``), evaluates:
  1. Historical naive-clipped WLS (``legacy_clipped``)
  2. Pooled Exact Ridge-NNLS (``scipy.optimize.nnls``) with KKT verification
  3. Exact NNLS with Frisch-Waugh-Lovell Driver Fixed Effects (``drivers=...``)
  4. Leave-One-Driver-Out (LODO) CV (raw and within-driver)
  5. Held-Out Stint CV (unseen stint prediction + seen-driver & within-stint metrics)

Outputs ``tyre_oos_summary.csv``, ``tyre_oos_summary.json``, ``tab_tyre_oos.tex``, and
300 DPI comparison figures ``fig_tyre_oos_comparison.{png,svg}``.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tyre.fitter import (
    WLSFitter,
    check_nnls_kkt,
    evaluate_held_out_stint,
    evaluate_leave_one_driver_out,
    isolate_response_variable,
)

DEFAULT_SAFE_LIMITS = {"Soft": 22, "Medium": 35, "Hard": 48}
DEFAULT_ALPHA_FUEL = 0.058
DEFAULT_GAMMA_TRACK = 0.022


def discover_circuit_dirs(data_root: Path, circuits: Optional[Sequence[str]] = None) -> List[Tuple[str, str, Path]]:
    """Discover ``<circuit>_<season>/clean_laps.parquet`` datasets sorted deterministically."""
    root = Path(data_root).resolve()
    wanted = {c.lower() for c in circuits} if circuits else None
    found: List[Tuple[str, str, Path]] = []
    for folder in sorted(root.iterdir()):
        if not folder.is_dir():
            continue
        match = re.fullmatch(r"([a-z0-9_]+)_(20\d{2})", folder.name)
        if not match:
            continue
        circuit, season = match.group(1), match.group(2)
        if wanted is not None and circuit.lower() not in wanted and folder.name.lower() not in wanted:
            continue
        parquet_path = folder / "clean_laps.parquet"
        if parquet_path.is_file():
            found.append((circuit, season, parquet_path))
    return found


def resolve_circuit_params(circuit: str, folder: Path, df) -> Dict[str, Any]:
    """Resolve physical decomposition constants from known legacy profiles, local metadata, or sensible defaults."""
    meta_path = folder / "circuit_meta.json"
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return {
            "total_laps": int(meta["total_laps"]),
            "alpha_fuel": float(meta["alpha_fuel"]),
            "gamma_track": float(meta["gamma_track"]),
            "safe_limits": {str(k).title(): int(v) for k, v in meta.get("safe_limits", DEFAULT_SAFE_LIMITS).items()},
            "param_source": str(meta_path),
        }

    try:
        from f1lab.models.tyre import AnalyticalTyreModel

        model = AnalyticalTyreModel("legacy_" + circuit.lower())
        return {
            "total_laps": int(model.total_laps),
            "alpha_fuel": float(model.alpha_fuel),
            "gamma_track": float(model.gamma_track),
            "safe_limits": dict(model.safe_limits),
            "param_source": f"AnalyticalTyreModel('legacy_{circuit.lower()}')",
        }
    except Exception:
        pass

    params_path = ROOT / "tyre" / "models" / f"tyre_params_{circuit.lower()}.json"
    if params_path.is_file():
        payload = json.loads(params_path.read_text(encoding="utf-8"))
        safe = {c: int(v.get("l_max", DEFAULT_SAFE_LIMITS.get(c, 35))) for c, v in payload.get("compounds", {}).items()}
        for k, v in DEFAULT_SAFE_LIMITS.items():
            safe.setdefault(k, v)
        return {
            "total_laps": int(payload.get("total_laps", int(df["LapNumber"].max()))),
            "alpha_fuel": float(payload.get("alpha_fuel", DEFAULT_ALPHA_FUEL)),
            "gamma_track": float(payload.get("gamma_track", DEFAULT_GAMMA_TRACK)),
            "safe_limits": safe,
            "param_source": str(params_path),
        }

    return {
        "total_laps": int(df["LapNumber"].max()),
        "alpha_fuel": DEFAULT_ALPHA_FUEL,
        "gamma_track": DEFAULT_GAMMA_TRACK,
        "safe_limits": dict(DEFAULT_SAFE_LIMITS),
        "param_source": "empirical_default",
    }


def infer_stints(drivers: np.ndarray, laps: np.ndarray, ages: np.ndarray, compounds: np.ndarray) -> np.ndarray:
    """Reconstruct stint indices per driver using chronological lap order, compound changes, and tyre age resets."""
    order = np.lexsort((laps, drivers.astype(str)))
    stints = np.empty(len(laps), dtype=np.int64)
    prev_drv = None
    prev_comp = None
    prev_age = None
    stint_num = 0
    for idx in order:
        d = str(drivers[idx])
        c = str(compounds[idx]).title()
        a = float(ages[idx])
        if d != prev_drv:
            stint_num = 1
        elif c != prev_comp or a <= float(prev_age):
            stint_num += 1
        stints[idx] = stint_num
        prev_drv, prev_comp, prev_age = d, c, a
    return stints


def _fmt(val: Optional[float], digits: int = 4) -> str:
    if val is None or not np.isfinite(val):
        return "--"
    return f"{val:.{digits}f}"


def evaluate_datasets(
    data_root: Path,
    output_dir: Path,
    *,
    circuits: Optional[Sequence[str]] = None,
    min_samples: int = 5,
    make_plots: bool = True,
) -> Dict[str, Any]:
    """Run NNLS + Driver-FE + LODO & Held-Out Stint evaluation over discovered circuit datasets."""
    try:
        import pandas as pd
    except ImportError as exc:
        raise RuntimeError("evaluate_tyre_oos.py requires pandas and a parquet engine") from exc

    discovered = discover_circuit_dirs(data_root, circuits=circuits)
    if not discovered:
        raise ValueError(f"No clean_laps.parquet datasets found under {data_root}")

    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)

    rows: List[Dict[str, Any]] = []
    details: List[Dict[str, Any]] = []
    input_checksums: Dict[str, str] = {}

    for circuit, season, parquet_path in discovered:
        input_checksums[f"{circuit}_{season}/clean_laps.parquet"] = hashlib.sha256(parquet_path.read_bytes()).hexdigest()
        df = pd.read_parquet(parquet_path)
        params = resolve_circuit_params(circuit, parquet_path.parent, df)
        if "Stint" in df.columns and df["Stint"].notna().all():
            all_stints = df["Stint"].to_numpy()
        else:
            all_stints = infer_stints(
                df["Driver"].to_numpy(str),
                df["LapNumber"].to_numpy(int),
                df["TyreLife"].to_numpy(float),
                df["Compound"].to_numpy(str),
            )
        df = df.copy()
        df["_inferred_stint"] = all_stints

        for comp_raw, group in df.groupby("Compound"):
            compound = str(comp_raw).title()
            if len(group) < min_samples:
                continue
            age = group["TyreLife"].to_numpy(float)
            lap = group["LapNumber"].to_numpy(int)
            drv = group["Driver"].to_numpy(str)
            stints = group["_inferred_stint"].to_numpy()
            y_iso = isolate_response_variable(
                group["LapTimeSeconds"].to_numpy(float),
                lap,
                params["total_laps"],
                params["alpha_fuel"],
                params["gamma_track"],
            )
            l_max = float(params["safe_limits"].get(compound, 35))

            old = WLSFitter(solver="legacy_clipped").fit(age, y_iso, l_max)
            nnls_fit = WLSFitter(solver="nnls").fit(age, y_iso, l_max)
            x_mat = np.column_stack([np.ones_like(age), age, age ** 2])
            kkt = check_nnls_kkt(x_mat, y_iso, nnls_fit["beta"], nnls_fit["weights"], tikhonov_lambda=1e-9, tol=1e-6)
            fe = WLSFitter(solver="nnls").fit(age, y_iso, l_max, drivers=drv)

            n_drivers = len(set(drv.tolist()))
            n_stints = len(set(zip(drv.tolist(), stints.tolist())))
            lodo = evaluate_leave_one_driver_out(age, y_iso, drv, l_max) if n_drivers >= 2 else None
            stint_cv = evaluate_held_out_stint(age, y_iso, drv, stints, l_max) if n_stints >= 2 else None

            row = {
                "circuit": circuit,
                "season": season,
                "compound": compound,
                "n_samples": int(len(group)),
                "n_drivers": int(n_drivers),
                "n_stints": int(n_stints),
                "legacy_t_base": round(old["t_base"], 4),
                "legacy_d1": round(old["d1"], 6),
                "legacy_d2": round(old["d2"], 7),
                "legacy_r2": round(old["metrics"]["r2"], 4),
                "legacy_rmse": round(old["metrics"]["rmse"], 4),
                "nnls_t_base": round(nnls_fit["t_base"], 4),
                "nnls_d1": round(nnls_fit["d1"], 6),
                "nnls_d2": round(nnls_fit["d2"], 7),
                "nnls_r2": round(nnls_fit["metrics"]["r2"], 4),
                "nnls_rmse": round(nnls_fit["metrics"]["rmse"], 4),
                "nnls_kkt_satisfied": bool(kkt["satisfied"]),
                "fe_t_base": round(fe["t_base"], 4),
                "fe_d1": round(fe["d1"], 6),
                "fe_d2": round(fe["d2"], 7),
                "fe_r2": round(fe["metrics"]["r2"], 4),
                "fe_r2_adj": round(fe["metrics"]["r2_adj"], 4),
                "fe_rmse": round(fe["metrics"]["rmse"], 4),
                "lodo_raw_r2": round(lodo["raw_metrics"]["r2"], 4) if lodo else None,
                "lodo_raw_rmse": round(lodo["raw_metrics"]["rmse"], 4) if lodo else None,
                "lodo_within_r2": round(lodo["within_driver_metrics"]["r2"], 4) if lodo else None,
                "lodo_within_rmse": round(lodo["within_driver_metrics"]["rmse"], 4) if lodo else None,
                "stint_oos_r2": round(stint_cv["metrics"]["r2"], 4) if stint_cv else None,
                "stint_oos_rmse": round(stint_cv["metrics"]["rmse"], 4) if stint_cv else None,
                "stint_within_r2": round(stint_cv["within_stint_metrics"]["r2"], 4) if stint_cv else None,
                "stint_within_rmse": round(stint_cv["within_stint_metrics"]["rmse"], 4) if stint_cv else None,
                "param_source": params["param_source"],
            }
            rows.append(row)
            details.append({
                "summary": row,
                "driver_effects_s": fe["driver_effects"],
                "lodo_folds": lodo["folds"] if lodo else [],
                "stint_folds_count": len(stint_cv["folds"]) if stint_cv else 0,
            })

    rows.sort(key=lambda r: (r["circuit"], r["season"], r["compound"]))

    csv_path = out / "tyre_oos_summary.csv"
    keys = list(rows[0].keys())
    with csv_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)

    tex_lines = [
        "% Auto-generated by scripts/evaluate_tyre_oos.py (Exact NNLS + Driver FE + LODO/Held-Out Stint CV)",
        r"\begin{table}[t]",
        r"\centering",
        r"\caption{In-sample and out-of-sample tyre degradation fit comparison: legacy clipped WLS vs.\ Exact NNLS and Driver-FE NNLS.}",
        r"\label{tab:tyre_oos}",
        r"\small",
        r"\begin{tabular}{llrrrrrrrr}",
        r"\toprule",
        r"Circuit & Comp. & $n$ & \multicolumn{2}{c}{Legacy Clipped} & \multicolumn{2}{c}{Exact NNLS} & \multicolumn{2}{c}{Driver-FE NNLS} & LODO Within \\",
        r"\cmidrule(lr){4-5}\cmidrule(lr){6-7}\cmidrule(lr){8-9}\cmidrule(lr){10-10}",
        r" & & & $R^2$ & RMSE & $R^2$ & RMSE & $R^2$ & RMSE & $R^2$ / RMSE \\",
        r"\midrule",
    ]
    for r in rows:
        lodo_str = f"{_fmt(r['lodo_within_r2'])} / {_fmt(r['lodo_within_rmse'])}"
        tex_lines.append(
            f"{r['circuit'].title()} ({r['season']}) & {r['compound']} & {r['n_samples']} & "
            f"{_fmt(r['legacy_r2'])} & {_fmt(r['legacy_rmse'])} & "
            f"{_fmt(r['nnls_r2'])} & {_fmt(r['nnls_rmse'])} & "
            f"{_fmt(r['fe_r2'])} & {_fmt(r['fe_rmse'])} & {lodo_str} \\\\"
        )
    tex_lines.extend([r"\bottomrule", r"\end{tabular}", r"\end{table}"])
    tex_path = out / "tab_tyre_oos.tex"
    tex_path.write_text("\n".join(tex_lines) + "\n", encoding="utf-8")

    artifacts: List[str] = [csv_path.name, tex_path.name]
    if make_plots:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        labels = [f"{r['circuit'].title()}\n{r['compound']}" for r in rows]
        x = np.arange(len(rows))
        width = 0.20

        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 4.6), constrained_layout=True)
        series_r2 = [
            ("Legacy Clipped", [r["legacy_r2"] for r in rows], "#b05a32"),
            ("Exact NNLS", [r["nnls_r2"] for r in rows], "#24648a"),
            ("Driver-FE + NNLS", [r["fe_r2"] for r in rows], "#1b7f5a"),
            ("LODO Within-Driver", [r["lodo_within_r2"] if r["lodo_within_r2"] is not None else np.nan for r in rows], "#6b4c9a"),
        ]
        for idx, (lbl, vals, color) in enumerate(series_r2):
            ax1.bar(x + (idx - 1.5) * width, vals, width, label=lbl, color=color)
        ax1.axhline(0.0, color="#333333", linewidth=0.8)
        ax1.set_xticks(x, labels)
        ax1.set_ylabel("Explained variance $R^2$")
        ax1.set_title("Fit & out-of-sample $R^2$ across circuits")
        ax1.grid(axis="y", alpha=0.25)
        ax1.legend(fontsize=8)

        series_rmse = [
            ("Legacy Clipped", [r["legacy_rmse"] for r in rows], "#b05a32"),
            ("Exact NNLS", [r["nnls_rmse"] for r in rows], "#24648a"),
            ("Driver-FE + NNLS", [r["fe_rmse"] for r in rows], "#1b7f5a"),
            ("Held-Out Stint Within", [r["stint_within_rmse"] if r["stint_within_rmse"] is not None else np.nan for r in rows], "#444444"),
        ]
        for idx, (lbl, vals, color) in enumerate(series_rmse):
            ax2.bar(x + (idx - 1.5) * width, vals, width, label=lbl, color=color)
        ax2.set_xticks(x, labels)
        ax2.set_ylabel("Lap-time RMSE (s)")
        ax2.set_title("In-sample & held-out stint RMSE (s)")
        ax2.grid(axis="y", alpha=0.25)
        ax2.legend(fontsize=8)

        for suffix in ("png", "svg"):
            fig_path = out / f"fig_tyre_oos_comparison.{suffix}"
            fig.savefig(fig_path, dpi=300, bbox_inches="tight")
            artifacts.append(fig_path.name)
        plt.close(fig)

    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "data_root": str(Path(data_root).resolve()),
        "input_checksums_sha256": input_checksums,
        "artifacts": artifacts,
        "rows": rows,
        "details": details,
    }
    json_path = out / "tyre_oos_summary.json"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT / "src" / "data")
    parser.add_argument("--output", type=Path, default=ROOT / "output" / "tyre_oos_v2")
    parser.add_argument("--circuits", nargs="*", default=None)
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()

    payload = evaluate_datasets(
        args.data_root,
        args.output,
        circuits=args.circuits,
        make_plots=not args.no_plots,
    )
    print(json.dumps({"rows": len(payload["rows"]), "output": str(args.output.resolve()), "artifacts": payload["artifacts"]}, indent=2))


if __name__ == "__main__":
    main()

"""Create the Cleaning Funnel, TrackTemp series, and official top-three stint plot.

Inputs in <data-dir>/<circuit>_<year>/:
  raw_laps.parquet       collector output; used for the Cleaning Funnel
  clean_data.parquet     output from clean_data.py; used for lap-count context
  lap_weather.parquet    output from weather_telemetry.py
  ground_truth_<circuit>.json  output from ground_truth.py

Outputs in <out-dir> (default: <data-dir>/figures/<circuit>_<year>/):
  cleaning_funnel.csv / fig01_cleaning_funnel.{png,pdf,...}
  tracktemp_series.csv / fig02_track_temperature.{png,pdf,...}
  fig03_official_ground_truth_top3.{png,pdf,...}

The funnel follows clean_data.clean_race_laps() in the same order and uses
separate in-lap and inferred out-lap rows for reporting. Their combined effect
matches the cleaner's pit-lap exclusion.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import traceback
from types import SimpleNamespace
from numbers import Real
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

CIRCUITS = ("monza", "silverstone", "bahrain", "barcelona", "suzuka")
YEARS = (2023, 2024)
DRY_COMPOUNDS = {"SOFT", "MEDIUM", "HARD"}
COMPOUND_COLORS = {"SOFT": "#e8002d", "MEDIUM": "#ffd12e", "HARD": "#ffffff"}

plt.rcParams.update({
    "font.size": 8,
    "axes.titlesize": 9,
    "axes.labelsize": 8,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "savefig.dpi": 300,
})


def seconds(value) -> float:
    """Convert FastF1 timedelta, numeric seconds, or numeric/time strings to seconds."""
    if value is None or pd.isna(value):
        return np.nan
    if isinstance(value, (bool, np.bool_)):
        return np.nan
    if isinstance(value, Real):
        result = float(value)
    else:
        text = str(value).strip()
        if not text:
            return np.nan
        try:
            result = float(text)
        except ValueError:
            result = pd.to_timedelta(text, errors="coerce").total_seconds()
    return float(result) if math.isfinite(float(result)) else np.nan


def prepare_raw(raw: pd.DataFrame) -> pd.DataFrame:
    required = {"Driver", "LapNumber", "LapTime", "Compound", "TrackStatus", "TyreLife"}
    missing = required - set(raw.columns)
    if missing:
        raise ValueError("raw_laps.parquet is missing required columns: " + ", ".join(sorted(missing)))
    d = raw.copy()
    d["LapNumber"] = pd.to_numeric(d["LapNumber"], errors="coerce")
    d["LapTimeSeconds"] = d["LapTime"].map(seconds)
    d["TyreLife"] = pd.to_numeric(d["TyreLife"], errors="coerce")
    d["CompoundN"] = d["Compound"].astype("string").str.strip().str.upper()
    d["TrackStatusS"] = d["TrackStatus"].astype("string").str.strip()
    if "PitDuration" in d:
        d["PitSeconds"] = d["PitDuration"].map(seconds)
    else:
        d["PitSeconds"] = np.nan
    return d.reset_index(drop=True)


def _present_pit_duration(series: pd.Series) -> pd.Series:
    # Mirrors clean_data._missing_pit(): null and whitespace-only are missing;
    # numeric zero is still a present pit marker.
    blank = series.astype("string").str.strip().eq("").fillna(False)
    return ~(series.isna() | blank)


def cleaning_funnel(raw: pd.DataFrame, outlier_ratio: float = 1.07) -> pd.DataFrame:
    """Count survivors after each clean_data.py filter, in cleaner order."""
    if not math.isfinite(outlier_ratio) or outlier_ratio <= 1:
        raise ValueError("outlier_ratio must be finite and greater than 1")

    d = prepare_raw(raw)
    records: list[dict] = []

    def record(step: str, frame: pd.DataFrame, excluded: int = 0) -> None:
        records.append({"Step": step, "Remaining": len(frame), "Excluded_This_Step": excluded})

    previous = len(d)
    record("Raw laps", d)

    d = d.loc[d["TrackStatusS"].eq("1")].copy()
    record("Green flag (TrackStatus = 1)", d, previous - len(d))

    # Identify pit-entry laps on the green-flag subset. The cleaner infers the
    # pit-out lap as the next LapNumber for the same driver.
    if "PitDuration" in d.columns:
        entry = _present_pit_duration(d["PitDuration"])
        entry_keys = set(
            zip(d.loc[entry, "Driver"], d.loc[entry, "LapNumber"] + 1)
        )
        d = d.loc[~entry].copy()
        record("Exclude in-laps (PitDuration present)", d, int(entry.sum()))

        out_mask = pd.Series(
            [(driver, lap) in entry_keys if pd.notna(driver) and pd.notna(lap) else False
             for driver, lap in zip(d["Driver"], d["LapNumber"])],
            index=d.index,
            dtype=bool,
        )
        d = d.loc[~out_mask].copy()
        record("Exclude inferred out-laps (lap after pit entry)", d, int(out_mask.sum()))
    else:
        record("Exclude in-laps (PitDuration missing; unverified)", d, 0)
        record("Exclude inferred out-laps (PitDuration missing; unverified)", d, 0)

    # Optional checks are present in newer collector variants only.
    for column, expected, label in (("IsAccurate", True, "Accurate laps (IsAccurate = True)"),
                                    ("Deleted", False, "Non-deleted laps (Deleted = False)")):
        if column in d.columns:
            def accepted(v):
                if isinstance(v, str):
                    v = v.strip().lower()
                    return v in ({"true", "1", "1.0"} if expected else {"false", "0", "0.0"})
                return isinstance(v, (bool, Real, np.bool_)) and v == expected
            before = len(d)
            d = d.loc[d[column].map(accepted)].copy()
            record(label, d, before - len(d))

    before = len(d)
    d = d.loc[d["LapTimeSeconds"].gt(0) & np.isfinite(d["LapTimeSeconds"])].copy()
    record("Valid lap time (finite and positive)", d, before - len(d))

    before = len(d)
    d = d.loc[d["CompoundN"].isin(DRY_COMPOUNDS)].copy()
    record("Dry compounds (Soft / Medium / Hard)", d, before - len(d))

    before = len(d)
    valid_tyre = d["TyreLife"].gt(0) & np.isfinite(d["TyreLife"])
    d = d.loc[valid_tyre].copy()
    record("Valid tyre life (finite and positive)", d, before - len(d))

    before = len(d)
    valid_lap = d["LapNumber"].gt(0) & d["LapNumber"].mod(1).eq(0)
    d = d.loc[valid_lap].copy()
    record("Valid lap number (positive integer)", d, before - len(d))

    before = len(d)
    d = d.loc[~d.duplicated(["Driver", "LapNumber"], keep="first")].copy()
    record("Unique Driver + LapNumber", d, before - len(d))

    # Exactly the cleaner's baseline: per Driver + Compound, calculated after
    # all preceding filters and duplicate removal.
    before = len(d)
    medians = d.groupby(["Driver", "CompoundN"], dropna=False)["LapTimeSeconds"].transform("median")
    d = d.loc[d["LapTimeSeconds"].le(medians * outlier_ratio)].copy()
    record(f"Outliers (lap time > {outlier_ratio:.0%} of driver/compound median)", d, before - len(d))

    result = pd.DataFrame(records)
    result["Retained_Percent"] = (
        result["Remaining"] / result.iloc[0]["Remaining"] * 100
        if len(result) and result.iloc[0]["Remaining"] else 0.0
    )
    return result


def fig_filter_funnel(ctx):
    funnel = ctx.funnel
    labels = funnel["Step"].tolist()
    counts = funnel["Remaining"].astype(int).tolist()
    fig_height = max(3.2, 0.38 * len(labels) + 1.0)
    fig, ax = plt.subplots(figsize=(8.2, fig_height))
    y = np.arange(len(labels))
    ax.barh(y, counts, color="#4c72b0", edgecolor="black", linewidth=0.45, height=0.66)
    total = counts[0] if counts else 0
    for i, row in funnel.iterrows():
        pct = (row["Remaining"] / total * 100) if total else 0
        ax.text(row["Remaining"], i, f"  {int(row['Remaining']):,}  ({pct:.1f}%)", va="center", fontsize=7)
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.invert_yaxis()
    ax.set_xlim(0, max(counts or [1]) * 1.25)
    ax.set_xlabel("Remaining laps")
    ax.set_title(f"{ctx.title} - cleaning funnel")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    return fig


def fig_weather(ctx):
    w = ctx.weather
    if w is None or w.empty or "TrackTemp" not in w:
        print("[info] no per-lap TrackTemp data; skipping temperature figure")
        return None
    if "LapNumber" not in w:
        raise ValueError("lap_weather.parquet must contain LapNumber")
    w = w.copy()
    w["LapNumber"] = pd.to_numeric(w["LapNumber"], errors="coerce")
    w["TrackTemp"] = pd.to_numeric(w["TrackTemp"], errors="coerce")
    w = w.sort_values("LapNumber")
    # Export the complete per-lap series, retaining NaN rows to make missing
    # weather coverage explicit in the CSV.
    w[["LapNumber", "TrackTemp"]].to_csv(ctx.out_dir / "tracktemp_series.csv", index=False)
    plotted = w.dropna(subset=["LapNumber", "TrackTemp"])
    if plotted.empty:
        print("[info] TrackTemp column contains no valid values; CSV exported, plot skipped")
        return None
    fig, ax = plt.subplots(figsize=(7.6, 3.2))
    ax.plot(plotted["LapNumber"], plotted["TrackTemp"], color="#d95f02", lw=1.5, marker="o", ms=2.5)
    ax.set_xlabel("Lap number")
    ax.set_ylabel("Track temperature [°C]")
    ax.set_title(f"{ctx.title} - track temperature by lap")
    ax.set_xlim(1, max(ctx.n_laps, int(plotted["LapNumber"].max())))
    fig.tight_layout()
    return fig


def fig_stint_timeline(ctx):
    records = ctx.ground_truth.get("drivers", {})
    ordered = sorted(records.items(), key=lambda item: item[1].get("position", 999))[:3]
    rows = []
    for driver, record in ordered:
        stints = record.get("stints", [])
        if stints:
            rows.append((driver, record.get("position"), stints))
    if not rows:
        print("[info] Ground Truth JSON contains no top-three stints; skipping timeline")
        return None

    fig, ax = plt.subplots(figsize=(7.6, 0.72 * len(rows) + 1.4))
    colors = {"SOFT": "#e8002d", "MEDIUM": "#ffd12e", "HARD": "#ffffff"}
    for i, (driver, position, stints) in enumerate(rows):
        for stint in stints:
            compound = str(stint["compound"]).upper()
            start, end = int(stint["lap_start"]), int(stint["lap_end"])
            width = end - start + 1
            ax.barh(i, width, left=start - 1, height=0.6,
                    color=colors.get(compound, "#9e9e9e"), edgecolor="black", linewidth=0.6)
            ax.text(start - 1 + width / 2, i, f"{compound[0]} {width}",
                    ha="center", va="center", fontsize=7)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([f"P{position}  {driver}" if position is not None else driver
                        for driver, position, _ in rows])
    ax.set_xlim(0, ctx.n_laps)
    ax.set_xticks(range(0, ctx.n_laps + 1, 5))
    ax.set_xlabel("Lap")
    ax.set_title(f"{ctx.title} - official FIA top-three tyre-stint ground truth")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    return fig


def parse_args():
    parser = argparse.ArgumentParser(description="Plot the cleaning funnel, TrackTemp, and official top-three ground truth.")
    parser.add_argument("--circuit", default="monza", choices=CIRCUITS)
    parser.add_argument("--year", type=int, default=2023, choices=YEARS)
    parser.add_argument("--data-dir", default=str(Path(__file__).resolve().parent))
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--formats", nargs="+", default=["png"])
    parser.add_argument("--outlier-ratio", type=float, default=1.07)
    parser.add_argument("--debug", action="store_true")
    return parser.parse_args()


def main():
    args = parse_args()
    circuit, year = args.circuit.lower(), args.year
    title = f"{circuit.replace('_', ' ').title()} GP ({year})"
    data_dir = Path(args.data_dir).resolve()
    folder = data_dir / f"{circuit}_{year}"
    out_dir = Path(args.out_dir).resolve() if args.out_dir else data_dir / "figures" / f"{circuit}_{year}"
    out_dir.mkdir(parents=True, exist_ok=True)

    raw_path = folder / "raw_laps.parquet"
    clean_path = folder / "clean_data.parquet"
    weather_path = folder / "lap_weather.parquet"
    truth_path = folder / f"ground_truth_{circuit}.json"
    for path in (raw_path, clean_path, truth_path):
        if not path.exists():
            sys.exit(f"Missing required input: {path}")

    raw = pd.read_parquet(raw_path)
    clean = pd.read_parquet(clean_path)
    if "LapNumber" not in clean:
        sys.exit("clean_data.parquet must contain LapNumber")
    clean_laps = pd.to_numeric(clean["LapNumber"], errors="coerce").dropna()
    n_laps = int(clean_laps.max()) if not clean_laps.empty else 0
    funnel = cleaning_funnel(raw, args.outlier_ratio)
    funnel.to_csv(out_dir / "cleaning_funnel.csv", index=False)

    weather = pd.read_parquet(weather_path) if weather_path.exists() else None
    if weather is None:
        print(f"[info] {weather_path.name} not found - TrackTemp figure/CSV skipped")

    with truth_path.open(encoding="utf-8") as source:
        ground_truth = json.load(source)
    # Backward compatibility: old JSON files have no position field, but the
    # exporter writes records in finishing order. New files sort explicitly.
    if any("position" not in rec for rec in ground_truth.get("drivers", {}).values()):
        ground_truth["drivers"] = dict(list(ground_truth.get("drivers", {}).items())[:3])

    ctx = SimpleNamespace(title=title, funnel=funnel, weather=weather,
                          ground_truth=ground_truth, n_laps=n_laps, out_dir=out_dir)
    figures = [
        ("fig01_cleaning_funnel", fig_filter_funnel),
        ("fig02_track_temperature", fig_weather),
        ("fig03_official_ground_truth_top3", fig_stint_timeline),
    ]
    for name, make_figure in figures:
        fig = None
        try:
            fig = make_figure(ctx)
            if fig is None:
                continue
            for fmt in args.formats:
                fig.savefig(out_dir / f"{name}.{fmt}", bbox_inches="tight")
            print(f"[ok] {name}")
        except Exception as exc:
            print(f"[{name}] FAILED: {type(exc).__name__}: {exc}")
            if args.debug:
                traceback.print_exc()
        finally:
            if fig is not None:
                plt.close(fig)

    final_funnel_count = int(funnel.iloc[-1]["Remaining"])
    print(f"Cleaning funnel final count: {final_funnel_count}")
    print(f"clean_data.parquet row count: {len(clean)}")
    if final_funnel_count != len(clean):
        print("[warning] Funnel count does not match clean_data.parquet. Check that both use the same cleaner version and outlier ratio.")
    print(f"Saved outputs to {out_dir}")


if __name__ == "__main__":
    main()

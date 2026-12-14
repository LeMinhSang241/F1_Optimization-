from __future__ import annotations

import argparse
from pathlib import Path

import fastf1
import pandas as pd

YEAR = 2023
SUPPORTED_YEARS = (2023, 2024)
SESSION = "Race"
DATA_DIR = Path(__file__).resolve().parent
DEFAULT_CACHE = DATA_DIR / "f1_cache"

CIRCUITS = {
    "monza": {"event": "Italian Grand Prix", "n_laps": 53},
    "silverstone": {"event": "British Grand Prix", "n_laps": 52},
    "bahrain": {"event": "Bahrain Grand Prix", "n_laps": 56},
    "barcelona": {"event": "Spanish Grand Prix", "n_laps": 57},
    "red_bull_ring": {"event": "Austrian Grand Prix", "n_laps": 71},
    "suzuka": {"event": "Japanese Grand Prix", "n_laps": 53},
}

WEATHER_COLUMNS = [
    "Time",
    "AirTemp",
    "Humidity",
    "Rainfall",
    "TrackTemp",
    "WindDirection",
    "WindSpeed",
]
LAP_COLUMNS = ["Driver", "LapNumber", "LapStartTime", "Time", "LapTime"]
MATCH_TOLERANCE = pd.Timedelta(minutes=2)
FALLBACK_LAP_DURATION = pd.Timedelta(seconds=90)


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
def enable_cache(cache_path: Path) -> None:
    """Enable the FastF1 cache, tolerating API differences between versions."""
    cache_path.mkdir(parents=True, exist_ok=True)
    if hasattr(fastf1.Cache, "enable_cache"):
        fastf1.Cache.enable_cache(str(cache_path))
    else:
        fastf1.Cache.configure(cache_dir=str(cache_path))


def load_session(circuit: str, cache_path: Path, year: int = YEAR):
    """Load laps + weather only. Car telemetry is not needed and is slow to load."""
    enable_cache(cache_path)
    session = fastf1.get_session(year, CIRCUITS[circuit]["event"], SESSION)
    session.load(laps=True, telemetry=False, weather=True, messages=False)
    return session


# --------------------------------------------------------------------------- #
# Mapping weather -> laps
# --------------------------------------------------------------------------- #
def build_driver_lap_weather(laps: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    """Attach the nearest weather sample (at the lap midpoint) to every driver-lap."""
    l = laps[LAP_COLUMNS].copy()
    l["LapNumber"] = pd.to_numeric(l["LapNumber"], errors="coerce")

    # FastF1 stores these as elapsed-time values. Normalize explicitly because
    # an all-missing column in a small DataFrame can otherwise be inferred as
    # datetime64, which cannot be subtracted from a Timedelta column.
    for column in ("LapStartTime", "Time", "LapTime"):
        values = l[column]
        if pd.api.types.is_datetime64_any_dtype(values.dtype) and values.isna().all():
            # A column containing only pd.NaT may be inferred as datetime64.
            l[column] = pd.Series(pd.NaT, index=l.index, dtype="timedelta64[ns]")
        else:
            l[column] = pd.to_timedelta(values, errors="coerce")

    # Prefer the recorded start; otherwise infer it from end - lap duration.
    inferred_start = l["Time"] - l["LapTime"]
    start = l["LapStartTime"].combine_first(inferred_start)

    # Prefer the recorded duration; otherwise infer it from end - start.
    inferred_duration = l["Time"] - start
    duration = l["LapTime"].combine_first(inferred_duration)
    duration = duration.fillna(FALLBACK_LAP_DURATION)
    l["LapMid"] = start + duration / 2

    n_no_time = int(l["LapMid"].isna().sum())
    if n_no_time:
        print(f"  [warn] {n_no_time} laps have no usable timestamp and are dropped")
    l = l.dropna(subset=["LapMid", "LapNumber"]).sort_values("LapMid")
    l["LapMid"] = l["LapMid"].astype("timedelta64[ns]")  # pandas 2: keys must share a unit

    w = weather.rename(columns={"Time": "WeatherTime"})
    w["WeatherTime"] = w["WeatherTime"].astype("timedelta64[ns]")
    w = w.sort_values("WeatherTime")
    merged = pd.merge_asof(
        l,
        w,
        left_on="LapMid",
        right_on="WeatherTime",
        direction="nearest",
        tolerance=MATCH_TOLERANCE,
    )
    merged["LapNumber"] = merged["LapNumber"].astype(int)
    merged["Rainfall"] = merged["Rainfall"].astype("float")  # NaN-safe for aggregation

    n_unmatched = int(merged["TrackTemp"].isna().sum())
    if n_unmatched:
        print(f"  [warn] {n_unmatched}/{len(merged)} driver-laps have no weather sample "
              f"within {MATCH_TOLERANCE} (left as NaN, not filled)")
    return merged.sort_values(["Driver", "LapNumber"]).reset_index(drop=True)


def aggregate_per_lap(merged: pd.DataFrame, n_laps: int, smooth: int = 0) -> pd.DataFrame:
    """Collapse driver-level rows to one row per lap number (1..n_laps)."""
    out = (
        merged.groupby("LapNumber")
        .agg(
            TrackTemp=("TrackTemp", "median"),
            AirTemp=("AirTemp", "median"),
            Humidity=("Humidity", "median"),
            WindSpeed=("WindSpeed", "median"),
            Rainfall=("Rainfall", "max"),  # any rain during the lap
            n_drivers=("Driver", "nunique"),
        )
        .reindex(range(1, n_laps + 1))  # make missing laps explicit as NaN rows
        .rename_axis("LapNumber")
        .reset_index()
    )
    out["n_drivers"] = out["n_drivers"].fillna(0).astype(int)
    out["Rainfall"] = out["Rainfall"] > 0
    out["dTrackTemp"] = out["TrackTemp"] - out["TrackTemp"].median()
    if smooth and smooth > 1:
        out["TrackTempSmooth"] = (
            out["TrackTemp"].rolling(smooth, center=True, min_periods=1).median()
        )
    return out


def join_clean_laps(folder: Path, merged: pd.DataFrame) -> Path | None:
    """Write clean_laps_weather.parquet (driver-level weather joined onto clean laps)."""
    clean_path = folder / "clean_laps.parquet"
    if not clean_path.exists():
        print(f"  [info] {clean_path.name} not found - skipping --join-clean")
        return None
    clean = pd.read_parquet(clean_path)
    clean["LapNumber"] = pd.to_numeric(clean["LapNumber"], errors="coerce").astype("Int64")
    cols = ["Driver", "LapNumber", "TrackTemp", "AirTemp", "Humidity", "WindSpeed", "Rainfall"]
    wx = merged[cols].copy()
    wx["LapNumber"] = wx["LapNumber"].astype("Int64")
    joined = clean.merge(wx, on=["Driver", "LapNumber"], how="left", validate="m:1")
    out_path = folder / "clean_laps_weather.parquet"
    joined.to_parquet(out_path, index=False)
    print(f"  clean_laps_weather: {len(joined)} rows, "
          f"{int(joined['TrackTemp'].isna().sum())} without weather -> {out_path.name}")
    return out_path


# --------------------------------------------------------------------------- #
# Pipeline
# --------------------------------------------------------------------------- #
def collect_weather(
    circuit: str = "monza",
    data_dir: Path = DATA_DIR,
    cache_path: Path = DEFAULT_CACHE,
    smooth: int = 0,
    join_clean: bool = False,
    year: int = YEAR,
) -> pd.DataFrame:
    """Collect weather for one circuit and write the session-level and per-lap tables."""
    if year not in SUPPORTED_YEARS:
        raise ValueError(
            f"Unsupported year {year}. Choose from: {', '.join(map(str, SUPPORTED_YEARS))}"
        )
    cfg = CIRCUITS[circuit]
    folder = data_dir / f"{circuit}_{year}"
    folder.mkdir(parents=True, exist_ok=True)

    session = load_session(circuit, cache_path, year=year)
    weather = session.weather_data.loc[:, WEATHER_COLUMNS].copy()
    laps = session.laps

    weather.to_parquet(folder / "weather_telemetry.parquet", index=False)

    merged = build_driver_lap_weather(laps, weather)
    merged.to_parquet(folder / "lap_weather_by_driver.parquet", index=False)

    lap_weather = aggregate_per_lap(merged, cfg["n_laps"], smooth=smooth)
    lap_weather.to_parquet(folder / "lap_weather.parquet", index=False)

    n_missing = int(lap_weather["TrackTemp"].isna().sum())
    print(f"[{circuit.upper()}] {len(weather)} weather samples, "
          f"{len(lap_weather)} laps mapped ({n_missing} without weather)")
    print(f"  TrackTemp {lap_weather['TrackTemp'].min():.1f}-{lap_weather['TrackTemp'].max():.1f} degC, "
          f"median {lap_weather['TrackTemp'].median():.1f} degC; "
          f"rain laps: {int(lap_weather['Rainfall'].sum())}")
    print(f"  -> {folder}")

    if join_clean:
        join_clean_laps(folder, merged)
    return lap_weather


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Collect weather and map it to laps.")
    p.add_argument("--circuit", default="monza", choices=sorted(CIRCUITS) + ["all"])
    p.add_argument("--year", type=int, choices=SUPPORTED_YEARS, default=YEAR)
    p.add_argument("--data-dir", default=str(DATA_DIR), help="Folder containing <circuit>_<year>/")
    p.add_argument("--cache-dir", default=str(DEFAULT_CACHE), help="FastF1 cache folder")
    p.add_argument("--smooth", type=int, default=0,
                   help="Add TrackTempSmooth: centred rolling median over N laps (0 = off)")
    p.add_argument("--join-clean", action="store_true",
                   help="Also write clean_laps_weather.parquet (clean_laps.parquet is not modified)")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    circuits = sorted(CIRCUITS) if args.circuit == "all" else [args.circuit]
    for c in circuits:
        collect_weather(
            circuit=c,
            data_dir=Path(args.data_dir).resolve(),
            cache_path=Path(args.cache_dir).resolve(),
            smooth=args.smooth,
            join_clean=args.join_clean,
            year=args.year,
        )


if __name__ == "__main__":
    main()

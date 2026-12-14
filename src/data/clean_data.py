"""Clean the parquet output produced by collector.py.

The cleaning rules mirror FastF1DataLoader.clean_race_laps(), adapted to the
reduced schema written by collector.py. In particular, collector.py stores a
PitDuration on the pit-entry lap rather than retaining PitInTime/PitOutTime.
The corresponding pit-out lap is therefore inferred as the same driver's
next LapNumber.

Usage:
    python clean_data.py --circuit silverstone --year 2023

By default this reads:
    src/data/<circuit>_<year>/raw_laps.parquet

and writes:
    src/data/<circuit>_<year>/clean_data.parquet
"""

from __future__ import annotations

import argparse
import json
import math
from numbers import Real
from pathlib import Path
from typing import Any

import pandas as pd


SUPPORTED_CIRCUITS = ("monza", "silverstone", "bahrain", "barcelona", "suzuka")
SUPPORTED_YEARS = (2023, 2024)
DEFAULT_DATA_DIR = Path("src") / "data"
DEFAULT_OUTLIER_RATIO = 1.07

# These are the fields emitted by collector.py. Additional columns are allowed
# (for example, IsAccurate/Deleted if a future collector version retains them).
COLLECTOR_COLUMNS = {
    "Driver",
    "LapNumber",
    "LapTime",
    "TyreLife",
    "Compound",
    "TrackStatus",
    "PitDuration",
}


def _seconds(values: pd.Series) -> pd.Series:
    """Convert lap times to seconds; numeric values are already seconds."""

    def convert(value: Any) -> float:
        if isinstance(value, bool):
            return float("nan")
        try:
            if pd.isna(value):
                return float("nan")
            if isinstance(value, Real):
                result = float(value)
            elif isinstance(value, str):
                try:
                    result = float(value.strip())
                except ValueError:
                    result = pd.to_timedelta(value, errors="coerce").total_seconds()
            else:
                result = pd.to_timedelta(value, errors="coerce").total_seconds()
            return result if math.isfinite(result) else float("nan")
        except (ValueError, TypeError, AttributeError, OverflowError):
            return float("nan")

    return pd.Series(
        [convert(value) for value in values], index=values.index, dtype=float
    )


def _flag(value: Any, expected: bool) -> bool:
    """Interpret bool-like values using the loader's accepted representations."""
    if isinstance(value, str):
        value = value.strip().lower()
        accepted = {"true", "1", "1.0"} if expected else {"false", "0", "0.0"}
        return value in accepted
    return isinstance(value, (bool, Real)) and value == expected


def _green(value: Any) -> bool:
    """Keep only the exact green TrackStatus value (1)."""
    if isinstance(value, str):
        return value.strip() in {"1", "1.0"}
    return isinstance(value, Real) and not isinstance(value, bool) and value == 1


def _missing_pit(values: pd.Series) -> pd.Series:
    """Treat null and whitespace-only pit fields as missing; zero is present."""
    blank = values.astype("string").str.strip().eq("").fillna(False)
    return values.isna() | blank


def _inferred_pit_laps(frame: pd.DataFrame) -> pd.Series:
    """Identify pit-entry rows and their following same-driver lap.

    collector.py assigns PitDuration to the pit-entry row. FastF1's PitOutTime
    belongs to the next lap, so that next lap is also excluded to reproduce the
    loader's non-pit filter as closely as the reduced collector schema permits.
    """
    entry_mask = ~_missing_pit(frame["PitDuration"])
    lap_numbers = pd.to_numeric(frame["LapNumber"], errors="coerce")

    pit_out_keys: set[tuple[Any, int]] = set()
    for driver, lap_number, is_entry in zip(
        frame["Driver"], lap_numbers, entry_mask
    ):
        if not is_entry or pd.isna(driver) or pd.isna(lap_number):
            continue
        number = float(lap_number)
        if math.isfinite(number) and number > 0 and number.is_integer():
            pit_out_keys.add((driver, int(number) + 1))

    inferred_out_mask = pd.Series(
        [
            False
            if pd.isna(driver) or pd.isna(lap_number)
            else (driver, int(lap_number)) in pit_out_keys
            if math.isfinite(float(lap_number)) and float(lap_number).is_integer()
            else False
            for driver, lap_number in zip(frame["Driver"], lap_numbers)
        ],
        index=frame.index,
        dtype=bool,
    )
    return entry_mask | inferred_out_mask


def clean_race_laps(
    laps_df: pd.DataFrame,
    *,
    outlier_ratio: float = DEFAULT_OUTLIER_RATIO,
    return_report: bool = False,
):
    """Return cleaned race laps and optionally a report.

    Cleaning mirrors FastF1DataLoader.clean_race_laps(). Since collector.py
    writes a reduced table, pit laps are inferred from PitDuration and the
    following lap, while IsAccurate/Deleted checks are applied only when those
    optional columns are present.
    """
    if not isinstance(laps_df, pd.DataFrame):
        raise ValueError("laps_df must be a pandas DataFrame")

    missing_columns = COLLECTOR_COLUMNS - set(laps_df.columns)
    if missing_columns:
        raise ValueError(
            "Input does not match the collector parquet schema; missing columns: "
            + ", ".join(sorted(missing_columns))
        )

    if (
        isinstance(outlier_ratio, bool)
        or not isinstance(outlier_ratio, Real)
        or not math.isfinite(outlier_ratio)
        or outlier_ratio <= 1
    ):
        raise ValueError("outlier_ratio must be finite and greater than 1")

    result = laps_df.copy(deep=True)
    report: dict[str, Any] = {
        "input_count": len(result),
        "output_count": 0,
        "status": "cleaned",
        "checks": {},
        "excluded_counts": {},
        "warnings": [],
        "outlier_ratio": float(outlier_ratio),
        "time_unit": "seconds",
    }

    def exclude(mask: pd.Series, reason: str) -> None:
        nonlocal result
        keep = mask.fillna(False).astype(bool)
        report["excluded_counts"][reason] = int((~keep).sum())
        result = result.loc[keep].copy()

    def missing(check: str, columns: list[str]) -> None:
        report["checks"][check] = "unverified_missing_columns"
        report["warnings"].append(
            f"{check} not verified; missing {', '.join(columns)}"
        )

    # 1. Keep laps run under exact green-flag track status.
    exclude(result["TrackStatus"].map(_green), "non_green_or_unknown_status")
    report["checks"]["green_track"] = "applied_exact_green_only"

    # 2. Remove pit-entry and inferred pit-out laps. The raw PitInTime/PitOutTime
    # columns are not part of collector.py's output, so PitDuration is used.
    if {"PitInTime", "PitOutTime"}.issubset(result.columns):
        for column in ("PitInTime", "PitOutTime"):
            exclude(_missing_pit(result[column]), column)
        report["checks"]["non_pit"] = "applied_using_pit_timestamps"
    elif "PitDuration" in result and {"Driver", "LapNumber"}.issubset(result.columns):
        pit_lap_mask = _inferred_pit_laps(result)
        exclude(~pit_lap_mask, "pit_entry_or_inferred_pit_out")
        report["checks"]["non_pit"] = (
            "applied_using_PitDuration_and_inferred_following_lap"
        )
        report["warnings"].append(
            "Pit-out laps are inferred as the next LapNumber after a non-null "
            "PitDuration. A pit entry with no computed PitDuration cannot be "
            "identified from collector output."
        )
    else:
        missing("non_pit", ["PitDuration", "Driver", "LapNumber"])

    # 3. Apply the loader's optional accuracy/deletion checks when available.
    for column, expected in (("IsAccurate", True), ("Deleted", False)):
        if column in result:
            exclude(
                result[column].map(lambda value: _flag(value, expected)),
                column,
            )
            report["checks"][column] = "applied"
        else:
            missing(column, [column])

    # 4. Lap time: convert to seconds and keep finite positive values.
    result["LapTimeSeconds"] = _seconds(result["LapTime"])
    valid_lap_time = (
        result["LapTimeSeconds"].gt(0)
        & result["LapTimeSeconds"].map(math.isfinite)
    )
    exclude(valid_lap_time, "invalid_lap_time")

    # 5. Keep only dry compounds.
    result["Compound"] = (
        result["Compound"].astype("string").str.strip().str.title()
    )
    exclude(
        result["Compound"].isin(["Soft", "Medium", "Hard"]),
        "unknown_or_non_dry_compound",
    )

    # 6. Tyre life must be a finite positive number.
    result["TyreLife"] = pd.to_numeric(result["TyreLife"], errors="coerce")
    valid_tyre_life = result["TyreLife"].map(
        lambda value: isinstance(value, Real)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
        and value > 0
    )
    exclude(valid_tyre_life, "invalid_tyre_life")

    # 7. Lap number must be a positive integer.
    result["LapNumber"] = pd.to_numeric(result["LapNumber"], errors="coerce")
    valid_lap_number = (
        result["LapNumber"].gt(0)
        & result["LapNumber"].mod(1).eq(0)
    )
    exclude(valid_lap_number, "invalid_lap_number")

    # 8. Keep the first row for each driver/lap combination.
    exclude(
        ~result.duplicated(["Driver", "LapNumber"], keep="first"),
        "duplicate_driver_lap",
    )
    report["checks"]["duplicate_driver_lap"] = "applied_keep_first"

    # 9. Exclude laps exceeding the per-driver/compound median by the ratio.
    groups = ["Driver", "Compound"]
    baseline = result.groupby(groups, dropna=False)["LapTimeSeconds"].transform(
        "median"
    )
    exclude(
        result["LapTimeSeconds"].le(baseline * outlier_ratio),
        "above_group_median_cutoff",
    )
    report["checks"]["outlier"] = {
        "method": "upper_group_median_ratio",
        "groups": groups,
    }

    report["output_count"] = len(result)
    report["status"] = (
        "empty"
        if result.empty
        else "partial"
        if report["warnings"]
        else "cleaned"
    )
    if result.empty:
        report["warnings"].append(
            "No laps passed the declared filters; do not fit an empty table."
        )

    return (result, report) if return_report else result


def process_circuit_year(
    circuit: str,
    year: int,
    *,
    data_dir: Path = DEFAULT_DATA_DIR,
    input_path: Path | None = None,
    output_path: Path | None = None,
    outlier_ratio: float = DEFAULT_OUTLIER_RATIO,
) -> tuple[pd.DataFrame, dict[str, Any], Path]:
    """Read collector output, clean it, and write clean_data.parquet."""
    circuit_key = circuit.strip().lower().replace(" ", "_").replace("-", "_")
    if circuit_key not in SUPPORTED_CIRCUITS:
        raise ValueError(
            f"Unsupported circuit {circuit!r}. Choose from: "
            f"{', '.join(SUPPORTED_CIRCUITS)}"
        )
    if isinstance(year, bool) or year not in SUPPORTED_YEARS:
        raise ValueError(
            f"Unsupported year {year!r}. Choose from: "
            f"{', '.join(map(str, SUPPORTED_YEARS))}"
        )

    folder = data_dir / f"{circuit_key}_{year}"
    source = input_path or folder / "raw_laps.parquet"
    destination = output_path or folder / "clean_data.parquet"

    if not source.is_file():
        raise FileNotFoundError(
            f"Collector output not found: {source}. Run collector.py first."
        )

    try:
        raw_laps = pd.read_parquet(source)
    except ImportError as error:
        raise RuntimeError(
            "Parquet support requires pyarrow or fastparquet; install pyarrow "
            "with `pip install pyarrow`."
        ) from error

    clean_laps, report = clean_race_laps(
        raw_laps, outlier_ratio=outlier_ratio, return_report=True
    )

    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        clean_laps.to_parquet(destination, index=False)
    except ImportError as error:
        raise RuntimeError(
            "Parquet support requires pyarrow or fastparquet; install pyarrow "
            "with `pip install pyarrow`."
        ) from error
    return clean_laps, report, destination


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Clean a collector.py race-lap parquet file."
    )
    parser.add_argument(
        "--circuit",
        required=True,
        choices=SUPPORTED_CIRCUITS,
        help="Circuit folder to process.",
    )
    parser.add_argument(
        "--year",
        required=True,
        type=int,
        choices=SUPPORTED_YEARS,
        help="Season year to process.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Parent directory containing <circuit>_<year> folders (default: src/data).",
    )
    parser.add_argument(
        "--input",
        type=Path,
        help="Optional override for the input raw_laps.parquet path.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional override for the output clean_data.parquet path.",
    )
    parser.add_argument(
        "--outlier-ratio",
        type=float,
        default=DEFAULT_OUTLIER_RATIO,
        help="Maximum lap time as a multiple of the driver/compound median (default: 1.07).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    clean_laps, report, output_path = process_circuit_year(
        args.circuit,
        args.year,
        data_dir=args.data_dir,
        input_path=args.input,
        output_path=args.output,
        outlier_ratio=args.outlier_ratio,
    )

    print(f"Wrote {len(clean_laps)} clean laps to {output_path}")
    print(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    main()

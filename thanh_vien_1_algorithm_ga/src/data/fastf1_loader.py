"""Optional FastF1 timing/telemetry access and auditable, offline cleaning.

Importing this module or constructing a loader needs neither FastF1 nor pandas
and creates no directories. They are imported only by operations needing them.
Timing-derived pit loss is an estimate, never a measured/calibrated constant.
"""

from copy import deepcopy
import hashlib
import importlib
import math
from numbers import Integral, Real
from pathlib import Path
from statistics import median
from typing import TYPE_CHECKING
from urllib.parse import quote

if TYPE_CHECKING:
    import pandas as pd


def _pandas():
    try:
        return importlib.import_module("pandas")
    except ImportError as error:
        raise RuntimeError("Lap-table operations require pandas; install f1-optimization-lab[data].") from error


def _seconds(values):
    """Timedeltas/time strings -> seconds; numeric input is explicitly seconds."""
    pd = _pandas()

    def convert(value):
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

    # Explicit float Series also handles empty/all-missing timedelta columns.
    return pd.Series([convert(value) for value in values], index=values.index, dtype=float)


def _flag(value, expected):
    if isinstance(value, str):
        value = value.strip().lower()
        return value in ({"true", "1", "1.0"} if expected else {"false", "0", "0.0"})
    return isinstance(value, (bool, Real)) and value == expected


def _green(value):
    if isinstance(value, str):
        return value.strip() in {"1", "1.0"}
    return isinstance(value, Real) and not isinstance(value, bool) and value == 1


def _missing_pit(values):
    # Empty fields in CSV exports are missing; timestamp zero remains a pit flag.
    return values.replace(r"^\s*$", None, regex=True).isna()


class FastF1DataLoader:
    """Lazy optional provider with DataFrame-compatible legacy return values.

    Reports are stored in DataFrame.attrs and last_*_report. DataFrame inputs
    are copied; cached/raw timing and historical model artifacts are untouched.
    """

    def __init__(self, cache_dir: str = "data/cache_fastf1"):
        self.cache_dir = str(cache_dir)
        self._fastf1 = None
        self._cache_enabled = False
        self.last_load_report = None
        self.last_cleaning_report = None
        self.last_pit_loss_report = None

    def _provider(self):
        if self._fastf1 is None:
            try:
                self._fastf1 = importlib.import_module("fastf1")
            except ImportError as error:
                raise RuntimeError(
                    "FastF1 is optional and not installed; install f1-optimization-lab[data] "
                    "or pass a saved pandas lap table to clean_race_laps().") from error
        if not self._cache_enabled:
            Path(self.cache_dir).mkdir(parents=True, exist_ok=True)
            self._fastf1.Cache.enable_cache(self.cache_dir)
            self._cache_enabled = True
        return self._fastf1

    def _session(self, year, race_name, *, telemetry):
        if isinstance(year, bool) or not isinstance(year, Integral) or year < 1950:
            raise ValueError("year must be an integer >= 1950")
        if not isinstance(race_name, str) or not race_name.strip():
            raise ValueError("race_name must be a nonempty FastF1 race identifier")
        provider = self._provider()
        session = provider.get_session(int(year), race_name.strip(), "R")
        session.load(telemetry=telemetry, laps=True, weather=not telemetry)
        return provider, session

    @staticmethod
    def _provenance(provider, year, race_name, frame, *, kind, **selection):
        # Content hash identifies this table, not an upstream verified revision.
        serialized = frame.to_json(orient="split", date_unit="ns", date_format="iso")
        checksum = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        return {"source": f"fastf1://{int(year)}/{quote(race_name.strip(), safe='')}/R",
                "quality": "telemetry_derived", "provider": "FastF1",
                "provider_version": getattr(provider, "__version__", "unknown"),
                "data_kind": kind, "table_checksum_sha256": checksum,
                "selection": selection,
                "assumptions": ["Timing/telemetry data is not a tyre-model fit or verified track centerline.",
                                "Raw provider channels/units are retained; no coordinate calibration is inferred."],
                "license": "Provider/source terms must be checked for the intended use."}

    def load_race_laps(self, year: int, race_name: str) -> "pd.DataFrame":
        provider, session = self._session(year, race_name, telemetry=False)
        result = session.laps.copy()
        result.attrs["provenance"] = self._provenance(
            provider, year, race_name, result, kind="race_lap_timing")
        self.last_load_report = deepcopy(result.attrs["provenance"])
        return result

    def load_lap_telemetry(self, year: int, race_name: str, driver: str,
                           lap_number: int | None = None) -> "pd.DataFrame":
        """Return uncalibrated provider telemetry for a selected (or fastest) lap.

        No smoothing, SI conversion or centerline/map inference is performed.
        """
        if not isinstance(driver, str) or not driver.strip():
            raise ValueError("driver must be a nonempty FastF1 driver identifier")
        if lap_number is not None and (isinstance(lap_number, bool)
                or not isinstance(lap_number, Integral) or lap_number < 1):
            raise ValueError("lap_number must be a positive integer")
        provider, session = self._session(year, race_name, telemetry=True)
        laps = session.laps.pick_drivers(driver.strip())
        if lap_number is None:
            lap = laps.pick_fastest()
        else:
            selected = laps.pick_laps(int(lap_number))
            if len(selected) != 1:
                raise ValueError("selected driver/lap must identify exactly one timing row")
            lap = selected.iloc[0]
        if lap is None:
            raise ValueError("no valid lap available for this driver")
        result = lap.get_telemetry().copy()
        if result.empty:
            raise ValueError("selected lap has no telemetry")
        selected_number = lap_number
        if selected_number is None and hasattr(lap, "get"):
            candidate = lap.get("LapNumber")
            if isinstance(candidate, Real) and math.isfinite(candidate) and candidate >= 1 and int(candidate) == candidate:
                selected_number = int(candidate)
        result.attrs["provenance"] = self._provenance(provider, year, race_name, result,
            kind="single_lap_raw_telemetry", driver=driver.strip(),
            lap_number=int(selected_number) if selected_number is not None else None,
            selection_method="explicit_lap" if lap_number is not None else "fastest_available")
        self.last_load_report = deepcopy(result.attrs["provenance"])
        return result

    def clean_race_laps(self, laps_df: "pd.DataFrame", *, outlier_ratio: float = 1.07,
                        return_report: bool = False):
        """Filter known dry, green, non-pit laps without mutating the input.

        Missing optional flags are disclosed as unverified, not assumed clean.
        The upper outlier cutoff is per driver/compound median where available.
        Numeric LapTime is interpreted as seconds; timedeltas are also accepted.
        """
        pd = _pandas()
        if not isinstance(laps_df, pd.DataFrame):
            raise ValueError("laps_df must be a pandas DataFrame")
        required = {"LapTime", "Compound", "TyreLife"}
        if required - set(laps_df.columns):
            raise ValueError(f"lap table missing required columns: {sorted(required - set(laps_df.columns))}")
        if isinstance(outlier_ratio, bool) or not isinstance(outlier_ratio, Real) or not math.isfinite(outlier_ratio) or outlier_ratio <= 1:
            raise ValueError("outlier_ratio must be finite and greater than 1")
        result = laps_df.copy(deep=True)
        report = {"input_count": len(result), "output_count": 0, "status": "cleaned",
                  "checks": {}, "excluded_counts": {}, "warnings": [],
                  "outlier_ratio": float(outlier_ratio), "time_unit": "seconds"}

        def exclude(mask, reason):
            nonlocal result
            keep = mask.fillna(False).astype(bool)
            report["excluded_counts"][reason] = int((~keep).sum())
            result = result.loc[keep].copy()

        def missing(check, columns):
            report["checks"][check] = "unverified_missing_columns"
            report["warnings"].append(f"{check} not verified; missing {', '.join(columns)}")

        if "TrackStatus" in result:
            exclude(result["TrackStatus"].map(_green), "non_green_or_unknown_status")
            report["checks"]["green_track"] = "applied_exact_green_only"
        else:
            missing("green_track", ["TrackStatus"])
        pit_columns = [name for name in ("PitInTime", "PitOutTime") if name in result]
        for name in pit_columns:
            exclude(_missing_pit(result[name]), name)
        if len(pit_columns) == 2:
            report["checks"]["non_pit"] = "applied"
        else:
            missing("non_pit", [name for name in ("PitInTime", "PitOutTime") if name not in result])
        for column, expected in (("IsAccurate", True), ("Deleted", False)):
            if column in result:
                exclude(result[column].map(lambda value: _flag(value, expected)), column)
                report["checks"][column] = "applied"
            else:
                missing(column, [column])
        result["LapTimeSeconds"] = _seconds(result["LapTime"])
        exclude(result["LapTimeSeconds"].gt(0) & result["LapTimeSeconds"].map(math.isfinite), "invalid_lap_time")
        result["Compound"] = result["Compound"].astype("string").str.strip().str.title()
        exclude(result["Compound"].isin(["Soft", "Medium", "Hard"]), "unknown_or_non_dry_compound")
        result["TyreLife"] = pd.to_numeric(result["TyreLife"], errors="coerce")
        exclude(result["TyreLife"].map(lambda x: isinstance(x, Real) and not isinstance(x, bool)
                                     and math.isfinite(float(x)) and x > 0), "invalid_tyre_life")
        if "LapNumber" in result:
            result["LapNumber"] = pd.to_numeric(result["LapNumber"], errors="coerce")
            numbers = result["LapNumber"]
            exclude(numbers.gt(0) & numbers.mod(1).eq(0), "invalid_lap_number")
        if "Driver" in result and "LapNumber" in result:
            exclude(~result.duplicated(["Driver", "LapNumber"], keep="first"), "duplicate_driver_lap")
            report["checks"]["duplicate_driver_lap"] = "applied_keep_first"
        else:
            missing("duplicate_driver_lap", [c for c in ("Driver", "LapNumber") if c not in result])
        groups = [name for name in ("Driver", "Compound") if name in result]
        baseline = result.groupby(groups, dropna=False)["LapTimeSeconds"].transform("median")
        exclude(result["LapTimeSeconds"].le(baseline * outlier_ratio), "above_group_median_cutoff")
        report["checks"]["outlier"] = {"method": "upper_group_median_ratio", "groups": groups}
        report["output_count"] = len(result)
        report["status"] = "empty" if result.empty else ("partial" if report["warnings"] else "cleaned")
        if result.empty:
            report["warnings"].append("No laps passed the declared filters; do not fit an empty table.")
        result.attrs = deepcopy(laps_df.attrs)
        result.attrs.setdefault("provenance", {"source": "caller:lap_table", "quality": "legacy_unverified"})
        result.attrs["cleaning_report"] = deepcopy(report)
        self.last_cleaning_report = deepcopy(report)
        return (result, report) if return_report else result

    def calculate_pit_loss(self, laps_df: "pd.DataFrame", *, return_report: bool = False,
                           fallback: float | None = None):
        """Estimate median in/out-lap excess using adjacent same-driver pairs.

        This is a timing proxy: (in + out) - 2 * median clean driver lap. It
        confounds tyre/fuel/traffic/race evolution and is NOT directly measured
        pit-lane transit. No clipping or silent 22-second default is applied.
        Insufficient samples return NaN (legacy float form) or a report with a
        null estimate. An explicitly requested fallback is always labelled.
        """
        pd = _pandas()
        if not isinstance(laps_df, pd.DataFrame):
            raise ValueError("laps_df must be a pandas DataFrame")
        if fallback is not None and (isinstance(fallback, bool) or not isinstance(fallback, Real)
                or not math.isfinite(fallback) or fallback < 0):
            raise ValueError("fallback must be a finite nonnegative number or None")
        report = {"status": "insufficient_data", "pit_loss_s": None, "estimated_pit_loss_s": None,
                  "quality": "estimated", "method": "adjacent_driver_in_out_excess_over_clean_median",
                  "sample_count": 0, "candidate_pair_count": 0, "rejected_nonpositive_count": 0,
                  "samples": [], "warnings": [], "fallback_used": False,
                  "provenance": deepcopy(laps_df.attrs.get("provenance", {
                      "source": "caller:lap_table", "quality": "legacy_unverified"})),
                  "assumptions": [
                      "Paired in/out laps must be adjacent and from the same driver.",
                      "Baseline is the median retained clean lap of that driver, not a causal counterfactual.",
                      "Tyre pace, fuel, traffic, weather and race evolution may bias this uncalibrated proxy.",
                      "No clipping or fixed pit-loss constant is inferred from missing evidence."]}

        def finish():
            if report["pit_loss_s"] is None and fallback is not None:
                report.update(status="fallback", pit_loss_s=float(fallback), fallback_used=True)
                report["warnings"].append("Explicit caller fallback used; not a data-derived estimate.")
            self.last_pit_loss_report = deepcopy(report)
            if return_report:
                return report
            return float("nan") if report["pit_loss_s"] is None else float(report["pit_loss_s"])

        driver_column = "Driver" if "Driver" in laps_df else "DriverNumber"
        required = {"LapTime", "Compound", "TyreLife", "LapNumber", driver_column,
                    "PitInTime", "PitOutTime"}
        if required - set(laps_df.columns):
            report["warnings"].append(f"Cannot pair pits; missing {sorted(required - set(laps_df.columns))}")
            return finish()
        table = laps_df.copy(deep=True)
        if driver_column != "Driver":
            table["Driver"] = table[driver_column]
        table["LapTimeSeconds"] = _seconds(table["LapTime"])
        table["LapNumber"] = pd.to_numeric(table["LapNumber"], errors="coerce")
        clean, cleaning = self.clean_race_laps(table, return_report=True)
        report["baseline_cleaning_report"] = cleaning
        report["warnings"].extend(cleaning["warnings"])
        if clean.empty:
            report["warnings"].append("No clean flying laps available for a pit-loss baseline.")
            return finish()
        baselines = clean.groupby("Driver", dropna=False)["LapTimeSeconds"].median()
        table = table.loc[table["Driver"].notna() & table["LapNumber"].gt(0)
                          & table["LapNumber"].mod(1).eq(0)
                          & table["LapTimeSeconds"].gt(0)].copy()
        table = table.loc[table["LapTimeSeconds"].map(math.isfinite)]
        ambiguous = table.duplicated(["Driver", "LapNumber"], keep=False)
        if ambiguous.any():
            report["warnings"].append(f"Excluded {int(ambiguous.sum())} ambiguous duplicate timing rows.")
            table = table.loc[~ambiguous].copy()
        table["_in"] = ~_missing_pit(table["PitInTime"])
        table["_out"] = ~_missing_pit(table["PitOutTime"])
        if "TrackStatus" in table:
            table = table.loc[table["TrackStatus"].map(_green)]
        # FastF1 commonly marks pit laps inaccurate, so IsAccurate is only a
        # flying-baseline filter. Deleted timing remains unsuitable for pairing.
        if "Deleted" in table:
            table = table.loc[table["Deleted"].map(lambda value: _flag(value, False))]
        for driver, rows in table.groupby("Driver", dropna=False):
            if driver not in baselines.index:
                continue
            by_lap = {int(row["LapNumber"]): row for _, row in rows.iterrows()}
            for number, in_lap in by_lap.items():
                out_lap = by_lap.get(number + 1)
                if (not in_lap["_in"] or in_lap["_out"] or out_lap is None
                        or not out_lap["_out"] or out_lap["_in"]):
                    continue
                report["candidate_pair_count"] += 1
                baseline = float(baselines.loc[driver])
                estimate = float(in_lap["LapTimeSeconds"] + out_lap["LapTimeSeconds"] - 2 * baseline)
                if not math.isfinite(estimate) or estimate <= 0:
                    report["rejected_nonpositive_count"] += 1
                    continue
                report["samples"].append({"driver": str(driver), "in_lap": number, "out_lap": number + 1,
                    "in_lap_time_s": float(in_lap["LapTimeSeconds"]),
                    "out_lap_time_s": float(out_lap["LapTimeSeconds"]),
                    "baseline_lap_time_s": baseline, "estimated_loss_s": estimate})
        report["sample_count"] = len(report["samples"])
        if report["samples"]:
            estimate = float(median(sample["estimated_loss_s"] for sample in report["samples"]))
            report.update(status="estimated", pit_loss_s=estimate, estimated_pit_loss_s=estimate)
            if len(report["samples"]) < 3:
                report["warnings"].append("Fewer than three paired stops; estimate has weak sampling support.")
        else:
            report["warnings"].append("No valid positive adjacent same-driver pit pair with a clean baseline.")
        return finish()

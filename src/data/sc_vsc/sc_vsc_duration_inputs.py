"""Prepare SC/VSC duration inputs for downstream Monte Carlo work.

This module does NOT implement a Monte Carlo simulation. It exports completed
SC/VSC duration observations and a separate audit of censored/incomplete events.

Expected inputs (from sc_vsc_cleaner.py):
  sc_vsc_events.parquet
  race_sc_vsc_summary.parquet  (optional for this duration-only export)

Example:
  python sc_vsc_duration_inputs.py \
      --input-dir src/data/sc_vsc_data/processed \
      --output-dir src/data/sc_vsc_data/distributions

Only EventCompleteness == 'complete' rows with finite, non-negative
DurationSeconds are included in the duration sample files. Completed events
are retained even when another event in the same race was censored.
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import numpy as np
import pandas as pd

DEFAULT_INPUT_DIR = Path("src") / "data" / "sc_vsc_data" / "processed"
DEFAULT_OUTPUT_DIR = Path("src") / "data" / "sc_vsc_data" / "distributions"

REQUIRED_COLUMNS = {
    "Year", "RoundNumber", "EventName", "RaceId", "Type",
    "DurationSeconds", "EventCompleteness",
}
IDENTITY_COLUMNS = [
    "Year", "RoundNumber", "EventName", "RaceId", "Country", "Location",
    "EventNumber", "Type", "StartTime", "EndTime", "DurationSeconds",
]


def _duration_quality(events: pd.DataFrame) -> pd.Series:
    duration = pd.to_numeric(events["DurationSeconds"], errors="coerce")
    return duration.notna() & np.isfinite(duration) & duration.ge(0)


def prepare_duration_inputs(
    input_dir: Path = DEFAULT_INPUT_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    event_path = input_dir / "sc_vsc_events.parquet"
    if not event_path.is_file():
        raise FileNotFoundError(f"Cleaned event file not found: {event_path}")

    events = pd.read_parquet(event_path)
    missing = REQUIRED_COLUMNS.difference(events.columns)
    if missing:
        raise ValueError(f"Event file is missing required columns: {sorted(missing)}")

    events = events.copy()
    events["DurationSeconds"] = pd.to_numeric(events["DurationSeconds"], errors="coerce")
    events["Type"] = events["Type"].astype("string").str.upper()
    events["EventCompleteness"] = events["EventCompleteness"].astype("string").str.lower()

    invalid_type = ~events["Type"].isin(["SC", "VSC"])
    if invalid_type.any():
        logging.warning("Excluding %d rows with unsupported intervention types", int(invalid_type.sum()))

    duration_ok = _duration_quality(events)
    complete = events["EventCompleteness"].eq("complete")
    valid = complete & duration_ok & ~invalid_type

    # Keep the full valid observation and its provenance fields for downstream use.
    sample_columns = [c for c in IDENTITY_COLUMNS if c in events.columns]
    samples = events.loc[valid, sample_columns].copy()
    samples = samples.sort_values(["Year", "RoundNumber", "EventNumber"], kind="stable")

    # Preserve all excluded rows, with an explicit reason, rather than deleting them.
    audit = events.loc[~valid].copy()
    reasons: list[str] = []
    for idx in audit.index:
        row_reasons = []
        if invalid_type.loc[idx]:
            row_reasons.append("unsupported_type")
        if not complete.loc[idx]:
            row_reasons.append(f"event_completeness_{audit.at[idx, 'EventCompleteness']}")
        if not duration_ok.loc[idx]:
            row_reasons.append("duration_missing_or_invalid")
        reasons.append(";".join(row_reasons) or "excluded")
    audit["ExclusionReason"] = reasons

    # Descriptive statistics only; no parametric distribution is fitted here.
    summary_rows = []
    for kind in ("SC", "VSC"):
        values = samples.loc[samples["Type"].eq(kind), "DurationSeconds"].dropna()
        summary_rows.append({
            "Type": kind,
            "SampleSize": int(values.size),
            "MeanSeconds": values.mean() if not values.empty else np.nan,
            "StdSeconds": values.std(ddof=1) if values.size > 1 else np.nan,
            "MinSeconds": values.min() if not values.empty else np.nan,
            "P25Seconds": values.quantile(0.25) if not values.empty else np.nan,
            "MedianSeconds": values.median() if not values.empty else np.nan,
            "P75Seconds": values.quantile(0.75) if not values.empty else np.nan,
            "P90Seconds": values.quantile(0.90) if not values.empty else np.nan,
            "MaxSeconds": values.max() if not values.empty else np.nan,
        })
    summary = pd.DataFrame(summary_rows)

    output_dir.mkdir(parents=True, exist_ok=True)
    samples.to_csv(output_dir / "sc_vsc_duration_samples.csv", index=False)
    summary.to_csv(output_dir / "sc_vsc_duration_summary.csv", index=False)
    audit.to_csv(output_dir / "sc_vsc_duration_exclusions_audit.csv", index=False)

    logging.info(
        "Exported %d completed duration samples (%d SC, %d VSC); %d excluded/audited rows",
        len(samples), int(samples["Type"].eq("SC").sum()),
        int(samples["Type"].eq("VSC").sum()), len(audit),
    )
    return samples, summary, audit


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export completed SC/VSC duration observations for downstream modelling."
    )
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--log-level", choices=("DEBUG", "INFO", "WARNING", "ERROR"), default="INFO")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=getattr(logging, args.log_level), format="%(asctime)s %(levelname)s %(message)s")
    samples, summary, audit = prepare_duration_inputs(args.input_dir, args.output_dir)
    print(f"Exported {len(samples)} completed duration samples; audited {len(audit)} excluded rows.")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()

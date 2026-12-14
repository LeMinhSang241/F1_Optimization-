"""Collect raw F1 race-control and track-status data for SC/VSC analysis.

The collector deliberately preserves source observations rather than trying to
classify complete SC/VSC interventions. Event pairing and duration estimation
belong in the downstream cleaner.

Example:
    python sc_vsc_collector.py --start-year 2020 --end-year 2025
    python sc_vsc_collector.py --start-year 2020 --end-year 2025 --output-dir src/data/sc_vsc_data/raw

Outputs:
    race_control_messages.parquet
    track_status.parquet
    collection_report.csv

Requires FastF1 and a Parquet engine (recommended: pyarrow).
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

import fastf1
import pandas as pd


DEFAULT_START_YEAR = 2020
DEFAULT_END_YEAR = pd.Timestamp.now().year
DEFAULT_CACHE_PATH = Path("src") / "data" / "f1_cache"
DEFAULT_OUTPUT_DIR = Path("src") / "data" / "sc_vsc_data" / "raw"

RACE_CONTROL_COLUMNS = [
    "Year", "RoundNumber", "EventName", "Country", "Location",
    "Session", "RaceId", "Time", "Category", "Message", "Status",
    "Flag", "Scope", "Sector", "RacingNumber", "Lap",
]
TRACK_STATUS_COLUMNS = [
    "Year", "RoundNumber", "EventName", "Country", "Location",
    "Session", "RaceId", "Time", "Status", "Message",
]


def _text(value: Any) -> str | None:
    """Convert optional schedule metadata to a clean string."""
    if value is None or pd.isna(value):
        return None
    return str(value)


def _event_metadata(year: int, event: pd.Series) -> dict[str, Any]:
    event_name = str(event["EventName"])
    round_number = int(event["RoundNumber"])
    country = _text(event.get("Country"))
    location = _text(event.get("Location"))
    return {
        "Year": year,
        "RoundNumber": round_number,
        "EventName": event_name,
        "Country": country,
        "Location": location,
        "Session": "Race",
        "RaceId": f"{year}_{round_number:02d}_{event_name}",
    }


def _records_with_metadata(
    frame: pd.DataFrame | None,
    metadata: dict[str, Any],
    columns: list[str],
) -> pd.DataFrame:
    """Add race identity to a FastF1 table while retaining its source fields."""
    if frame is None or frame.empty:
        return pd.DataFrame(columns=columns)

    result = frame.copy()
    for key, value in metadata.items():
        result[key] = value

    # Preserve FastF1's native Time dtype. Depending on the source table and
    # FastF1/pandas version, Time may be a Timedelta or datetime64 column.
    # Blindly applying pd.to_timedelta() to datetime64 raises TypeError and
    # would also destroy the meaning of an absolute timestamp.
    # The downstream cleaner can normalize each source consistently after
    # inspecting the actual dtype and session metadata.
    for column in columns:
        if column not in result.columns:
            result[column] = pd.NA

    return result[columns]


def collect_race(
    year: int,
    event: pd.Series,
    *,
    cache_path: Path = DEFAULT_CACHE_PATH,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Load one Grand Prix race and return raw race-control and track-status rows."""
    metadata = _event_metadata(year, event)

    session = fastf1.get_session(year, metadata["RoundNumber"], "R")
    session.load(
        laps=True,
        telemetry=False,
        weather=False,
        messages=True,
    )

    messages = _records_with_metadata(
        session.race_control_messages,
        metadata,
        RACE_CONTROL_COLUMNS,
    )
    track_status = _records_with_metadata(
        session.track_status,
        metadata,
        TRACK_STATUS_COLUMNS,
    )

    summary = {
        **metadata,
        "RaceControlMessageCount": len(messages),
        "TrackStatusRecordCount": len(track_status),
        "HasRaceControlMessages": not messages.empty,
        "HasTrackStatus": not track_status.empty,
        "CollectionStatus": (
            "success"
            if not messages.empty or not track_status.empty
            else "no_status_data"
        ),
        "Error": None,
    }
    return messages, track_status, summary


def collect_seasons(
    start_year: int = DEFAULT_START_YEAR,
    end_year: int = DEFAULT_END_YEAR,
    *,
    cache_path: Path = DEFAULT_CACHE_PATH,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    overwrite: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Collect every scheduled Grand Prix race in the inclusive year range.

    Individual race failures are recorded and do not prevent later races from
    being collected. Existing outputs are replaced unless --no-overwrite is used.
    """
    if isinstance(start_year, bool) or isinstance(end_year, bool):
        raise ValueError("Years must be integers.")
    if start_year < 2018 or end_year < start_year:
        raise ValueError("Use start_year >= 2018 and end_year >= start_year.")
    if end_year > pd.Timestamp.now().year:
        raise ValueError("end_year cannot be in the future.")

    cache_path.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    fastf1.Cache.enable_cache(str(cache_path))

    messages_all: list[pd.DataFrame] = []
    track_all: list[pd.DataFrame] = []
    report_rows: list[dict[str, Any]] = []

    for year in range(start_year, end_year + 1):
        logging.info("Reading %s event schedule", year)
        try:
            schedule = fastf1.get_event_schedule(year, include_testing=False)
        except Exception as exc:  # record season-level failures and continue
            report_rows.append({
                "Year": year,
                "RoundNumber": pd.NA,
                "EventName": None,
                "RaceId": None,
                "RaceControlMessageCount": 0,
                "TrackStatusRecordCount": 0,
                "HasRaceControlMessages": False,
                "HasTrackStatus": False,
                "CollectionStatus": "schedule_failed",
                "Error": f"{type(exc).__name__}: {exc}",
            })
            logging.exception("Could not load %s schedule", year)
            continue

        if "RoundNumber" not in schedule.columns or "EventName" not in schedule.columns:
            raise ValueError(
                f"FastF1 schedule for {year} lacks RoundNumber/EventName columns."
            )

        # Testing events normally have no championship round number.
        races = schedule.loc[
            pd.to_numeric(schedule["RoundNumber"], errors="coerce").gt(0)
        ].copy()

        for _, event in races.iterrows():
            metadata = _event_metadata(year, event)
            logging.info("Collecting %s", metadata["RaceId"])
            try:
                messages, track_status, summary = collect_race(
                    year, event, cache_path=cache_path
                )
                messages_all.append(messages)
                track_all.append(track_status)
                report_rows.append(summary)
            except Exception as exc:
                report_rows.append({
                    **metadata,
                    "RaceControlMessageCount": 0,
                    "TrackStatusRecordCount": 0,
                    "HasRaceControlMessages": False,
                    "HasTrackStatus": False,
                    "CollectionStatus": "race_failed",
                    "Error": f"{type(exc).__name__}: {exc}",
                })
                logging.exception("Failed to collect %s", metadata["RaceId"])

    messages_df = (
        pd.concat(messages_all, ignore_index=True)
        if messages_all else pd.DataFrame(columns=RACE_CONTROL_COLUMNS)
    )
    track_df = (
        pd.concat(track_all, ignore_index=True)
        if track_all else pd.DataFrame(columns=TRACK_STATUS_COLUMNS)
    )
    report_df = pd.DataFrame(report_rows)

    outputs = {
        "race_control_messages.parquet": messages_df,
        "track_status.parquet": track_df,
    }
    for filename, frame in outputs.items():
        destination = output_dir / filename
        if destination.exists() and not overwrite:
            raise FileExistsError(
                f"{destination} already exists. Use --overwrite to replace it."
            )
        frame.to_parquet(destination, index=False)

    report_path = output_dir / "collection_report.csv"
    if report_path.exists() and not overwrite:
        raise FileExistsError(
            f"{report_path} already exists. Use --overwrite to replace it."
        )
    report_df.to_csv(report_path, index=False)

    return messages_df, track_df, report_df


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Collect raw F1 race-control and track-status data for SC/VSC analysis."
    )
    parser.add_argument("--start-year", type=int, default=DEFAULT_START_YEAR)
    parser.add_argument("--end-year", type=int, default=DEFAULT_END_YEAR)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE_PATH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace existing output files.",
    )
    parser.add_argument(
        "--log-level",
        choices=("DEBUG", "INFO", "WARNING", "ERROR"),
        default="INFO",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(message)s",
    )

    messages, track_status, report = collect_seasons(
        args.start_year,
        args.end_year,
        cache_path=args.cache,
        output_dir=args.output_dir,
        overwrite=args.overwrite,
    )

    print(json.dumps({
        "years": [args.start_year, args.end_year],
        "race_control_messages": len(messages),
        "track_status_records": len(track_status),
        "races_attempted": len(report),
        "successful_races": int(report["CollectionStatus"].isin(
            ["success", "no_status_data"]
        ).sum()) if not report.empty else 0,
        "failed_races": int(report["CollectionStatus"].isin(
            ["race_failed", "schedule_failed"]
        ).sum()) if not report.empty else 0,
        "output_dir": str(args.output_dir),
    }, indent=2))


if __name__ == "__main__":
    main()

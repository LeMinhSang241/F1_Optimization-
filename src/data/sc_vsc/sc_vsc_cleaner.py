"""Reconstruct Safety Car (SC) and Virtual Safety Car (VSC) events.

Event boundaries are derived from FastF1 track-status transitions. Race-control
messages are used as supporting evidence and to map boundaries to approximate
race laps when their Lap field is available.

Important status handling:
    1 = track clear / green
    4 = Safety Car deployed
    5 = red flag / session stopped (censors an intervention duration)
    6 = Virtual Safety Car deployed
    7 = VSC ending phase (the VSC remains active until a terminating status)

A status-5 transition is deliberately NOT treated as a normal intervention
end for duration modelling: the observed period is censored at the red flag.
Its EndTime is retained as the censoring boundary, but DurationSeconds is null.

Example:
    python sc_vsc_cleaner.py
    python sc_vsc_cleaner.py --input-dir src/data/sc_vsc_data/raw \
        --output-dir src/data/sc_vsc_data/processed

Requires pandas and a Parquet engine.
"""
from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import Any

import pandas as pd

DEFAULT_INPUT_DIR = Path("src") / "data" / "sc_vsc_data" / "raw"
DEFAULT_OUTPUT_DIR = Path("src") / "data" / "sc_vsc_data" / "processed"
RACE_KEYS = ["Year", "RoundNumber", "EventName", "RaceId"]
EVENT_COLUMNS = [
    *RACE_KEYS, "Country", "Location", "EventNumber", "Type",
    "StartTime", "EndTime", "DurationSeconds", "StartStatus",
    "EndStatus", "TransitionStatuses", "StartLap", "EndLap",
    "LapMappingNotes", "EventCompleteness", "QualityNotes",
]


def _is_missing(value: Any) -> bool:
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _status_code(value: Any) -> str:
    return "" if _is_missing(value) else str(value).strip()


def _seconds_between(start: Any, end: Any) -> float | None:
    if _is_missing(start) or _is_missing(end):
        return None
    try:
        return float(pd.Timedelta(end - start).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None


def _normalise_track_status(frame: pd.DataFrame) -> pd.DataFrame:
    required = set(RACE_KEYS + ["Time", "Status"])
    missing = required - set(frame.columns)
    if missing:
        raise ValueError("track_status input is missing required columns: " + ", ".join(sorted(missing)))
    data = frame.copy()
    data["StatusCode"] = data["Status"].map(_status_code)
    data = data.loc[data["StatusCode"].isin(["1", "2", "4", "5", "6", "7"])].copy()
    data = data.dropna(subset=["Time"])
    data = data.sort_values(RACE_KEYS + ["Time"], kind="stable")
    return data.drop_duplicates(RACE_KEYS + ["Time", "StatusCode"], keep="first").reset_index(drop=True)


def _lap_at(messages: pd.DataFrame, timestamp: Any, tolerance_seconds: float) -> tuple[Any, str | None]:
    """Return the Lap on the nearest race-control message within tolerance."""
    if messages.empty or "Lap" not in messages or "Time" not in messages:
        return pd.NA, "race-control lap reference unavailable"
    candidates = messages.dropna(subset=["Time", "Lap"]).copy()
    if candidates.empty:
        return pd.NA, "no race-control messages contain a lap number"
    distances = candidates["Time"].map(lambda t: _seconds_between(timestamp, t))
    candidates = candidates.assign(_distance=distances).dropna(subset=["_distance"])
    candidates = candidates.loc[candidates["_distance"].abs().le(tolerance_seconds)]
    if candidates.empty:
        return pd.NA, f"no lap reference within {tolerance_seconds:g}s"
    nearest = candidates.loc[candidates["_distance"].abs().idxmin()]
    try:
        lap = int(float(nearest["Lap"]))
    except (TypeError, ValueError, OverflowError):
        return pd.NA, "nearest race-control lap value was not numeric"
    return lap, None


def _extract_events_for_race(track: pd.DataFrame, messages: pd.DataFrame | None = None,
                             lap_tolerance_seconds: float = 120.0) -> list[dict[str, Any]]:
    if track.empty:
        return []
    messages = messages if messages is not None else pd.DataFrame()
    first = track.iloc[0]
    metadata = {key: first.get(key, pd.NA) for key in RACE_KEYS}
    metadata.update({"Country": first.get("Country", pd.NA), "Location": first.get("Location", pd.NA)})
    rows = list(track.to_dict("records"))
    events: list[dict[str, Any]] = []
    active: dict[str, Any] | None = None
    event_number = 0

    def start_event(kind: str, row: dict[str, Any]) -> dict[str, Any]:
        code = _status_code(row.get("StatusCode"))
        return {"Type": kind, "StartTime": row.get("Time"), "StartStatus": code,
                "TransitionStatuses": [], "QualityNotes": []}

    def finish(end_row: dict[str, Any] | None, note: str | None = None,
               *, censored: bool = False) -> None:
        nonlocal active, event_number
        if active is None:
            return
        end_time = end_row.get("Time") if end_row is not None else pd.NaT
        end_status = _status_code(end_row.get("StatusCode")) if end_row else None
        raw_duration = _seconds_between(active["StartTime"], end_time)
        notes = list(active["QualityNotes"])
        if note:
            notes.append(note)
        if end_row is None:
            notes.append("no subsequent terminating track-status record")
        if raw_duration is None or raw_duration < 0:
            notes.append("duration_unavailable_or_invalid")
        if censored:
            notes.append("duration_censored_by_red_flag_or_session_stop")
        duration = raw_duration if raw_duration is not None and raw_duration >= 0 and not censored else pd.NA
        start_lap, start_note = _lap_at(messages, active["StartTime"], lap_tolerance_seconds)
        end_lap, end_note = _lap_at(messages, end_time, lap_tolerance_seconds) if end_row is not None else (pd.NA, "end boundary unavailable")
        lap_notes = "; ".join(n for n in (start_note, end_note) if n) or None
        event_number += 1
        events.append({
            **metadata, "EventNumber": event_number, "Type": active["Type"],
            "StartTime": active["StartTime"], "EndTime": end_time,
            "DurationSeconds": duration, "StartStatus": active["StartStatus"],
            "EndStatus": end_status,
            "TransitionStatuses": "|".join(active["TransitionStatuses"] + ([end_status] if end_status else [])),
            "StartLap": start_lap, "EndLap": end_lap, "LapMappingNotes": lap_notes,
            "EventCompleteness": "censored" if censored else ("complete" if duration is not pd.NA and not _is_missing(duration) else "incomplete"),
            "QualityNotes": "; ".join(dict.fromkeys(notes)) or None,
        })
        active = None

    for row in rows:
        code = _status_code(row.get("StatusCode"))
        if active is None:
            if code == "4":
                active = start_event("SC", row)
            elif code == "6":
                active = start_event("VSC", row)
            continue

        if active["Type"] == "SC":
            if code == "4":
                active["TransitionStatuses"].append(code)
            elif code in ("1", "5", "6"):
                finish(row, "SC period interrupted by red flag" if code == "5" else None, censored=(code == "5"))
                if code == "6":
                    active = start_event("VSC", row)
        else:  # VSC
            if code in ("6", "7"):
                active["TransitionStatuses"].append(code)
                if code == "7":
                    active["QualityNotes"].append("VSC ending phase observed")
            elif code in ("1", "5", "4"):
                if code == "5":
                    finish(row, "VSC period interrupted by red flag", censored=True)
                elif code == "4":
                    finish(row, "VSC escalated to SC")
                    active = start_event("SC", row)
                else:
                    finish(row)
    if active is not None:
        finish(None)
    return events


def build_event_table(track_status: pd.DataFrame, race_control_messages: pd.DataFrame | None = None,
                      lap_tolerance_seconds: float = 120.0) -> pd.DataFrame:
    normalised = _normalise_track_status(track_status)
    event_rows: list[dict[str, Any]] = []
    if not normalised.empty:
        for _, group in normalised.groupby(RACE_KEYS, dropna=False, sort=False):
            race_id = group.iloc[0]["RaceId"]
            race_messages = pd.DataFrame()
            if race_control_messages is not None and not race_control_messages.empty and "RaceId" in race_control_messages:
                race_messages = race_control_messages.loc[race_control_messages["RaceId"].eq(race_id)].copy()
            event_rows.extend(_extract_events_for_race(group, race_messages, lap_tolerance_seconds))
    events = pd.DataFrame(event_rows, columns=EVENT_COLUMNS)
    if not events.empty:
        events = events.sort_values(RACE_KEYS + ["EventNumber"]).reset_index(drop=True)
    return events


def build_race_summary(track_status: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    race_cols = RACE_KEYS + [c for c in ("Country", "Location") if c in track_status.columns]
    races = track_status[race_cols].drop_duplicates(RACE_KEYS) if not track_status.empty else pd.DataFrame(columns=race_cols)
    if races.empty:
        return pd.DataFrame(columns=RACE_KEYS + ["Country", "Location", "SCCount", "VSCCount", "TotalInterventions", "HasSC", "HasVSC", "HasSCOrVSC"])
    if events.empty:
        counts = pd.DataFrame(columns=RACE_KEYS + ["SCCount", "VSCCount"])
    else:
        counts = events.pivot_table(index=RACE_KEYS, columns="Type", values="EventNumber", aggfunc="count", fill_value=0).reset_index()
        counts.columns.name = None
        for kind in ("SC", "VSC"):
            if kind not in counts:
                counts[kind] = 0
        counts = counts.rename(columns={"SC": "SCCount", "VSC": "VSCCount"})
    summary = races.merge(counts, on=RACE_KEYS, how="left")
    for col in ("SCCount", "VSCCount"):
        summary[col] = summary[col].fillna(0).astype(int)
    summary["TotalInterventions"] = summary["SCCount"] + summary["VSCCount"]
    summary["HasSC"] = summary["SCCount"].gt(0)
    summary["HasVSC"] = summary["VSCCount"].gt(0)
    summary["HasSCOrVSC"] = summary["TotalInterventions"].gt(0)
    return summary.sort_values(RACE_KEYS).reset_index(drop=True)


def clean_sc_vsc_data(input_dir: Path = DEFAULT_INPUT_DIR, output_dir: Path = DEFAULT_OUTPUT_DIR,
                      lap_tolerance_seconds: float = 120.0) -> tuple[pd.DataFrame, pd.DataFrame]:
    track_path = input_dir / "track_status.parquet"
    messages_path = input_dir / "race_control_messages.parquet"
    if not track_path.is_file():
        raise FileNotFoundError(f"Track-status input not found: {track_path}")
    track_status = pd.read_parquet(track_path)
    messages = pd.read_parquet(messages_path) if messages_path.is_file() else pd.DataFrame()
    events = build_event_table(track_status, messages, lap_tolerance_seconds)
    summary = build_race_summary(track_status, events)

    report_path = input_dir / "collection_report.csv"
    if report_path.is_file():
        report = pd.read_csv(report_path)
        if all(c in report.columns for c in RACE_KEYS):
            cols = RACE_KEYS + [c for c in ("Country", "Location") if c in report.columns]
            all_races = report[cols].drop_duplicates(RACE_KEYS)
            summary = all_races.merge(summary.drop(columns=[c for c in ("Country", "Location") if c in summary], errors="ignore"), on=RACE_KEYS, how="left")
            for col in ("SCCount", "VSCCount", "TotalInterventions"):
                if col in summary:
                    summary[col] = summary[col].fillna(0).astype(int)
            for col in ("HasSC", "HasVSC", "HasSCOrVSC"):
                if col in summary:
                    summary[col] = summary[col].fillna(False).astype(bool)
            summary = summary.sort_values(RACE_KEYS).reset_index(drop=True)

    if not messages.empty and "RaceId" in messages:
        message_counts = messages.groupby("RaceId").size().rename("RaceControlMessageCount")
        summary = summary.merge(message_counts, on="RaceId", how="left")
        summary["RaceControlMessageCount"] = summary["RaceControlMessageCount"].fillna(0).astype(int)

    output_dir.mkdir(parents=True, exist_ok=True)
    events.to_parquet(output_dir / "sc_vsc_events.parquet", index=False)
    summary.to_parquet(output_dir / "race_sc_vsc_summary.parquet", index=False)
    logging.info("Created %d events from %d races; %d complete, %d censored, %d incomplete",
                 len(events), len(summary),
                 int(events["EventCompleteness"].eq("complete").sum()) if not events.empty else 0,
                 int(events["EventCompleteness"].eq("censored").sum()) if not events.empty else 0,
                 int(events["EventCompleteness"].eq("incomplete").sum()) if not events.empty else 0)
    return events, summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Reconstruct SC/VSC events from FastF1 status data.")
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--lap-tolerance-seconds", type=float, default=120.0,
                        help="Maximum time distance for matching a race-control message lap to an event boundary.")
    parser.add_argument("--log-level", choices=("DEBUG", "INFO", "WARNING", "ERROR"), default="INFO")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=getattr(logging, args.log_level), format="%(asctime)s %(levelname)s %(message)s")
    events, summary = clean_sc_vsc_data(args.input_dir, args.output_dir, args.lap_tolerance_seconds)
    complete = int(events["EventCompleteness"].eq("complete").sum()) if not events.empty else 0
    censored = int(events["EventCompleteness"].eq("censored").sum()) if not events.empty else 0
    print(f"Created {len(events)} events across {len(summary)} races ({complete} complete, {censored} censored).")


if __name__ == "__main__":
    main()

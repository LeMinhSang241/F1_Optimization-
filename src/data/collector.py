from pathlib import Path
import argparse

import fastf1
import pandas as pd


YEAR = 2023
EVENT = "British Grand Prix"
SESSION = "Race"
CACHE_PATH = Path("src") / "data" / "f1_cache"
OUTPUT_PATH = Path("src") / "data" / "silverstone_2023" / "raw_laps.parquet"

CIRCUIT_EVENTS = {
    "monza": "Italian Grand Prix",
    "silverstone": "British Grand Prix",
    "bahrain": "Bahrain Grand Prix",
    "barcelona": "Spanish Grand Prix",
    "red_bull_ring": "Austrian Grand Prix",
    "suzuka": "Japanese Grand Prix",
}
SUPPORTED_YEARS = (2023, 2024)


def collect_laps(
    output_path: Path | None = None,
    cache_path: Path = CACHE_PATH,
    *,
    circuit: str = "silverstone",
    year: int = YEAR,
) -> pd.DataFrame:
    """Extract race lap data and pit durations for a supported circuit and year."""
    circuit_key = circuit.strip().lower().replace(" ", "_").replace("-", "_")
    if circuit_key not in CIRCUIT_EVENTS:
        raise ValueError(
            f"Unsupported circuit {circuit!r}. Choose from: {', '.join(CIRCUIT_EVENTS)}"
        )
    if year not in SUPPORTED_YEARS:
        raise ValueError(f"Unsupported year {year}. Choose from: {', '.join(map(str, SUPPORTED_YEARS))}")

    event = CIRCUIT_EVENTS[circuit_key]
    if output_path is None:
        output_path = Path("src") / "data" / f"{circuit_key}_{year}" / "raw_laps.parquet"

    fastf1.Cache.enable_cache(str(cache_path))

    session = fastf1.get_session(year, event, SESSION)
    session.load(
        laps=True,
        telemetry=False,
        weather=False,
        messages=False,
    )

    laps = session.laps.copy()

    # FastF1 records pit entry on one lap and pit exit on the next. Find the
    # next pit exit for each driver so the duration can be assigned to the
    # corresponding pit-entry lap.
    next_pit_out = laps.groupby("Driver", sort=False)["PitOutTime"].bfill()
    pit_duration = next_pit_out - laps["PitInTime"]
    pit_duration = pit_duration.where(laps["PitInTime"].notna())

    extracted = laps.assign(PitDuration=pit_duration)[
        [
            "Driver",
            "LapNumber",
            "LapTime",
            "TyreLife",
            "Compound",
            "TrackStatus",
            "PitDuration",
        ]
    ]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    extracted.to_parquet(output_path, index=False)
    return extracted


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Collect Formula 1 race lap data.")
    parser.add_argument("--circuit", choices=CIRCUIT_EVENTS, default="silverstone")
    parser.add_argument("--year", type=int, choices=SUPPORTED_YEARS, default=YEAR)
    parser.add_argument("--output", type=Path, help="Optional output parquet path")
    parser.add_argument("--cache", type=Path, default=CACHE_PATH, help="FastF1 cache directory")
    args = parser.parse_args()

    laps = collect_laps(
        output_path=args.output,
        cache_path=args.cache,
        circuit=args.circuit,
        year=args.year,
    )
    output_path = args.output or Path("src") / "data" / f"{args.circuit}_{args.year}" / "raw_laps.parquet"
    print(f"Wrote {len(laps)} laps to {output_path}")

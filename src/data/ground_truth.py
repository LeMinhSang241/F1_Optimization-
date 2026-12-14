"""Extract race tyre-stint ground truth from FastF1 as JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import fastf1


DATA_DIR = Path(__file__).resolve().parent
CACHE_DIR = DATA_DIR / "f1_cache"
SESSION = "Race"
SUPPORTED_YEARS = (2023, 2024)
CIRCUIT_EVENTS = {
    "monza": "Italian Grand Prix",
    "silverstone": "British Grand Prix",
    "bahrain": "Bahrain Grand Prix",
    "barcelona": "Spanish Grand Prix",
    "suzuka": "Japanese Grand Prix",
}


def extract_ground_truth(circuit: str, year: int, cache_dir: Path = CACHE_DIR) -> dict:
    """Load a race and return its driver stints in the example JSON format."""
    circuit = circuit.strip().lower().replace(" ", "_").replace("-", "_")
    if circuit not in CIRCUIT_EVENTS:
        raise ValueError(f"Unsupported circuit {circuit!r}; choose from {', '.join(CIRCUIT_EVENTS)}")
    if year not in SUPPORTED_YEARS:
        raise ValueError(f"Unsupported year {year}; choose from {', '.join(map(str, SUPPORTED_YEARS))}")

    cache_dir.mkdir(parents=True, exist_ok=True)
    fastf1.Cache.enable_cache(str(cache_dir))
    event = CIRCUIT_EVENTS[circuit]
    session = fastf1.get_session(year, event, SESSION)
    session.load(laps=True, telemetry=False, weather=False, messages=False)

    drivers = {}
    laps = session.laps
    # FastF1 results are classified by finishing position. Keep only the
    # first three classified finishers, then extract their lap-level stints.
    top_three = session.results.dropna(subset=["Position"]).nsmallest(3, "Position")

    # Iterate in classified finishing order so the JSON itself is ordered P1-P3.
    for _, result_row in top_three.iterrows():
        driver = str(result_row["Abbreviation"])
        position = int(result_row["Position"])
        driver_laps = laps.loc[laps["Driver"].astype(str).eq(driver)].copy()
        driver_laps = driver_laps.dropna(subset=["LapNumber", "Stint", "Compound"])
        stints = []
        for stint_number, stint_laps in driver_laps.groupby("Stint", sort=True):
            lap_numbers = stint_laps["LapNumber"].astype(int)
            stints.append({
                "stint": int(stint_number),
                "compound": str(stint_laps["Compound"].mode().iloc[0]).upper(),
                "lap_start": int(lap_numbers.min()),
                "lap_end": int(lap_numbers.max()),
                "lap_count": int(lap_numbers.nunique()),
            })
        if stints:
            drivers[str(driver)] = {
                "position": position,
                "abbreviation": str(driver),
                "stints": stints,
            }

    return {
        "year": year,
        "event": event,
        "session": SESSION,
        "source": "FastF1",
        "drivers": drivers,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--circuit", choices=CIRCUIT_EVENTS, help="Omit to export every supported circuit")
    parser.add_argument("--year", type=int, choices=SUPPORTED_YEARS, help="Omit to export both supported years")
    parser.add_argument("--output", type=Path, help="Output JSON file (only with one circuit and year)")
    parser.add_argument("--cache", type=Path, default=CACHE_DIR, help="FastF1 cache directory")
    args = parser.parse_args()

    circuits = [args.circuit] if args.circuit else list(CIRCUIT_EVENTS)
    years = [args.year] if args.year else list(SUPPORTED_YEARS)
    if args.output and (len(circuits) != 1 or len(years) != 1):
        parser.error("--output requires exactly one --circuit and one --year")

    for year in years:
        for circuit in circuits:
            result = extract_ground_truth(circuit, year, args.cache)
            output = args.output or DATA_DIR / f"{circuit}_{year}" / f"ground_truth_{circuit}.json"
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            print(f"Wrote {len(result['drivers'])} drivers to {output}")


if __name__ == "__main__":
    main()

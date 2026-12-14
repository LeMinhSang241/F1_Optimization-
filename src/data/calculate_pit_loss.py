"""
Calculate empirical net pit loss for F1 races using FastF1DataLoader.

This script deliberately follows FastF1DataLoader.calculate_pit_loss():
- Load the full FastF1 race lap table (including PitInTime/PitOutTime).
- Build a clean flying-lap baseline per driver using clean_race_laps().
- Pair adjacent same-driver in-lap / out-lap rows using PitInTime and PitOutTime.
- Estimate each stop as (in-lap + out-lap) - 2 * driver's clean-lap median.
- Keep positive estimates and report the median across valid stops.

Important: this is an uncalibrated timing proxy, not directly measured pit-lane
transit time. Tyre pace, fuel, traffic, weather and race evolution can bias it.

Examples:
    python calculate_pit_loss.py --circuit silverstone --year 2023
    python calculate_pit_loss.py --all --year 2024
    python calculate_pit_loss.py --circuit monza --year 2023 --cache-dir src/data/f1_cache
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from fastf1_loader import FastF1DataLoader


CIRCUIT_EVENTS = {
    "monza": "Italian Grand Prix",
    "silverstone": "British Grand Prix",
    "bahrain": "Bahrain Grand Prix",
    "barcelona": "Spanish Grand Prix",
    "suzuka": "Japanese Grand Prix",
}
SUPPORTED_YEARS = (2023, 2024)
DEFAULT_DATA_DIR = Path("src") / "data"
DEFAULT_CACHE_DIR = DEFAULT_DATA_DIR / "f1_cache"


def calculate_race(circuit: str, year: int, loader: FastF1DataLoader,
                   output_dir: Path) -> dict:
    """Calculate one race and write auditable stop-level and summary outputs."""
    race_name = CIRCUIT_EVENTS[circuit]
    print(f"\n[{circuit.upper()} {year}] Loading {race_name}...")

    laps = loader.load_race_laps(year, race_name)
    report = loader.calculate_pit_loss(laps, return_report=True)

    output_dir.mkdir(parents=True, exist_ok=True)

    # One row per accepted in/out-lap pair, retaining the loader's exact samples.
    samples = pd.DataFrame(report.get("samples", []))
    samples_path = output_dir / "pit_loss_samples.csv"
    samples.to_csv(samples_path, index=False)

    # Keep the full report, including cleaning baseline diagnostics and warnings.
    report_path = output_dir / "pit_loss_report.json"
    report_path.write_text(
        json.dumps(report, indent=2, default=str) + "\n",
        encoding="utf-8",
    )

    summary = {
        "circuit": circuit,
        "year": year,
        "event": race_name,
        "status": report.get("status"),
        "quality": report.get("quality"),
        "method": report.get("method"),
        "pit_loss_s": report.get("pit_loss_s"),
        "sample_count": report.get("sample_count", 0),
        "candidate_pair_count": report.get("candidate_pair_count", 0),
        "rejected_nonpositive_count": report.get("rejected_nonpositive_count", 0),
        "fallback_used": report.get("fallback_used", False),
        "warnings": " | ".join(report.get("warnings", [])),
    }
    summary_path = output_dir / "pit_loss_summary.csv"
    pd.DataFrame([summary]).to_csv(summary_path, index=False)

    if report.get("pit_loss_s") is None:
        print("  No reliable estimate available.")
    else:
        print(
            f"  Median empirical net pit loss: "
            f"{report['pit_loss_s']:.2f} s "
            f"({report.get('sample_count', 0)} valid stops)"
        )

    print(f"  Samples: {samples_path}")
    print(f"  Summary: {summary_path}")
    print(f"  Full report: {report_path}")
    for warning in report.get("warnings", []):
        print(f"  [warning] {warning}")

    return summary


def parse_args():
    parser = argparse.ArgumentParser(
        description="Calculate empirical F1 race pit loss using FastF1DataLoader."
    )
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--circuit", choices=sorted(CIRCUIT_EVENTS))
    selection.add_argument("--all", action="store_true",
                           help="Process all supported circuits.")
    parser.add_argument("--year", type=int, choices=SUPPORTED_YEARS, required=True)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR,
                        help="Parent directory for per-race outputs.")
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR,
                        help="FastF1 cache directory.")
    parser.add_argument("--output-dir", type=Path, default=None,
                        help="Optional output directory (only valid for one circuit).")
    return parser.parse_args()


def main():
    args = parse_args()

    if args.output_dir is not None and args.all:
        raise SystemExit("--output-dir can only be used with --circuit.")

    circuits = sorted(CIRCUIT_EVENTS) if args.all else [args.circuit]
    loader = FastF1DataLoader(cache_dir=str(args.cache_dir))

    summaries = []
    for circuit in circuits:
        output_dir = (
            args.output_dir
            if args.output_dir is not None
            else args.data_dir / f"{circuit}_{args.year}" / "pit_loss"
        )
        try:
            summaries.append(
                calculate_race(circuit, args.year, loader, output_dir)
            )
        except Exception as exc:
            message = f"[{circuit.upper()} {args.year}] FAILED: {type(exc).__name__}: {exc}"
            print(message, file=sys.stderr)
            summaries.append({
                "circuit": circuit,
                "year": args.year,
                "event": CIRCUIT_EVENTS[circuit],
                "status": "failed",
                "pit_loss_s": None,
                "sample_count": 0,
                "warnings": message,
            })

    if len(summaries) > 1:
        aggregate_dir = args.data_dir / "pit_loss_summaries"
        aggregate_dir.mkdir(parents=True, exist_ok=True)
        aggregate_path = aggregate_dir / f"pit_loss_summary_{args.year}.csv"
        pd.DataFrame(summaries).to_csv(aggregate_path, index=False)
        print(f"\nWrote all-race summary: {aggregate_path}")


if __name__ == "__main__":
    main()

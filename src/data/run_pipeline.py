"""Run the test suite and then build datasets for selected circuit seasons.

From the repository root, run ``python src/data/run_pipeline.py``. Tests are
run first; any failing test stops the pipeline before data processing starts.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


DATA_DIR = Path(__file__).resolve().parent
REPOSITORY_ROOT = DATA_DIR.parents[1]
SUPPORTED_CIRCUITS = ("monza", "silverstone", "barcelona", "bahrain", "suzuka")
SUPPORTED_YEARS = (2023, 2024)
PROCESSING_STEPS = (
    "collector.py",
    "clean_data.py",
    "weather_telemetry.py",
    "calculate_pit_loss.py",
    "ground_truth.py",
    "plot_data_figures.py",
    "package.py",
)


def run_command(command: list[str], *, description: str) -> None:
    """Run a child process from the repository root, failing fast on errors."""
    print(f"\n=== {description} ===", flush=True)
    subprocess.run(command, cwd=REPOSITORY_ROOT, check=True)


def run_pipeline(circuits: list[str], years: list[int]) -> None:
    """Run all unit tests, then each processing step for every selection."""
    run_command(
        [sys.executable, "-m", "pytest", "tests"],
        description="Run unit tests",
    )

    for year in years:
        for circuit in circuits:
            print(f"\n### Dataset: {circuit} {year} ###", flush=True)
            for script in PROCESSING_STEPS:
                run_command(
                    [
                        sys.executable,
                        str(DATA_DIR / script),
                        "--circuit",
                        circuit,
                        "--year",
                        str(year),
                    ],
                    description=f"{script} ({circuit} {year})",
                )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Test the project, then run the complete F1 data pipeline."
    )
    parser.add_argument(
        "--circuits",
        nargs="+",
        choices=SUPPORTED_CIRCUITS,
        default=list(SUPPORTED_CIRCUITS),
        help="Circuits to process (default: all supported circuits).",
    )
    parser.add_argument(
        "--years",
        nargs="+",
        type=int,
        choices=SUPPORTED_YEARS,
        default=list(SUPPORTED_YEARS),
        help="Seasons to process (default: 2023 and 2024).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    run_pipeline(args.circuits, args.years)


if __name__ == "__main__":
    main()

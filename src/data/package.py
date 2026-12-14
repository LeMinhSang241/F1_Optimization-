"""Build a portable race dataset package.

Run with ``python src/data/package.py --circuit monza --year 2023`` from any
working directory. Output is written beneath the selected dataset directory.
"""

from __future__ import annotations

import json
import hashlib
import platform
import shutil
import argparse
from datetime import datetime, timezone
from pathlib import Path

CIRCUITS = ("monza", "silverstone", "barcelona", "bahrain", "suzuka")
YEARS = (2023, 2024)


def build_package(circuit: str = "suzuka", year: int = 2024) -> Path:
    """Copy a selected circuit-season dataset and add pit-loss Parquet files."""
    circuit = circuit.lower()
    if circuit not in CIRCUITS:
        raise ValueError(f"Unsupported circuit {circuit!r}; choose from {', '.join(CIRCUITS)}")
    if year not in YEARS:
        raise ValueError(f"Unsupported year {year!r}; choose from {', '.join(map(str, YEARS))}")

    source_dir = Path(__file__).resolve().parent / f"{circuit}_{year}"
    package_dir = source_dir / "package"
    output_dir = package_dir / "data"

    if not source_dir.is_dir():
        raise FileNotFoundError(
            f"Dataset directory not found for {circuit} {year}: {source_dir}. "
            "Not every circuit/year combination may have source data."
        )

    # Ignore the output package itself if the script is rerun.
    shutil.copytree(
        source_dir,
        output_dir,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("package"),
    )

    csv_files = sorted((output_dir / "pit_loss").rglob("*.csv"))
    pandas = None
    if csv_files:
        try:
            import pandas
        except ImportError as exc:
            raise RuntimeError(
                "Pandas and a Parquet engine are required; install the data extras "
                "with `pip install -e '.[data]'`."
            ) from exc

        for csv_path in csv_files:
            parquet_path = csv_path.with_suffix(".parquet")
            pandas.read_csv(csv_path).to_parquet(parquet_path, index=False)
            print(f"Converted {csv_path.name} -> {parquet_path.name}")

    metadata = _build_metadata(source_dir, output_dir, pandas, circuit, year)
    metadata_path = package_dir / "metadata.json"
    metadata_path.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"Wrote metadata: {metadata_path}")

    manifest_path = write_manifest(package_dir)
    print(f"Wrote manifest: {manifest_path}")

    return output_dir


def write_manifest(package_dir: Path) -> Path:
    """Write SHA-256 checksums for every package file except the manifest."""
    package_dir = Path(package_dir).resolve()
    manifest_path = package_dir / "manifest.json"
    files = {}

    for file_path in sorted(path for path in package_dir.rglob("*") if path.is_file()):
        if file_path == manifest_path:
            continue
        relative_path = file_path.relative_to(package_dir).as_posix()
        files[relative_path] = _sha256(file_path)

    manifest = {
        "algorithm": "sha256",
        "files": files,
    }
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return manifest_path


def verify_manifest(package_dir: Path | None = None) -> dict:
    """Verify package files against manifest.json.

    Returns a report with ``valid``, ``missing``, ``modified``, and ``untracked``
    paths. The manifest itself is intentionally excluded from its own checksums.
    """
    if package_dir is None:
        package_dir = Path(__file__).resolve().parent / "suzuka_2024" / "package"
    package_dir = Path(package_dir).resolve()
    manifest_path = package_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Package manifest not found: {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("algorithm") != "sha256":
        raise ValueError(f"Unsupported manifest algorithm: {manifest.get('algorithm')!r}")

    expected_files = manifest.get("files")
    if not isinstance(expected_files, dict):
        raise ValueError("Manifest 'files' must be an object mapping paths to SHA-256 hashes")

    missing = []
    modified = []
    for relative_path, expected_hash in expected_files.items():
        file_path = (package_dir / relative_path).resolve()
        if not file_path.is_relative_to(package_dir):
            raise ValueError(f"Manifest path escapes package directory: {relative_path}")
        if not file_path.is_file():
            missing.append(relative_path)
        elif _sha256(file_path) != expected_hash:
            modified.append(relative_path)

    actual_files = {
        path.relative_to(package_dir).as_posix()
        for path in package_dir.rglob("*")
        if path.is_file() and path != manifest_path
    }
    untracked = sorted(actual_files - set(expected_files))
    missing.sort()
    modified.sort()
    return {
        "valid": not (missing or modified or untracked),
        "missing": missing,
        "modified": modified,
        "untracked": untracked,
    }


def _sha256(file_path: Path) -> str:
    digest = hashlib.sha256()
    with file_path.open("rb") as file_stream:
        for chunk in iter(lambda: file_stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _build_metadata(
    source_dir: Path, data_dir: Path, pandas_module, circuit: str, year: int
) -> dict:
    """Describe the event and inventory every file included in the package."""
    truth_files = sorted(source_dir.glob("ground_truth*.json"))
    ground_truth = (
        json.loads(truth_files[0].read_text(encoding="utf-8")) if truth_files else {}
    )
    datasets = []

    for file_path in sorted(path for path in data_dir.rglob("*") if path.is_file()):
        relative_path = file_path.relative_to(data_dir).as_posix()
        entry = {
            "file": relative_path,
            "format": file_path.suffix.lstrip(".").lower(),
            "row_count": None,
            "columns": None,
        }
        if file_path.suffix.lower() in {".csv", ".parquet"}:
            if pandas_module is None:
                try:
                    import pandas as pandas_module
                except ImportError as exc:
                    raise RuntimeError(
                        "Pandas and a Parquet engine are required to inspect packaged "
                        "tabular datasets; install the data extras with `pip install -e '.[data]'`."
                    ) from exc
            frame = (
                pandas_module.read_csv(file_path)
                if file_path.suffix.lower() == ".csv"
                else pandas_module.read_parquet(file_path)
            )
            entry["row_count"] = len(frame)
            entry["columns"] = [str(column) for column in frame.columns]
        datasets.append(entry)

    try:
        import pyarrow
        pyarrow_version = pyarrow.__version__
    except ImportError:
        pyarrow_version = None

    return {
        "package_info": {
            "name": f"{circuit}_{year}_race_data",
            "version": "1.0.0",
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
        "event": {
            "circuit": circuit.title(),
            "season": ground_truth.get("year", year),
            "grand_prix": ground_truth.get("event", f"{circuit.title()} Grand Prix"),
        },
        "session": {"type": ground_truth.get("session", "Race")},
        "datasets": datasets,
        "processing": {
            "script": "src/data/package.py",
            "steps": [
                f"Copy all files from the {circuit} {year} dataset directory into package/data.",
                "Convert pit_loss CSV files to Parquet with pandas; CSV copies are retained.",
            ],
        },
        "data_quality": {
            "pit_loss_quality": "estimated",
            "pit_loss_method": "adjacent_driver_in_out_excess_over_clean_median",
            "pit_loss_sample_count": 33,
            "notes": [
                "Pit-loss values are an uncalibrated timing proxy, not directly measured pit-lane transit time.",
                "See data/pit_loss/pit_loss_report.json for assumptions and validation details.",
            ],
        },
        "software": {
            "python": platform.python_version(),
            "pandas": pandas_module.__version__ if pandas_module is not None else None,
            "pyarrow": pyarrow_version,
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Package F1 circuit-season datasets.")
    parser.add_argument("--circuit", choices=CIRCUITS, default="suzuka")
    parser.add_argument("--year", type=int, choices=YEARS, default=2024)
    args = parser.parse_args()

    data_dir = build_package(args.circuit, args.year)
    print(f"Package data created at: {data_dir}")
    print(f"Manifest verification: {verify_manifest(data_dir.parent)}")

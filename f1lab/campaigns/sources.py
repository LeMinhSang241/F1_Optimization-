"""Explicit, credential-free source snapshot policy for portable study kits."""
from __future__ import annotations

import hashlib
from pathlib import Path, PurePosixPath
import sys

from ..config import configuration_hash

# Never recurse over an arbitrary root or include repository metadata, outputs,
# virtualenvs, hidden files, user home configuration, notebook state or secrets.
_MODULES = {
    "f1lab": ["__init__", "__main__", "config", "schemas", "storage", "replay", "cli"],
    "f1lab/campaigns": ["__init__", "__main__", "sources", "planning", "runner", "bundle", "collection", "cli"],
    "f1lab/experiments": ["__init__", "runner", "statistics", "plots"],
    "f1lab/models": ["__init__", "tyre"],
    "f1lab/physics": ["__init__", "vehicle", "speed_profile", "controllers"],
    "f1lab/simulation": ["__init__", "events", "pit", "replanning", "interactions", "engine"],
    "f1lab/strategy": ["__init__", "dp", "evaluators", "track_evaluator", "adapters", "beam_search"],
    "f1lab/tracks": ["__init__", "geometry", "importer", "catalog"],
    "tyre": ["__init__", "derivatives", "thermal"],
    "thanh_vien_1_algorithm_ga": ["__init__"],
    "thanh_vien_1_algorithm_ga/src": ["__init__"],
    "thanh_vien_1_algorithm_ga/src/benchmark": ["__init__", "dp_solver", "run_comparison"],
    "thanh_vien_1_algorithm_ga/src/ga_strategy": ["__init__", "operators", "optimizer"],
    "thanh_vien_1_algorithm_ga/src/simulator": ["__init__", "race_sim"],
    "thanh_vien_1_algorithm_ga/src/tyre_model": ["__init__", "pirelli_physics", "rcga_ensemble"],
}
_NAMED = ("pyproject.toml", "requirements-lab.lock", "LICENSE", "LICENSE.md", "THIRD_PARTY_NOTICES.md",
          "data/tracks/upstream/LICENSE.md", "data/tracks/upstream/README.md", "data/tracks/upstream/f1-circuits.geojson",
          "f1lab/data/model_profiles.json", "configs/model_profiles.json", "configs/pace_presets.json", "configs/vehicle_presets.json",
          "configs/campaigns/smoke.json", "configs/campaigns/research.json", "configs/campaigns/extended.json",
          "configs/experiments/quick_compare.json", "configs/experiments/ablation.json", "configs/experiments/arena_paired.json",
          "configs/experiments/replanning.json", "configs/experiments/full_catalog.json",
          "tyre/models/tyre_params_monza.json", "tyre/models/tyre_params_silverstone.json",
          "data/tracks/catalog.json", "data/tracks/overrides.json")
_FORBIDDEN = {".git", ".venv", "venv", "output", "__pycache__", "node_modules", ".env", ".kaggle", ".config"}


def source_root():
    return Path(__file__).resolve().parents[2]


def config_root():
    checkout = source_root() / "configs" / "campaigns"
    if checkout.is_dir():
        return checkout
    installed = Path(sys.prefix) / "share" / "f1lab" / "configs" / "campaigns"
    if installed.is_dir():
        return installed
    raise ValueError("Campaign presets are missing; use the source checkout or reinstall the lab data files")


def source_files(root=None):
    root = source_root() if root is None else Path(root).resolve()
    import json
    paths = {root / prefix / (name + ".py") for prefix, names in _MODULES.items() for name in names
             if (root / prefix / (name + ".py")).exists()}
    paths.update(root / name for name in _NAMED if (root / name).exists())
    catalog_path = root / "data" / "tracks" / "catalog.json"
    if catalog_path.is_file():
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        for track in catalog["tracks"]:
            relative = safe_archive_name(track["cache"])
            if len(relative.parts) != 2 or relative.parts[0] != "cache" or not relative.name.endswith(".json"):
                raise ValueError("Catalog contains unsupported cache path")
            paths.add(root / "data" / "tracks" / str(relative))
    manifest = {}
    for path in sorted(paths):
        relative = path.relative_to(root)
        if any(part.startswith(".") or part in _FORBIDDEN for part in relative.parts):
            raise ValueError(f"Disallowed source snapshot path: {relative.as_posix()}")
        if path.is_symlink() or any(parent.is_symlink() for parent in path.parents if parent != root and parent.is_relative_to(root)):
            raise ValueError(f"Source snapshot refuses symlink: {relative.as_posix()}")
        resolved = path.resolve()
        if not resolved.is_relative_to(root) or not resolved.is_file():
            raise ValueError("Source snapshot path is not a contained regular file")
        manifest[relative.as_posix()] = hashlib.sha256(resolved.read_bytes()).hexdigest()
    if "f1lab/campaigns/runner.py" not in manifest:
        raise ValueError("Incomplete campaign source snapshot")
    return manifest


def source_manifest():
    files = source_files()
    return {"schema_version": 1, "files": files, "source_fingerprint": configuration_hash(files),
            "policy": "explicit scientific source/config/map allowlist; no credentials or user files"}


def safe_archive_name(name):
    path = PurePosixPath(name)
    if not name or "\\" in name or path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("Unsafe archive path")
    return path

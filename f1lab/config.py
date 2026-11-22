"""Explicit versioned profiles and artifact loading, independent of cwd."""

from dataclasses import replace
import hashlib
from importlib.resources import files
import json
from pathlib import Path

from .schemas import CompoundParameters, ModelProfile, SourceProvenance


def configuration_hash(snapshot: dict) -> str:
    encoded = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _parse_profile(payload: dict, profile_id: str, provenance: SourceProvenance) -> ModelProfile:
    try:
        return ModelProfile(
            id=profile_id, circuit=payload["circuit"], total_laps=payload["total_laps"],
            pit_loss=payload.get("pit_loss", payload.get("t_pit")),
            alpha_fuel=payload["alpha_fuel"], gamma_track=payload["gamma_track"],
            t_ref=payload["t_ref"],
            compounds={name: CompoundParameters(**values)
                       for name, values in payload["compounds"].items()},
            provenance=provenance, schema_version=payload.get("schema_version", 1),
        )
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"invalid model profile {profile_id}: {error}") from error


def load_model_artifact(path: str | Path, *, t_ref: float | None = None,
                        profile_id: str | None = None) -> ModelProfile:
    path = Path(path).resolve()
    raw = path.read_bytes()
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("model artifact must be a JSON object")
    payload = dict(payload)
    if t_ref is not None:
        payload["t_ref"] = t_ref
    if "t_ref" not in payload:
        raise ValueError("artifact has no t_ref; supply an explicit reference temperature")
    metadata = payload.get("provenance", {})
    if not isinstance(metadata, dict):
        raise ValueError("artifact provenance must be an object")
    provenance = SourceProvenance(
        source=str(path), checksum=hashlib.sha256(raw).hexdigest(),
        quality=metadata.get("quality", "legacy_unverified"),
        notes=metadata.get("notes", "Existing fitted artifact; real-data origin is not verified."),
        metadata=metadata,
    )
    return _parse_profile(payload, profile_id or path.stem, provenance)


def list_model_profiles() -> list[str]:
    catalog = json.loads(files("f1lab").joinpath("data/model_profiles.json").read_text())
    return list(catalog["profiles"]) + list(catalog["artifacts"])


def load_model_profile(profile_id: str = "legacy_monza", **overrides) -> ModelProfile:
    resource = files("f1lab").joinpath("data/model_profiles.json")
    catalog = json.loads(resource.read_text())
    if profile_id in catalog["profiles"]:
        profile = _parse_profile(catalog["profiles"][profile_id], profile_id, SourceProvenance(
            source="f1lab/data/model_profiles.json", checksum=hashlib.sha256(resource.read_bytes()).hexdigest(),
            notes="Preserved nominal analytical coefficients; not a real-telemetry calibration.",
        ))
    elif profile_id in catalog["artifacts"]:
        entry = catalog["artifacts"][profile_id]
        artifact = files("tyre").joinpath("models", entry["file"])
        # Installed resources are ordinary paths for the supported editable/wheel installs.
        profile = load_model_artifact(Path(str(artifact)), t_ref=entry["t_ref"], profile_id=profile_id)
    else:
        raise ValueError(f"unknown model profile {profile_id!r}; choose from {list_model_profiles()}")
    allowed = {"total_laps", "pit_loss", "alpha_fuel", "gamma_track", "t_ref"}
    if set(overrides) - allowed:
        raise ValueError(f"unsupported profile overrides: {set(overrides) - allowed}")
    return replace(profile, **overrides) if overrides else profile
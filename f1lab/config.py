"""Explicit versioned profiles and artifact loading, independent of cwd."""

from dataclasses import replace
import hashlib
from importlib.resources import files
import json
from pathlib import Path

from .schemas import CompoundParameters, ModelProfile, SourceProvenance, RuleConfig, finite_number, integer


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
        entry = catalog["profiles"][profile_id]
        metadata = entry.get("provenance", {})
        profile = _parse_profile(entry, profile_id, SourceProvenance(
            source="f1lab/data/model_profiles.json", checksum=hashlib.sha256(resource.read_bytes()).hexdigest(),
            quality=metadata.get("quality", "legacy_unverified"),
            notes=metadata.get("notes", "Preserved nominal analytical coefficients; not a real-telemetry calibration."),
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


def resolve_model(scenario: dict):
    """Resolve user-customized coefficients without overwriting source artifacts."""
    from .models.tyre import AnalyticalTyreModel

    if not isinstance(scenario, dict):
        raise ValueError("scenario must be an object")
    profile = load_model_profile(scenario.get("model_profile", "legacy_monza"))
    overrides = scenario.get("model_overrides", {})
    if not isinstance(overrides, dict):
        raise ValueError("model_overrides must be an object")
    allowed = {"compounds", "total_laps", "pit_loss", "alpha_fuel", "gamma_track", "t_ref"}
    if set(overrides) - allowed:
        raise ValueError(f"unsupported model_overrides: {sorted(set(overrides) - allowed)}")
    updates = {key: value for key, value in overrides.items() if key != "compounds"}
    if "compounds" in overrides:
        compounds = overrides["compounds"]
        if not isinstance(compounds, dict) or set(compounds) - set(profile.compounds):
            raise ValueError("model_overrides.compounds must contain known compound objects")
        effective = dict(profile.compounds)
        for compound, values in compounds.items():
            if not isinstance(values, dict) or set(values) - {"t_base", "d1", "d2", "l_max"}:
                raise ValueError(f"invalid coefficient overrides for {compound}")
            effective[compound] = replace(effective[compound], **values)
        updates["compounds"] = effective
    if overrides:
        updates["provenance"] = SourceProvenance(
            source=profile.provenance.source, quality="estimated",
            checksum=profile.provenance.checksum,
            notes="User-customized coefficients; not a newly calibrated real-data fit.",
            metadata={"original_profile": profile.id, "original_provenance": profile.snapshot()["provenance"],
                      "user_overrides": overrides},
        )
    if scenario.get("total_laps") is not None:
        updates["total_laps"] = integer("total_laps", scenario["total_laps"], 1)
    if scenario.get("pit_loss_s") is not None:
        updates["pit_loss"] = finite_number("pit_loss_s", scenario["pit_loss_s"], 0)
    profile = replace(profile, **updates) if updates else profile
    return AnalyticalTyreModel(profile, t_track=scenario.get("temperature_c"))


def resolve_rules(scenario: dict) -> RuleConfig:
    """Short physical labs default to 1-lap stints; explicit rules always win."""
    values = scenario.get("rules", {})
    if not isinstance(values, dict):
        raise ValueError("scenario.rules must be an object")
    if scenario.get("model_mode", "full_2d") != "analytical":
        values = {"min_stint_length": 1, **values}
    try:
        return RuleConfig(**values)
    except TypeError as error:
        raise ValueError(f"invalid scenario.rules: {error}") from error
"""Validated numerical contracts shared by analytical and physical strategy rules.

Physical state contracts live in physics/vehicle.py and tracks/geometry.py;
experiment and HTTP manifests are finite, validated JSON data at the boundary.
"""

from dataclasses import asdict, dataclass, field
import math
from numbers import Integral, Real
from typing import Any, Dict, Literal

COMPOUNDS = ("Soft", "Medium", "Hard")


def finite_number(name: str, value: float, minimum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    return float(value)


def integer(name: str, value: int, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")
    return int(value)


@dataclass(frozen=True)
class SourceProvenance:
    source: str
    quality: str = "legacy_unverified"
    checksum: str | None = None
    notes: str = ""
    revision: str | None = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if self.quality not in {"legacy_unverified", "synthetic", "synthetic_fit", "estimated",
                               "telemetry_derived", "real_data_fit"}:
            raise ValueError("unsupported provenance quality")
        if not isinstance(self.source, str) or not self.source:
            raise ValueError("provenance source must be a nonempty string")


@dataclass(frozen=True)
class CompoundParameters:
    t_base: float
    d1: float
    d2: float
    l_max: int
    code: str = ""
    metrics: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if finite_number("t_base", self.t_base, 0) == 0:
            raise ValueError("t_base must be positive")
        finite_number("d1", self.d1, 0)
        finite_number("d2", self.d2, 0)
        integer("l_max", self.l_max, 1)


@dataclass(frozen=True)
class ModelProfile:
    id: str
    circuit: str
    total_laps: int
    pit_loss: float
    alpha_fuel: float
    gamma_track: float
    t_ref: float
    compounds: Dict[str, CompoundParameters]
    provenance: SourceProvenance
    schema_version: int = 1

    def __post_init__(self):
        if not isinstance(self.id, str) or not isinstance(self.circuit, str) or not self.id or not self.circuit:
            raise ValueError("profile id and circuit must not be empty")
        integer("schema_version", self.schema_version, 1)
        if self.schema_version != 1:
            raise ValueError("unsupported model profile schema_version")
        integer("total_laps", self.total_laps, 1)
        for name in ("pit_loss", "alpha_fuel", "gamma_track"):
            finite_number(name, getattr(self, name), 0)
        if finite_number("t_ref", self.t_ref, 0) == 0:
            raise ValueError("t_ref must be positive for the legacy relative-temperature model")
        if set(self.compounds) != set(COMPOUNDS):
            raise ValueError(f"compounds must contain exactly {COMPOUNDS}")
        if not all(isinstance(p, CompoundParameters) for p in self.compounds.values()):
            raise ValueError("compounds must contain CompoundParameters")

    def snapshot(self) -> dict:
        """A detached JSON-compatible snapshot, never an alias to model settings."""
        return asdict(self)


@dataclass(frozen=True)
class RuleConfig:
    min_stops: int = 1
    max_stops: int = 3
    min_stint_length: int = 4
    min_compounds: int = 2
    allow_same_compound: bool = True
    cliff_mode: Literal["hard", "soft"] = "soft"
    fia_penalty: float = 100000.0
    lap_mismatch_penalty: float = 500.0
    constraint_penalty: float = 100000.0
    cliff_linear: float = 50.0
    cliff_quadratic: float = 5.0

    def __post_init__(self):
        integer("min_stops", self.min_stops)
        integer("max_stops", self.max_stops)
        integer("min_stint_length", self.min_stint_length, 1)
        integer("min_compounds", self.min_compounds, 1)
        if self.max_stops < self.min_stops or self.min_compounds > len(COMPOUNDS):
            raise ValueError("inconsistent stop/compound constraints")
        if not isinstance(self.allow_same_compound, bool):
            raise ValueError("allow_same_compound must be boolean")
        if self.cliff_mode not in ("hard", "soft"):
            raise ValueError("cliff_mode must be hard or soft")
        for name in ("fia_penalty", "lap_mismatch_penalty", "constraint_penalty",
                     "cliff_linear", "cliff_quadratic"):
            finite_number(name, getattr(self, name), 0)

    def cliff_penalty(self, length: int, limit: int) -> float:
        over = max(0, length - limit)
        return self.cliff_linear * over + self.cliff_quadratic * over * over
"""Shared analytical model; thermal correction is semi-empirical, not tyre-core dynamics."""

from copy import deepcopy

from tyre.derivatives import closed_form_stint_degradation, closed_form_stint_lap_time
from tyre.thermal import THERMAL_COEFFICIENTS, adjust_degradation_parameters

from ..config import configuration_hash, load_model_profile
from ..schemas import ModelProfile, finite_number, integer


class AnalyticalTyreModel:
    def __init__(self, profile: ModelProfile | str = "legacy_monza", *,
                 t_track: float | None = None, t_ref: float | None = None):
        self.profile = deepcopy(load_model_profile(profile) if isinstance(profile, str) else profile)
        if not isinstance(self.profile, ModelProfile):
            raise ValueError("profile must be a ModelProfile or known profile ID")
        self.track = self.profile.circuit
        self.total_laps = self.profile.total_laps
        self.pit_loss = self.profile.pit_loss
        self.alpha_fuel = self.profile.alpha_fuel
        self.gamma_track = self.profile.gamma_track
        self.t_ref = finite_number("t_ref", self.profile.t_ref if t_ref is None else t_ref, 0)
        if self.t_ref == 0:
            raise ValueError("t_ref must be positive")
        self.base_times = {c: p.t_base for c, p in self.profile.compounds.items()}
        self.nominal_deg_coeffs = {c: (p.d1, p.d2) for c, p in self.profile.compounds.items()}
        self.nominal_safe_limits = {c: p.l_max for c, p in self.profile.compounds.items()}
        self.set_track_temperature(self.t_ref if t_track is None else t_track)

    @classmethod
    def from_profile(cls, profile: ModelProfile | str, **kwargs):
        return cls(profile, **kwargs)

    def snapshot(self) -> dict:
        result = self.profile.snapshot()
        result.update(total_laps=self.total_laps, pit_loss=self.pit_loss,
                      alpha_fuel=self.alpha_fuel, gamma_track=self.gamma_track,
                      t_ref=self.t_ref, t_track=self.t_track,
                      effective_base_times=dict(self.base_times),
                      effective_deg_coeffs=deepcopy(self.deg_coeffs),
                      effective_safe_limits=dict(self.safe_limits))
        return result

    @property
    def configuration_hash(self) -> str:
        return configuration_hash(self.snapshot())

    def set_track_temperature(self, t_track: float) -> None:
        self.t_track = finite_number("t_track", t_track)
        self._update_thermal_coefficients()

    def _update_thermal_coefficients(self) -> None:
        self.delta_t = (self.t_track - self.t_ref) / self.t_ref
        self.deg_coeffs = {
            c: adjust_degradation_parameters(c, d1, d2, self.t_track, self.t_ref)
            for c, (d1, d2) in self.nominal_deg_coeffs.items()
        }
        self.safe_limits = {}
        for c, limit in self.nominal_safe_limits.items():
            reduction = int(round(limit * 0.20 * min(1.5, self.delta_t))) if self.delta_t > 0.20 else 0
            self.safe_limits[c] = max(min(8, limit), limit - reduction)

    def predict_lap_time(self, compound: str, tyre_age: int, race_lap: int,
                         total_laps: int | None = None, **kwargs) -> float:
        d1, d2 = self.deg_coeffs[compound]
        n = self.total_laps if total_laps is None else total_laps
        return float(self.base_times[compound] + d1 * tyre_age + d2 * tyre_age ** 2
                     + self.alpha_fuel * (n - race_lap) - self.gamma_track * race_lap)

    def marginal_degradation(self, compound: str, age: float) -> float:
        d1, d2 = self.deg_coeffs[compound]
        return float(d1 + 2 * d2 * max(1.0, age))

    def degradation_acceleration(self, compound: str) -> float:
        return float(2 * self.deg_coeffs[compound][1])

    def discrete_step_jump(self, compound: str, age: int) -> float:
        return self.marginal_degradation(compound, age) + self.deg_coeffs[compound][1]

    def closed_form_stint_degradation(self, compound: str, length: int, initial_age: int = 0) -> float:
        integer("initial_age", initial_age)
        return float(closed_form_stint_degradation(length, *self.deg_coeffs[compound], initial_age))

    def closed_form_stint_lap_time(self, compound: str, length: int, start_lap: int,
                                   total_laps: int | None = None, initial_age: int = 0) -> float:
        integer("initial_age", initial_age)
        d1, d2 = self.deg_coeffs[compound]
        return float(closed_form_stint_lap_time(
            length, start_lap, self.total_laps if total_laps is None else total_laps,
            self.base_times[compound], d1, d2, self.alpha_fuel, self.gamma_track, initial_age))

    def get_safe_limit(self, compound: str) -> int:
        return self.safe_limits[compound]
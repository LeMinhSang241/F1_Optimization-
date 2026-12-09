"""Compatibility name for the shared, explicitly profiled analytical model."""

from f1lab.models.tyre import AnalyticalTyreModel
from tyre.thermal import THERMAL_COEFFICIENTS


class PirelliPhysicsTyreModel(AnalyticalTyreModel):
    def __init__(self, track="Monza", t_track=None, t_ref=None, *, profile=None):
        if profile is None:
            profiles = {"monza": "legacy_monza", "silverstone": "legacy_silverstone"}
            if not isinstance(track, str) or track.lower() not in profiles:
                raise ValueError(f"unknown circuit {track!r}; choose an explicit model profile")
            profile = profiles[track.lower()]
        super().__init__(profile, t_track=t_track, t_ref=t_ref)
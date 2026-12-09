"""Explicit physical entry/service/exit branch state; never scalar lap-time adds."""
from dataclasses import dataclass
import math

from ..schemas import finite_number
from ..tracks.geometry import TrackGeometry


def estimate_pit_loss(track,vehicle=None,service_s=None,pace="balanced"):
    """Uncalibrated surrogate green-flag incremental physical pit loss, seconds.

    Branch speed-limit time + stationary service + stop/start and entry braking
    estimates minus the periodic green route time bypassed. Real engine pits
    integrate forces and traffic instead; residual is not an exact-reference gap.
    """
    from ..physics.vehicle import VehicleParameters, TyreState
    from ..physics.speed_profile import build_speed_profile
    p=VehicleParameters.from_value(vehicle)
    service=p.pit_service_s if service_s is None else finite_number("pit_service_s",service_s,0)
    branch=sum(math.dist(a,b) for a,b in zip(track.pit_path["points"],track.pit_path["points"][1:]))
    profile=build_speed_profile(track,p,TyreState("Medium"),pace)
    exit_s=track.pit_path["exit_s_m"]
    bypass=sum((exit_s/40)/max(1.,profile.speed_at(exit_s*(i+.5)/40)) for i in range(40))
    mass=p.dry_mass_kg+10.
    acceleration=min(12.,p.max_drive_force_n/mass)
    stop_start=p.pit_speed_mps/(2*8.)+p.pit_speed_mps/(2*acceleration)
    entry=max(0.,profile.speed_at(0.)-p.pit_speed_mps)/(2*8.)
    return max(0.,branch/p.pit_speed_mps+service+stop_start+entry-bypass)


@dataclass
class PitState:
    state: str = "track"
    distance_m: float = 0.
    service_remaining_s: float = 0.
    service_completed: bool = False
    entry_time_s: float | None = None
    boundary_progress_m: float = 0.

    def to_dict(self):
        return dict(vars(self))


class PitLaneManager:
    def __init__(self,track,vehicle,service_s=None):
        self.source_track=track
        self.vehicle=vehicle
        self.service_s=vehicle.pit_service_s if service_s is None else finite_number("pit_service_s",service_s,0)
        if self.service_s>120:
            raise ValueError("pit_service_s must be <=120")
        path=[tuple(p) for p in track.pit_path["points"]]
        # A periodic extension makes sampling easy; only the forward branch is
        # traversed. Route length excludes the closing chord.
        self.path_points=path
        self.branch_length_m=sum(math.dist(a,b) for a,b in zip(path,path[1:]))
        path.append(path[0])
        self.geometry=TrackGeometry(id=track.id+"-pit",name=track.name+" estimated pit",points=tuple(path),
            width_m=4.,provenance={"quality":"estimated"},pit_path={"internal":True})
        self.service_distance_m=self.branch_length_m*track.pit_path.get("service_fraction",.45)
        self.exit_s_m=track.pit_path["exit_s_m"]

    def begin(self,boundary_progress_m,time_s):
        return PitState("entry",0.,self.service_s,False,time_s,boundary_progress_m)

    def progress_on_main(self,pit):
        return pit.boundary_progress_m+min(1.,pit.distance_m/self.branch_length_m)*self.exit_s_m

    def target_speed(self,pit):
        if pit.state=="service":
            return 0.
        if not pit.service_completed:
            remaining=max(0.,self.service_distance_m-pit.distance_m)
            # Comfortable deceleration to a full stop, before the service marker.
            return min(self.vehicle.pit_speed_mps,math.sqrt(2*8.*remaining))
        return self.vehicle.pit_speed_mps

    def estimated_incremental_loss(self,reference_speed_mps=60.):
        return self.branch_length_m/self.vehicle.pit_speed_mps+self.service_s-self.exit_s_m/max(1.,reference_speed_mps)

"""Curvature/grip speed envelope with cyclic drive and braking constraints."""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
import math

from ..tracks.geometry import TrackGeometry
from ..schemas import finite_number
from .vehicle import G, VehicleParameters, TyreState, force_limits, load_pace_presets, tyre_grip, validate_propulsion


@dataclass(frozen=True)
class SpeedProfile:
    track: TrackGeometry
    speeds_mps: tuple[float,...]
    lateral_limits_mps: tuple[float,...]
    lap_time_s: float
    grip: float
    mass_kg: float
    pace: str

    def speed_at(self,progress_m):
        s=progress_m%self.track.length_m
        i=min(len(self.speeds_mps)-1,bisect_right(self.track.s_m,s)-1)
        j=(i+1)%len(self.speeds_mps)
        u=(s-self.track.s_m[i])/(self.track.s_m[i+1]-self.track.s_m[i])
        return self.speeds_mps[i]+u*(self.speeds_mps[j]-self.speeds_mps[i])

    def to_dict(self):
        return {"s_m":list(self.track.s_m[:-1]),"speed_mps":list(self.speeds_mps),
                "lateral_limit_mps":list(self.lateral_limits_mps),"lap_time_s":self.lap_time_s,
                "grip":self.grip,"mass_kg":self.mass_kg,"pace":self.pace,
                "quality":"estimated_uncalibrated_speed_envelope"}


# Geometry dataclasses contain dict metadata and are intentionally not hashed.
_LINE_CACHE={}


def racing_line_geometry(track:TrackGeometry,racing_line="center"):
    if racing_line not in ("center","balanced","late_apex"):
        raise ValueError(f"unsupported racing_line {racing_line!r}")
    if racing_line=="center":
        return track
    key=(track.id,track.provenance.get("geometry_sha256",id(track)),racing_line)
    if key in _LINE_CACHE:
        return _LINE_CACHE[key]
    offsets=[]
    for s in track.s_m[:-1]:
        # An intentionally small geometric perturbation, not claimed optimal.
        k=track.sample(s+(18. if racing_line=="late_apex" else 0.))[3]
        offsets.append(-min(1.2,track.width_m*.1)*math.tanh(k*70))
    for _ in range(4):
        offsets=[(offsets[i-1]+2*offsets[i]+offsets[(i+1)%len(offsets)])/4 for i in range(len(offsets))]
    points=[]
    for s,offset in zip(track.s_m[:-1],offsets):
        x,y,h,_=track.sample(s)
        points.append((x-math.sin(h)*offset,y+math.cos(h)*offset))
    points.append(points[0])
    result=TrackGeometry(id=track.id,name=track.name,points=tuple(points),width_m=track.width_m,
        pit_path=track.pit_path,provenance={**track.provenance,"racing_line":racing_line,"racing_line_quality":"estimated"},
        metadata={**track.metadata,"source_center_length_m":track.length_m})
    if len(_LINE_CACHE)>=128:
        _LINE_CACHE.pop(next(iter(_LINE_CACHE)))
    _LINE_CACHE[key]=result
    return result


def build_speed_profile(track,vehicle=None,tyre=None,pace="balanced",*,temperature_c=30.,
                        safe_limits=None,fuel_kg=10.,grip_factor=1.,aero_factor=1.,racing_line="center"):
    vehicle=VehicleParameters.from_value(vehicle)
    if isinstance(tyre,str):
        tyre=TyreState(tyre)
    if isinstance(tyre,dict):
        tyre=TyreState(**tyre)
    tyre=TyreState() if tyre is None else tyre
    presets=load_pace_presets()["presets"]
    if pace not in presets:
        raise ValueError(f"unsupported pace {pace!r}")
    params=presets[pace]
    track=racing_line_geometry(track,racing_line)
    mass=vehicle.dry_mass_kg+finite_number("fuel_kg",fuel_kg,0)
    mu=tyre_grip(tyre,temperature_c,safe_limits)*finite_number("grip_factor",grip_factor,.1)
    aero=finite_number("aero_factor",aero_factor,.1)
    effective_mu=mu*params["grip_utilization"]
    validate_propulsion(vehicle,mass,effective_mu,params["throttle_limit"])
    # Periodic flat laps cannot sustain a speed above the force/power-vs-drag
    # equilibrium. Solve this monotone straight-line balance, including tyre
    # traction, rather than seeding every straight at a curvature-only limit.
    def straight_net_force(speed):
        limits=force_limits(vehicle,speed,mass,effective_mu,0.,aero)
        return limits["drive_n"]*params["throttle_limit"]-limits["drag_n"]-limits["rolling_n"]
    terminal=vehicle.max_speed_mps
    if straight_net_force(terminal)<0.:
        lower,upper=0.,terminal
        for _ in range(48):
            midpoint=(lower+upper)/2.
            if straight_net_force(midpoint)>=0.:
                lower=midpoint
            else:
                upper=midpoint
        terminal=lower
    if terminal<1e-4:
        raise ValueError("no positive sustainable speed for vehicle at this mass/grip/pace")
    lateral=[]
    for k in track.curvature[:-1]:
        denominator=abs(k)-effective_mu*.5*vehicle.air_density_kg_m3*vehicle.downforce_area_m2*aero/mass
        limit=vehicle.max_speed_mps if denominator<=1e-10 else math.sqrt(effective_mu*G/denominator)
        lateral.append(min(terminal,max(1e-4,min(vehicle.max_speed_mps,limit)*params["speed_margin"])))
    speeds=list(lateral)
    n=len(speeds)
    # Cyclic passes handle start-line braking too; no standing-start approximation.
    # Signed net acceleration is essential: a power-limited car can decelerate
    # even at full throttle. Bounds are monotone reductions and iterated to a
    # physically consistent fixed envelope rather than silently stopping at5.
    for _ in range(100):
        changed=False
        for i in range(n):
            j=(i+1)%n
            ds=track.s_m[i+1]-track.s_m[i]
            lim=force_limits(vehicle,speeds[i],mass,effective_mu,track.curvature[i],aero)
            acceleration=(lim["drive_n"]*params["throttle_limit"]-lim["drag_n"]-lim["rolling_n"])/mass
            bound=math.sqrt(max(0.,speeds[i]**2+2*acceleration*ds))
            if speeds[j]>bound+1e-8:
                speeds[j]=bound; changed=True
        for i in reversed(range(n)):
            j=(i+1)%n
            ds=track.s_m[i+1]-track.s_m[i]
            lim=force_limits(vehicle,speeds[j],mass,effective_mu,track.curvature[j],aero)
            deceleration=(lim["brake_n"]+lim["drag_n"]+lim["rolling_n"])/mass
            bound=math.sqrt(speeds[j]**2+2*deceleration*ds)
            if speeds[i]>bound+1e-8:
                speeds[i]=bound; changed=True
        if not changed:
            break
    else:
        raise ValueError("speed envelope constraints did not converge; unsupported vehicle/track resolution")
    if min(speeds)<1e-4:
        raise ValueError("speed envelope has no positive traversable solution; increase geometry resolution or propulsion")
    lap_time=sum(2*(track.s_m[i+1]-track.s_m[i])/(speeds[i]+speeds[(i+1)%n]) for i in range(n))
    return SpeedProfile(track,tuple(speeds),tuple(lateral),lap_time,mu,mass,pace)

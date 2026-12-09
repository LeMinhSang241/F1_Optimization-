"""Deterministic reduced-order planar, force-limited Frenet bicycle model.

The engine integrates speed and route position at fixed dt; lap times are outputs.
Vertical load, drag, power, a combined friction circle and distance/load tyre wear
are explicit. This is neither a calibrated F1 car nor a transient slip tyre model.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace
import json
import math
import sys
from pathlib import Path

from ..schemas import COMPOUNDS, finite_number

_SOURCE_CONFIG_ROOT=Path(__file__).resolve().parents[2]/"configs"
CONFIG_ROOT=_SOURCE_CONFIG_ROOT if (_SOURCE_CONFIG_ROOT/"vehicle_presets.json").is_file() else Path(sys.prefix)/"share"/"f1lab"/"configs"
G=9.80665


def load_vehicle_presets():
    return json.loads((CONFIG_ROOT/"vehicle_presets.json").read_text(encoding="utf-8"))


def load_pace_presets():
    return json.loads((CONFIG_ROOT/"pace_presets.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class VehicleParameters:
    id: str = "generic_f1_estimated"
    dry_mass_kg: float = 798.0
    wheelbase_m: float = 3.6
    power_w: float = 720000.0
    max_drive_force_n: float = 16000.0
    max_brake_force_n: float = 42000.0
    drag_area_m2: float = 1.15
    downforce_area_m2: float = 3.8
    rolling_resistance: float = .015
    air_density_kg_m3: float = 1.225
    max_speed_mps: float = 100.0
    fuel_burn_kg_m: float = .00028
    length_m: float = 5.6
    width_m: float = 2.0
    pit_speed_mps: float = 80/3.6
    pit_service_s: float = 2.5

    def __post_init__(self):
        ranges={"dry_mass_kg":(100,3000),"wheelbase_m":(1,8),"power_w":(1000,2e6),
                "max_drive_force_n":(100,1e5),"max_brake_force_n":(100,2e5),
                "drag_area_m2":(.05,10),"downforce_area_m2":(0,20),"rolling_resistance":(0,.2),
                "air_density_kg_m3":(.5,2),"max_speed_mps":(5,150),"fuel_burn_kg_m":(0,.005),
                "length_m":(1,10),"width_m":(.5,4),"pit_speed_mps":(1,40),"pit_service_s":(0,120)}
        if not isinstance(self.id,str) or not self.id:
            raise ValueError("vehicle.id must be nonempty")
        for name,(lower,upper) in ranges.items():
            value=finite_number(f"vehicle.{name}",getattr(self,name))
            if not lower<=value<=upper:
                raise ValueError(f"vehicle.{name} must be in [{lower},{upper}]")

    @classmethod
    def from_value(cls,value=None):
        if isinstance(value,cls):
            return value
        config=load_vehicle_presets()
        if value is None or value=={}:
            value={}
        if isinstance(value,str):
            value={"id":value}
        if not isinstance(value,dict):
            raise ValueError("vehicle must be a preset id or parameter object")
        preset_id=value.get("id",config["default"])
        if preset_id not in config["presets"]:
            raise ValueError(f"unknown vehicle preset {preset_id!r}")
        keys={f.name for f in fields(cls)}
        unknown=set(value)-keys
        if unknown:
            raise ValueError(f"unknown vehicle parameters: {sorted(unknown)}")
        params={k:v for k,v in config["presets"][preset_id].items() if k in keys}
        params.update(value)
        return cls(**params)

    def snapshot(self):
        result=asdict(self)
        result["provenance"]={"quality":"estimated","source":"generic reduced-order assumptions; no telemetry calibration"}
        return result


@dataclass(frozen=True)
class TyreState:
    compound: str = "Medium"
    age_laps: float = 0.0
    wear: float = 0.0

    def __post_init__(self):
        if self.compound not in COMPOUNDS:
            raise ValueError("unknown tyre compound")
        finite_number("tyre age",self.age_laps,0)
        finite_number("wear",self.wear,0)


def tyre_parameters(compound, safe_limits=None):
    # Do not interpret fitted d1/d2 seconds as μ, stiffness or a friction curve.
    base={"Soft":(1.76,22.,.28),"Medium":(1.66,35.,.25),"Hard":(1.56,48.,.22)}
    if compound not in base:
        raise ValueError("unknown tyre compound")
    mu,life,loss=base[compound]
    if safe_limits is not None:
        life=finite_number(f"{compound} life_laps",safe_limits[compound],1)
    return {"fresh_mu":mu,"life_laps":life,"wear_grip_loss":loss,"quality":"estimated"}


def tyre_grip(tyre: TyreState, temperature_c=30.0, safe_limits=None):
    params=tyre_parameters(tyre.compound,safe_limits)
    temperature_c=finite_number("temperature_c",temperature_c)
    thermal=max(.65,1.-.00028*(temperature_c-30.)**2)
    # Continuous decline; extra wear beyond the declared life scale is a soft cliff.
    reduction=params["wear_grip_loss"]*min(tyre.wear,1.)+.36*max(0.,tyre.wear-1.)
    return max(.45,params["fresh_mu"]*thermal*max(.25,1.-reduction))


@dataclass(frozen=True)
class VehicleState:
    progress_m: float = 0.0
    speed_mps: float = 0.0
    lateral_m: float = 0.0
    heading_error_rad: float = 0.0
    x_m: float = 0.0
    y_m: float = 0.0
    heading_rad: float = 0.0
    lateral_speed_mps: float = 0.0
    yaw_rate_rad_s: float = 0.0
    fuel_kg: float = 10.0
    tyre: TyreState = TyreState()
    acceleration_mps2: float = 0.0
    lateral_acceleration_mps2: float = 0.0
    friction_utilization: float = 0.0
    slip_rad: float = 0.0
    grip: float = 1.66
    elapsed_s: float = 0.0

    def __post_init__(self):
        for f in fields(self):
            if f.name!="tyre":
                finite_number(f"state.{f.name}",getattr(self,f.name))
        if self.speed_mps<0 or self.fuel_kg<0:
            raise ValueError("negative speed/fuel")
        if not isinstance(self.tyre,TyreState):
            raise ValueError("state.tyre must be TyreState")

    def to_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class ControlAction:
    throttle: float = 0.0
    brake: float = 0.0
    steer_rad: float = 0.0

    def __post_init__(self):
        for name in ("throttle","brake","steer_rad"):
            finite_number(name,getattr(self,name))
        if not 0<=self.throttle<=1 or not 0<=self.brake<=1 or abs(self.steer_rad)>.65:
            raise ValueError("action requires throttle/brake in [0,1], steer in [-.65,.65]")


def normal_load(vehicle, mass_kg, speed_mps, aero_factor=1.0):
    return mass_kg*G+.5*vehicle.air_density_kg_m3*vehicle.downforce_area_m2*speed_mps**2*aero_factor


def force_limits(vehicle, speed_mps, mass_kg, mu, curvature=0., aero_factor=1.):
    load=normal_load(vehicle,mass_kg,speed_mps,aero_factor)
    capacity=mu*load
    lateral=min(capacity,abs(mass_kg*speed_mps**2*curvature))
    longitudinal=math.sqrt(max(0.,capacity**2-lateral**2))
    drive=min(vehicle.max_drive_force_n,vehicle.power_w/max(speed_mps,8.),longitudinal)
    brake=min(vehicle.max_brake_force_n,longitudinal)
    drag=.5*vehicle.air_density_kg_m3*vehicle.drag_area_m2*speed_mps**2
    rolling=vehicle.rolling_resistance*mass_kg*G
    return {"normal_n":load,"capacity_n":capacity,"lateral_n":lateral,
            "longitudinal_n":longitudinal,"drive_n":drive,"brake_n":brake,
            "drag_n":drag,"rolling_n":rolling}


def validate_propulsion(vehicle, mass_kg, mu, throttle_limit=1.):
    """Reject stationary race setups that cannot overcome rolling resistance.

    Low-power vehicles remain valid parameter objects for force-step tests or
    coasting studies; a periodic lap/race requires an achievable standing start.
    """
    launch=force_limits(vehicle,0.,mass_kg,mu)
    if launch["drive_n"]*throttle_limit<=launch["rolling_n"]+1e-9:
        raise ValueError("vehicle cannot propel itself from rest against rolling resistance at this mass/grip/pace")


def step_vehicle(state: VehicleState, action: ControlAction | dict, environment: dict, dt_s: float) -> VehicleState:
    """One semi-implicit physical step; no target-lap-time interpolation.

    environment: vehicle, track (optional), curvature_1_m, temperature_c,
    grip_factor, aero_factor, wear_multiplier, safe_limits, track_length_m.
    Frenet coordinates are route-relative 2D bicycle dynamics; without a track,
    x/y integrate Cartesian velocity. No lateral state is reset by this function.
    """
    dt_s=finite_number("dt_s",dt_s)
    if not 0<dt_s<=.2:
        raise ValueError("dt_s must be in (0,.2]")
    if isinstance(action,dict):
        action=ControlAction(**action)
    if not isinstance(state,VehicleState) or not isinstance(action,ControlAction):
        raise ValueError("state/action type mismatch")
    p=environment.get("vehicle")
    if not isinstance(p,VehicleParameters):
        p=VehicleParameters.from_value(p)
    track=environment.get("track")
    temperature=finite_number("temperature_c",environment.get("temperature_c",30.))
    grip_factor=finite_number("grip_factor",environment.get("grip_factor",1.),.1)
    aero=finite_number("aero_factor",environment.get("aero_factor",1.),.1)
    wear_multiplier=finite_number("wear_multiplier",environment.get("wear_multiplier",1.),0)
    safe=environment.get("safe_limits")
    mu=tyre_grip(state.tyre,temperature,safe)*grip_factor
    curvature=track.sample(state.progress_m)[3] if track is not None else finite_number("curvature_1_m",environment.get("curvature_1_m",0.))
    mass=p.dry_mass_kg+state.fuel_kg
    speed=state.speed_mps
    requested_curvature=math.tan(action.steer_rad)/p.wheelbase_m
    limits=force_limits(p,speed,mass,mu,requested_curvature,aero)
    # Lateral demand is priority; remaining friction goes to acceleration/braking.
    requested_lateral=mass*speed*speed*requested_curvature
    lateral_force=max(-limits["capacity_n"],min(limits["capacity_n"],requested_lateral))
    max_longitudinal=math.sqrt(max(0.,limits["capacity_n"]**2-lateral_force**2))
    drive=min(p.max_drive_force_n,p.power_w/max(speed,8.))*action.throttle
    brake=p.max_brake_force_n*action.brake
    tyre_long=max(-max_longitudinal,min(max_longitudinal,drive-brake))
    acceleration=(tyre_long-limits["drag_n"]-(limits["rolling_n"] if speed>.01 or drive>0 else 0.))/mass
    new_speed=max(0.,min(p.max_speed_mps,speed+acceleration*dt_s))
    avg_speed=.5*(speed+new_speed)
    # Midpoint heading improves step-size convergence at tight turns.
    yaw=lateral_force/(mass*max(speed,.5)) if speed>.05 else 0.
    denom=max(.3,1.-curvature*state.lateral_m)
    sdot=avg_speed*math.cos(state.heading_error_rad)/denom
    error_rate=yaw-curvature*sdot
    midpoint_error=state.heading_error_rad+.5*error_rate*dt_s
    sdot=max(0.,avg_speed*math.cos(midpoint_error)/denom)
    lateral_speed=avg_speed*math.sin(midpoint_error)
    distance=sdot*dt_s
    progress=state.progress_m+distance
    lateral=state.lateral_m+lateral_speed*dt_s
    heading_error=max(-math.pi/2,min(math.pi/2,state.heading_error_rad+error_rate*dt_s))
    if track is not None:
        x,y,heading,_=track.sample(progress)
        x-=math.sin(heading)*lateral
        y+=math.cos(heading)*lateral
        heading+=heading_error
    else:
        heading=state.heading_rad+yaw*dt_s
        x=state.x_m+avg_speed*math.cos(state.heading_rad+.5*yaw*dt_s)*dt_s
        y=state.y_m+avg_speed*math.sin(state.heading_rad+.5*yaw*dt_s)*dt_s
    length=finite_number("track_length_m",environment.get("track_length_m",track.length_m if track is not None else 5000.),100)
    params=tyre_parameters(state.tyre.compound,safe)
    utilization=math.hypot(tyre_long,lateral_force)/max(1.,limits["capacity_n"])
    # Mostly distance wear with modest explicit load/temp acceleration; age is distance, not a reset each lap.
    thermal_wear=1.+max(0.,temperature-30.)*.012
    wear_increment=distance/(length*params["life_laps"])*wear_multiplier*(.65+.35*utilization**2)*thermal_wear
    tyre=TyreState(state.tyre.compound,state.tyre.age_laps+distance/length,state.tyre.wear+wear_increment)
    fuel=max(0.,state.fuel_kg-abs(distance)*p.fuel_burn_kg_m)
    return VehicleState(progress_m=progress,speed_mps=new_speed,lateral_m=lateral,
        heading_error_rad=heading_error,x_m=x,y_m=y,heading_rad=heading,
        lateral_speed_mps=lateral_speed,yaw_rate_rad_s=yaw,fuel_kg=fuel,tyre=tyre,
        acceleration_mps2=(new_speed-speed)/dt_s,lateral_acceleration_mps2=lateral_force/mass,
        friction_utilization=utilization,slip_rad=math.atan2(lateral_speed,max(avg_speed,.5)),
        grip=mu,elapsed_s=state.elapsed_s+dt_s)


class VehicleDynamics2D:
    def __init__(self,vehicle=None):
        self.vehicle=VehicleParameters.from_value(vehicle)

    def reset(self,**kwargs):
        return VehicleState(**kwargs)

    def step(self,state,action,environment,dt_s):
        return step_vehicle(state,action,{**environment,"vehicle":self.vehicle},dt_s)

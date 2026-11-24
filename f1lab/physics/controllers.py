"""Fixed deterministic speed/steering presets; observations only, no event foresight."""
import math

from .vehicle import ControlAction, G, VehicleParameters, load_pace_presets, normal_load, tyre_grip


class PresetController:
    def __init__(self,vehicle=None,pace="balanced"):
        self.vehicle=VehicleParameters.from_value(vehicle)
        presets=load_pace_presets()["presets"]
        if pace not in presets:
            raise ValueError(f"unsupported pace {pace!r}")
        self.pace=pace
        self.parameters=presets[pace]

    def act(self,state,track,profile,*,speed_cap_mps=None,lateral_target_m=0.,grip_factor=1.,
            aero_factor=1.,temperature_c=30.,safe_limits=None):
        p=self.vehicle
        speed=state.speed_mps
        # Preview catches tighter corners slightly before the envelope samples.
        target=min(profile.speed_at(state.progress_m),profile.speed_at(state.progress_m+max(2.,speed*.25)))
        # The periodic envelope can use near-limit braking; a feedback controller
        # needs an earlier, lower-deceleration preview to avoid overspeed that
        # consumes all lateral grip and leaves no braking force in a hairpin.
        # This uses only visible track geometry/envelope, not future events.
        for preview_m in (12.,25.,45.,75.,120.,180.,260.,360.):
            future=profile.speed_at(state.progress_m+preview_m)
            target=min(target,math.sqrt(future*future+2.*8.*preview_m))
        # Envelope is periodic and quasi-static; transient heading/offset error
        # needs extra speed headroom rather than a magical path clamp.
        target*=max(.68,1.-.045*abs(state.lateral_m-lateral_target_m)-.2*abs(state.heading_error_rad))
        if speed_cap_mps is not None:
            target=min(target,max(0.,speed_cap_mps))
        _,_,_,curvature=track.sample(state.progress_m)
        # Stable Frenet route following. Feedforward from actual curvature, small
        # lateral feedback and heading damping. Steering always obeys grip.
        velocity=max(5.,speed)
        correction=-2.0*(state.lateral_m-lateral_target_m)/(velocity*velocity)-2.8*state.heading_error_rad/velocity
        desired_curvature=curvature*math.cos(state.heading_error_rad)/max(.3,1.-curvature*state.lateral_m)+correction
        mu=tyre_grip(state.tyre,temperature_c,safe_limits)*grip_factor
        mass=p.dry_mass_kg+state.fuel_kg
        max_curvature=mu*normal_load(p,mass,speed,aero_factor)/(mass*max(1.,speed**2))
        desired_curvature=max(-max_curvature,min(max_curvature,desired_curvature))
        steer=max(-.65,min(.65,math.atan(p.wheelbase_m*desired_curvature)))
        # Proportional longitudinal control with rolling/aero feedforward.
        error=target-speed
        if error>=0:
            drag=.5*p.air_density_kg_m3*p.drag_area_m2*speed**2+p.rolling_resistance*mass*G
            available=min(p.max_drive_force_n,p.power_w/max(speed,8.))
            throttle=min(self.parameters["throttle_limit"],max(0.,(mass*error*1.8+drag)/available))
            brake=0.
        else:
            throttle=0.
            brake=min(1.,max(0.,-error*mass*2.8/p.max_brake_force_n))
        return ControlAction(throttle,brake,steer)

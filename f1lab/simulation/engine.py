"""Fixed-step reduced-order physical Ghost/Arena engine.

Every tick integrates forces/grip/steering/wear; periodic speed profiles are only
controller envelopes, never lap-time animation. See docs/physics_model.md for
explicit approximations and unsupported professional-racing phenomena.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
import math
import re

from ..config import configuration_hash, resolve_model, resolve_rules
from ..schemas import finite_number, integer
from ..tracks.catalog import TrackCatalog, track_from_scenario
from ..tracks.geometry import TrackGeometry
from ..physics.vehicle import VehicleParameters, VehicleState, TyreState, ControlAction, step_vehicle, load_pace_presets, tyre_grip, validate_propulsion
from ..physics.controllers import PresetController
from ..physics.speed_profile import build_speed_profile, racing_line_geometry
from ..strategy.evaluators import validate_strategy
from .events import generate_event_schedule, active_environment
from .interactions import interaction_observations, enforce_safety_order
from .pit import PitLaneManager, PitState


@dataclass
class _Car:
    id: str
    name: str
    color: str
    strategy: list
    pace: str
    racing_line: str
    route: TrackGeometry
    controller: PresetController
    state: VehicleState
    grid_index: int
    report: dict
    replan: bool = False
    status: str = "running"
    completed_laps: int = 0
    stint_index: int = 0
    stops: int = 0
    finish_time_s: float | None = None
    lap_start_s: float = 0.
    stint_start_s: float = 0.
    stint_start_lap: int = 1
    pit: PitState = field(default_factory=PitState)
    lap_records: list = field(default_factory=list)
    stint_records: list = field(default_factory=list)
    checkpoint_records: list = field(default_factory=list)
    profiles: dict = field(default_factory=dict)
    pit_time_s: float = 0.
    lap_pit_time_s: float = 0.
    main_before_pit: float = 0.
    offtrack_reported: bool = False

    def next_boundary_lap(self):
        return sum(length for _,length in self.strategy[:self.stint_index+1]) if self.stint_index<len(self.strategy)-1 else None


class RaceEngine:
    def __init__(self,scenario:dict,track=None):
        if not isinstance(scenario,dict):
            raise ValueError("scenario must be an object")
        # configuration_hash also rejects non-JSON/nonfinite metadata.
        configuration_hash(scenario)
        self.scenario=deepcopy(scenario)
        self.model=resolve_model(scenario)
        self.rules=resolve_rules(scenario)
        self.total_laps=integer("scenario.total_laps",self.model.total_laps,1)
        if self.total_laps>200:
            raise ValueError("scenario.total_laps must be <=200")
        mode=scenario.get("model_mode","full_2d")
        if mode!="full_2d":
            raise ValueError("RaceEngine supports only model_mode='full_2d'; use an evaluator for other model levels")
        self.race_mode=scenario.get("race_mode","ghost")
        if self.race_mode not in ("ghost","arena"):
            raise ValueError("scenario.race_mode must be ghost or arena")
        self.track=track_from_scenario(scenario) if track is None else track
        if not isinstance(self.track,TrackGeometry):
            raise ValueError("track must be TrackGeometry")
        if track is not None and scenario.get("track_id",track.id)!=track.id:
            raise ValueError("scenario.track_id disagrees with supplied track")
        self.vehicle=VehicleParameters.from_value(scenario.get("vehicle"))
        self.dt=finite_number("scenario.timestep_s",scenario.get("timestep_s",.05))
        if not .01<=self.dt<=.1:
            raise ValueError("scenario.timestep_s must be in [.01,.1]")
        self.sample_interval=finite_number("scenario.sample_interval_s",scenario.get("sample_interval_s",.5))
        if not self.dt<=self.sample_interval<=60:
            raise ValueError("scenario.sample_interval_s must be between timestep_s and 60")
        self.max_time=finite_number("scenario.max_time_s",scenario.get("max_time_s") if scenario.get("max_time_s") is not None else self.total_laps*400.+300.,self.dt)
        if self.max_time>200000:
            raise ValueError("scenario.max_time_s must be <=200000")
        self.temperature=finite_number("scenario.temperature_c",scenario.get("temperature_c",30.))
        if not -10<=self.temperature<=80:
            raise ValueError("scenario.temperature_c must be in [-10,80]")
        for key,default in (("dirty_air",True),("collisions",False),("off_track",False),("retain_frames",True)):
            if not isinstance(scenario.get(key,default),bool):
                raise ValueError(f"scenario.{key} must be boolean")
        if self.race_mode=="ghost" and (scenario.get("collisions",False) or scenario.get("off_track",False)):
            raise ValueError("collisions/off_track are Arena-only options")
        from .replanning import validate_replanning_policy
        self._replanning_policy=validate_replanning_policy(scenario.get("replanning_policy"))
        self.schedule=generate_event_schedule(scenario)
        self.pits=PitLaneManager(self.track,self.vehicle,scenario.get("pit_service_s",scenario.get("pit_loss_s")))
        self.time_s=0.; self.tick=0
        self.cars=[]; self.frames=[]; self.events=[]
        self._input_cars=[]; self._initialized=False; self._done=False; self._cancelled=False
        self._event_started=set(); self._event_ended=set()
        self._next_sample=0.
        self._diagnostics={"force_steps":0,"safety_order_constraints":0,"pit_merge_wait_steps":0,"profile_builds":0,
            "max_lateral_m":0.,"route_excursion_count":0,"per_car_max_lateral_m":{}}

    def initialize(self,cars):
        if self._initialized:
            raise ValueError("engine already initialized; create a fresh RaceEngine")
        if not isinstance(cars,list) or not 1<=len(cars)<=32:
            raise ValueError("cars must have 1-32 entries")
        if math.ceil(self.max_time/self.dt)*len(cars)>3_000_000:
            raise ValueError("scenario exceeds 3,000,000 car-step resource bound; lower max_time/laps/roster")
        if self.scenario.get("retain_frames",True) and math.ceil(self.max_time/self.sample_interval)*len(cars)>200000:
            raise ValueError("replay exceeds 200,000 sampled car states; increase sample_interval_s or disable retain_frames")
        seen=set()
        presets=load_pace_presets()["presets"]
        for index,config in enumerate(cars):
            if not isinstance(config,dict):
                raise ValueError(f"cars[{index}] must be object")
            car_id=config.get("id",f"car-{index+1}")
            if not isinstance(car_id,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",car_id) or car_id in seen:
                raise ValueError(f"cars[{index}].id must be unique safe identifier")
            try:
                report=validate_strategy(config.get("strategy"),self.rules,self.total_laps,self.model.safe_limits)
            except (ValueError,TypeError) as exc:
                raise ValueError(f"cars[{index}]({car_id}).strategy: {exc}") from exc
            if not report["is_valid"]:
                raise ValueError(f"cars[{index}]({car_id}).strategy violations: {', '.join(report['violations'])}")
            pace=config.get("pace","balanced"); line=config.get("racing_line","center")
            if pace not in presets:
                raise ValueError(f"cars[{index}].pace unsupported")
            if not isinstance(config.get("replan",False),bool):
                raise ValueError(f"cars[{index}].replan must be boolean")
            route=racing_line_geometry(self.track,line)
            progress=-index*8. if self.race_mode=="arena" else 0.
            x,y,h,_=route.sample(progress)
            state=VehicleState(progress_m=progress,x_m=x,y_m=y,heading_rad=h,
                fuel_kg=route.length_m*self.total_laps*self.vehicle.fuel_burn_kg_m,
                tyre=TyreState(report["strategy"][0][0]))
            validate_propulsion(self.vehicle,self.vehicle.dry_mass_kg+state.fuel_kg,
                tyre_grip(state.tyre,self.temperature,self.model.safe_limits),presets[pace]["throttle_limit"])
            name=config.get("name",car_id); color=config.get("color","#55dfb5")
            if not isinstance(name,str) or len(name)>200 or not isinstance(color,str) or not re.fullmatch(r"#[0-9a-fA-F]{6}",color):
                raise ValueError(f"cars[{index}] name/color invalid")
            self.cars.append(_Car(car_id,name,color,list(report["strategy"]),pace,line,route,
                PresetController(self.vehicle,pace),state,index,report,config.get("replan",False)))
            seen.add(car_id)
        self._input_cars=deepcopy(cars)
        self._initialized=True
        self._sample(force=True)
        return self.snapshot()

    def _profile(self,car,environment,interaction):
        # Coarse physical state bins reduce optimizer/batch cost; actual force
        # integration always uses continuous current wear, fuel and temperature.
        wear=round(car.state.tyre.wear/.025)*.025
        fuel=round(car.state.fuel_kg/3.)*3.
        grip_bin=round(interaction.get("grip_factor",1.)/.025)*.025
        aero_bin=round(interaction.get("aero_factor",1.)/.05)*.05
        key=(car.state.tyre.compound,wear,fuel,environment["temperature_c"],grip_bin,aero_bin)
        if key not in car.profiles:
            if len(car.profiles)>256:
                car.profiles.clear()
            car.profiles[key]=build_speed_profile(car.route,self.vehicle,
                TyreState(car.state.tyre.compound,car.state.tyre.age_laps,wear),car.pace,
                temperature_c=environment["temperature_c"],safe_limits=self.model.safe_limits,fuel_kg=fuel,
                grip_factor=grip_bin,aero_factor=aero_bin)
            self._diagnostics["profile_builds"]+=1
        return car.profiles[key]

    def _process_events(self):
        for event in self.schedule:
            event_id=event["id"]
            if self.time_s>=event["start_s"] and event_id not in self._event_started:
                self._event_started.add(event_id)
                self.events.append({**deepcopy(event),"time_s":self.time_s,"kind":event["kind"]+"_start"})
                if event["kind"] in ("sc","vsc"):
                    for car in sorted(self.cars,key=lambda c:c.id):
                        if car.replan and car.status=="running" and car.pit.state=="track":
                            self._replan_for_flag(car)
            if self.time_s>=event["start_s"]+event["duration_s"] and event_id not in self._event_ended:
                self._event_ended.add(event_id)
                self.events.append({"time_s":self.time_s,"kind":event["kind"]+"_end","event_id":event_id})

    def _replan_for_flag(self,car):
        from .replanning import SnapshotSuffixPlanner
        environment=active_environment(self.schedule,self.time_s,self.temperature)
        planner=SnapshotSuffixPlanner(self,car,environment,**self._replanning_policy)
        decision=planner.solve()
        self.events.append({"time_s":self.time_s,"kind":"replan_decision","car_id":car.id,
            "lap":car.completed_laps+1,**deepcopy(decision),"completed_history_preserved":True})
        if decision["strategy"]!=car.strategy and decision["estimated_gain_s"]>1e-6:
            try:
                self.apply_strategy_update(car.id,decision["strategy"])
                self.events[-1]["method"]="snapshot_suffix_search"
            except ValueError as exc:
                self.events.append({"time_s":self.time_s,"kind":"replan_rejected","car_id":car.id,"message":str(exc)})

    def apply_strategy_update(self,car_id,strategy,*,snapshot_time_s=None):
        """Replace a FULL race plan without rewriting completed stints/history.

        Completed stints must match exactly, the current compound cannot change,
        its planned end cannot be in the past, and age/wear are never reset. A
        current tyre is changed only by the physical pit service state machine.
        """
        if not self._initialized:
            raise ValueError("initialize engine before replanning")
        car=next((c for c in self.cars if c.id==car_id),None)
        if car is None:
            raise ValueError("unknown car_id")
        if snapshot_time_s is not None and abs(finite_number("snapshot_time_s",snapshot_time_s)-self.time_s)>1e-8:
            raise ValueError("stale snapshot; current simulation time differs")
        if car.status!="running" or car.pit.state!="track":
            raise ValueError("cannot replan a finished/DNF/pitting car")
        report=validate_strategy(strategy,self.rules,self.total_laps,self.model.safe_limits)
        if not report["is_valid"]:
            raise ValueError("replacement strategy invalid: "+", ".join(report["violations"]))
        updated=report["strategy"]
        if len(updated)<=car.stint_index or updated[:car.stint_index]!=car.strategy[:car.stint_index]:
            raise ValueError("completed stints are immutable")
        if updated[car.stint_index][0]!=car.state.tyre.compound:
            raise ValueError("continuing a stint cannot change its compound")
        end=sum(n for _,n in updated[:car.stint_index+1])
        if end<=car.completed_laps:
            raise ValueError("new pit boundary is in the completed past")
        before=list(car.strategy)
        age,wear=car.state.tyre.age_laps,car.state.tyre.wear
        car.strategy=list(updated); car.report=report
        self.events.append({"time_s":self.time_s,"kind":"strategy_update","car_id":car.id,
            "lap":car.completed_laps+1,"previous_strategy":before,"strategy":deepcopy(updated),
            "retained_tyre_age_laps":age,"retained_wear":wear,
            "method":"user_full_plan_update","completed_history_preserved":True})
        return {"car_id":car.id,"strategy":deepcopy(car.strategy),"tyre_age_laps":age,"wear":wear}

    @staticmethod
    def _at_fraction(old,new,fraction,progress,route):
        x,y,h,_=route.sample(progress)
        tyre=TyreState(new.tyre.compound,old.tyre.age_laps+(new.tyre.age_laps-old.tyre.age_laps)*fraction,
            old.tyre.wear+(new.tyre.wear-old.tyre.wear)*fraction)
        return replace(new,progress_m=progress,tyre=tyre,
            speed_mps=old.speed_mps+(new.speed_mps-old.speed_mps)*fraction,
            fuel_kg=old.fuel_kg+(new.fuel_kg-old.fuel_kg)*fraction,
            elapsed_s=old.elapsed_s+(new.elapsed_s-old.elapsed_s)*fraction,
            x_m=x-math.sin(h)*new.lateral_m,y_m=y+math.cos(h)*new.lateral_m,heading_rad=h+new.heading_error_rad)

    def _step_track(self,car,environment,interaction):
        profile=self._profile(car,environment,interaction)
        caps=[v for v in (environment["speed_cap_mps"],interaction.get("speed_cap_mps")) if v is not None]
        boundary=car.next_boundary_lap()
        if boundary is not None:
            remaining=boundary*car.route.length_m-car.state.progress_m
            if 0<=remaining<400.:
                caps.append(math.sqrt(self.vehicle.pit_speed_mps**2+2*8.*remaining))
        cap=min(caps) if caps else None
        action=car.controller.act(car.state,car.route,profile,speed_cap_mps=cap,
            lateral_target_m=interaction.get("lateral_target_m",0.),grip_factor=interaction.get("grip_factor",1.),
            aero_factor=interaction.get("aero_factor",1.),temperature_c=environment["temperature_c"],safe_limits=self.model.safe_limits)
        old=car.state
        car.state=step_vehicle(old,action,{"track":car.route,"vehicle":self.vehicle,
            "temperature_c":environment["temperature_c"],"safe_limits":self.model.safe_limits,
            "grip_factor":interaction.get("grip_factor",1.),"aero_factor":interaction.get("aero_factor",1.),
            "wear_multiplier":car.controller.parameters["wear_multiplier"]},self.dt)
        self._diagnostics["force_steps"]+=1
        offset=abs(car.state.lateral_m)
        self._diagnostics["max_lateral_m"]=max(self._diagnostics["max_lateral_m"],offset)
        self._diagnostics["per_car_max_lateral_m"][car.id]=max(self._diagnostics["per_car_max_lateral_m"].get(car.id,0.),offset)
        # Optional off-track is a real lateral-state threshold, not randomness.
        if offset>self.track.width_m/2-self.vehicle.width_m/2:
            self._diagnostics["route_excursion_count"]+=1
            if self.scenario.get("off_track",False):
                car.status="dnf"
                self.events.append({"time_s":self.time_s+self.dt,"kind":"off_track_dnf","car_id":car.id})
            elif not car.offtrack_reported:
                car.offtrack_reported=True
                self.events.append({"time_s":self.time_s+self.dt,"kind":"model_route_excursion","car_id":car.id,
                    "message":"Lateral route excursion with off-track failures disabled; reduced-order limitation."})

    def _finalize_track_step(self,car,old):
        boundary=car.next_boundary_lap()
        next_lap=(car.completed_laps+1)*car.route.length_m
        if car.state.progress_m>=next_lap and car.status=="running":
            fraction=(next_lap-old.progress_m)/max(1e-9,car.state.progress_m-old.progress_m)
            crossing=self.time_s+fraction*self.dt
            car.completed_laps+=1
            record={"car_id":car.id,"lap":car.completed_laps,"stint":car.stint_index+1,
                "compound":car.state.tyre.compound,"tyre_age_laps":car.state.tyre.age_laps,
                "wear":car.state.tyre.wear,"lap_time_s":crossing-car.lap_start_s,
                "running_time":crossing-car.lap_start_s-car.lap_pit_time_s,
                "pit_loss":car.lap_pit_time_s,"elapsed_time":crossing,"time_s":crossing}
            car.lap_records.append(record); car.lap_start_s=crossing; car.lap_pit_time_s=0.
            self.events.append({"time_s":crossing,"kind":"lap_completed","car_id":car.id,"lap":car.completed_laps})
            if car.completed_laps>=self.total_laps:
                car.state=self._at_fraction(old,car.state,fraction,next_lap,car.route)
                car.state=replace(car.state,speed_mps=0.,lateral_speed_mps=0.,yaw_rate_rad_s=0.)
                car.status="finished"; car.finish_time_s=crossing
                self._close_stint(car,crossing,finished=True)
                self.events.append({"time_s":crossing,"kind":"finished","car_id":car.id,"lap":car.completed_laps})
            elif boundary==car.completed_laps:
                car.state=self._at_fraction(old,car.state,fraction,next_lap,car.route)
                car.pit=self.pits.begin(next_lap,crossing)
                car.main_before_pit=next_lap
                # Pit overshoot (<dt) is discarded, giving a documented dt-level
                # error; finish/lap crossing timestamps are interpolated.
                self.events.append({"time_s":crossing,"kind":"pit_entry","car_id":car.id,"lap":car.completed_laps})

    def _close_stint(self,car,time_s,finished=False):
        car.stint_records.append({"car_id":car.id,"stint":car.stint_index+1,"compound":car.state.tyre.compound,
            "start_lap":car.stint_start_lap,"end_lap":car.completed_laps,
            "start_time_s":car.stint_start_s,"end_time_s":time_s,"duration_s":time_s-car.stint_start_s,
            "tyre_age_laps":car.state.tyre.age_laps,"wear":car.state.tyre.wear,"completed":True,
            "ended_by":"finish" if finished else "tyre_service"})

    def _step_pit(self,car,environment):
        pit=car.pit
        car.pit_time_s+=self.dt; car.lap_pit_time_s+=self.dt
        if pit.state=="service":
            pit.service_remaining_s=max(0.,pit.service_remaining_s-self.dt)
            car.state=replace(car.state,speed_mps=0.,elapsed_s=car.state.elapsed_s+self.dt,
                acceleration_mps2=0.,lateral_acceleration_mps2=0.,slip_rad=0.)
            if pit.service_remaining_s<=1e-9:
                self._close_stint(car,self.time_s+self.dt)
                car.stint_index+=1; car.stops+=1
                new_compound=car.strategy[car.stint_index][0]
                car.state=replace(car.state,tyre=TyreState(new_compound))
                car.stint_start_s=self.time_s+self.dt; car.stint_start_lap=car.completed_laps+1
                pit.service_completed=True; pit.state="exit"
                self.events.append({"time_s":self.time_s+self.dt,"kind":"pit_service_complete","car_id":car.id,
                    "compound":new_compound,"stops":car.stops})
            return
        target=self.pits.target_speed(pit)
        if pit.service_completed:
            # An estimated pit may merge immediately before a tight corner.
            # Match the main-route safe envelope *before* reaching the merge;
            # never teleport speed or emerge at22m/s into a12m/s hairpin.
            profile=self._profile(car,environment,{})
            exit_progress=pit.boundary_progress_m+self.pits.exit_s_m/self.track.length_m*car.route.length_m
            remaining=max(0.,self.pits.branch_length_m-pit.distance_m)
            exit_speed=min(profile.speed_at(exit_progress+preview) for preview in (0.,8.,16.,24.))
            target=min(target,math.sqrt(exit_speed**2+2.*6.*remaining))
        speed=car.state.speed_mps
        mass=self.vehicle.dry_mass_kg+car.state.fuel_kg
        if target>=speed:
            action=ControlAction(min(1.,(target-speed)*mass*2./self.vehicle.max_drive_force_n+.08),0.,0.)
        else:
            action=ControlAction(0.,min(1.,(speed-target)*mass*4./self.vehicle.max_brake_force_n),0.)
        local=replace(car.state,progress_m=pit.distance_m,lateral_m=0.,heading_error_rad=0.)
        moved=step_vehicle(local,action,{"vehicle":self.vehicle,"track_length_m":car.route.length_m,
            "safe_limits":self.model.safe_limits,"temperature_c":environment["temperature_c"],
            "wear_multiplier":car.controller.parameters["wear_multiplier"]},self.dt)
        self._diagnostics["force_steps"]+=1
        pit.distance_m=moved.progress_m
        if not pit.service_completed and (pit.distance_m>=self.pits.service_distance_m or
                self.pits.service_distance_m-pit.distance_m<.25 and moved.speed_mps<.6):
            pit.distance_m=self.pits.service_distance_m; pit.state="service"
            moved=replace(moved,speed_mps=0.)
            self.events.append({"time_s":self.time_s+self.dt,"kind":"pit_service_start","car_id":car.id,
                "duration_s":self.pits.service_s})
        if pit.distance_m>=self.pits.branch_length_m:
            # Arena merges yield to a nearby main-route car. Delay only applies
            # at this actual exit, never as a fixed per-stop traffic penalty.
            exit_fraction=pit.boundary_progress_m/car.route.length_m+self.pits.exit_s_m/self.track.length_m
            blockers=[other for other in self._tick_traffic if other["id"]!=car.id and other["status"]=="running" and other["pit"]=="track"
                and abs((other["fractional_progress"]-exit_fraction+.5)%1.-.5)*self.track.length_m<12.]
            if self.race_mode=="arena" and blockers:
                pit.distance_m=self.pits.branch_length_m-.01
                moved=replace(moved,speed_mps=0.)
                self._diagnostics["pit_merge_wait_steps"]+=1
            else:
                progress=pit.boundary_progress_m+self.pits.exit_s_m/self.track.length_m*car.route.length_m
                x,y,h,_=car.route.sample(progress)
                car.state=replace(moved,progress_m=progress,lateral_m=0.,heading_error_rad=0.,x_m=x,y_m=y,heading_rad=h)
                car.pit=PitState()
                self.events.append({"time_s":self.time_s+self.dt,"kind":"pit_exit","car_id":car.id,
                    "pit_duration_s":self.time_s+self.dt-(pit.entry_time_s or 0.),"quality":"estimated_geometry"})
                return
        x,y,h,_=self.pits.geometry.sample(min(pit.distance_m,self.pits.branch_length_m-.001))
        progress=pit.boundary_progress_m+min(1.,pit.distance_m/self.pits.branch_length_m)*self.pits.exit_s_m/self.track.length_m*car.route.length_m
        car.state=replace(moved,progress_m=progress,x_m=x,y_m=y,heading_rad=h,lateral_m=0.,heading_error_rad=0.)

    def step(self):
        if not self._initialized:
            raise ValueError("initialize cars before step")
        if self._done:
            return False
        self._process_events()
        environment=active_environment(self.schedule,self.time_s,self.temperature)
        if self.race_mode=="arena":
            observations=interaction_observations(self.cars,self.track.length_m,environment["flag"],self.scenario.get("dirty_air",True))
        else:
            observations={c.id:{} for c in self.cars}
        previous={c.id:c.state.progress_m for c in self.cars}
        old_states={c.id:c.state for c in self.cars}
        started_on_track={c.id for c in self.cars if c.status=="running" and c.pit.state=="track"}
        self._tick_traffic=[{"id":c.id,"status":c.status,"pit":c.pit.state,
            "fractional_progress":c.state.progress_m/c.route.length_m} for c in self.cars]
        for car in sorted(self.cars,key=lambda c:c.id):
            if car.status!="running":
                continue
            if car.pit.state=="track":
                self._step_track(car,environment,observations[car.id])
            else:
                self._step_pit(car,environment)
        if self.race_mode=="arena":
            constrained=enforce_safety_order(self.cars,previous,environment["flag"])
            self._diagnostics["safety_order_constraints"]+=len(constrained)
            for car_id,ratio in constrained:
                car=next(c for c in self.cars if c.id==car_id)
                if car.id in old_states:
                    old=old_states[car.id]
                    car.state=replace(car.state,tyre=TyreState(car.state.tyre.compound,
                        old.tyre.age_laps+(car.state.tyre.age_laps-old.tyre.age_laps)*ratio,
                        old.tyre.wear+(car.state.tyre.wear-old.tyre.wear)*ratio),
                        fuel_kg=old.fuel_kg+(car.state.fuel_kg-old.fuel_kg)*ratio)
        for car in self.cars:
            if car.id in started_on_track:
                self._finalize_track_step(car,old_states[car.id])
        if self.race_mode=="arena":
            if self.scenario.get("collisions",False):
                running=[c for c in self.cars if c.status=="running" and c.pit.state=="track"]
                for i,car in enumerate(running):
                    for other in running[i+1:]:
                        arc=abs((car.state.progress_m/car.route.length_m-other.state.progress_m/other.route.length_m+.5)%1.-.5)*self.track.length_m
                        dx,dy=other.state.x_m-car.state.x_m,other.state.y_m-car.state.y_m
                        lateral_separation=abs(-math.sin(car.state.heading_rad)*dx+math.cos(car.state.heading_rad)*dy)
                        if arc<self.vehicle.length_m*.7 and lateral_separation<self.vehicle.width_m*.8:
                            car.status=other.status="dnf"
                            self.events.append({"time_s":self.time_s+self.dt,"kind":"contact_dnf","car_id":car.id,"other_car_id":other.id})
        # Quarter-lap crossings are measured from physical route progress,
        # including real pit transit. Exact same-checkpoint deltas avoid
        # presenting distance/speed estimates as measured gaps.
        for car in self.cars:
            old=old_states[car.id]
            quarter=car.route.length_m/4.
            next_index=max(1,math.floor(old.progress_m/quarter+1e-10)+1)
            last_index=min(self.total_laps*4,math.floor(car.state.progress_m/quarter+1e-10))
            for checkpoint in range(next_index,last_index+1):
                crossing_progress=checkpoint*quarter
                fraction=(crossing_progress-old.progress_m)/max(1e-9,car.state.progress_m-old.progress_m)
                end_time=car.finish_time_s if car.status=="finished" else self.time_s+self.dt
                stamp=self.time_s+fraction*(end_time-self.time_s)
                if checkpoint==self.total_laps*4 and car.finish_time_s is not None:
                    stamp=car.finish_time_s
                record={"car_id":car.id,"checkpoint_index":checkpoint,
                    "lap":(checkpoint-1)//4+1,"sector":(checkpoint-1)%4+1,
                    "progress_m":checkpoint*self.track.length_m/4.,"time_s":stamp,
                    "compound":car.state.tyre.compound,"tyre_age_laps":car.state.tyre.age_laps}
                car.checkpoint_records.append(record)
                self.events.append({**record,"kind":"checkpoint"})
        self.tick+=1; self.time_s=self.tick*self.dt
        if self.time_s+1e-9>=self._next_sample:
            self._sample()
        if all(c.status!="running" for c in self.cars):
            self._done=True
        elif self.time_s+1e-9>=self.max_time:
            for car in self.cars:
                if car.status=="running":
                    car.status="dnf"
                    self.events.append({"time_s":self.time_s,"kind":"time_limit_dnf","car_id":car.id})
            self._done=True
        if self._done:
            self._sample(force=True)
        return not self._done

    def _ranked(self):
        return sorted(self.cars,key=lambda c:(0 if c.status=="finished" else 1,
            c.finish_time_s if c.status=="finished" else -c.state.progress_m/c.route.length_m,c.grid_index,c.id))

    def _sample(self,force=False):
        if not self.scenario.get("retain_frames",True):
            self._next_sample=self.time_s+self.sample_interval
            return
        if self.frames and abs(self.frames[-1]["time_s"]-self.time_s)<1e-9:
            if not force:
                return
            self.frames.pop()
        ranked=self._ranked()
        leader=ranked[0] if ranked else None
        output=[]
        for rank,car in enumerate(ranked,1):
            s=car.state
            normalized=s.progress_m/car.route.length_m*self.track.length_m
            gap=0. if leader is None else (max(0.,(leader.state.progress_m/leader.route.length_m-s.progress_m/car.route.length_m)*self.track.length_m)/max(10.,leader.state.speed_mps))
            if car.status=="finished" and leader and leader.status=="finished":
                gap=car.finish_time_s-leader.finish_time_s
            checkpoint_index=car.checkpoint_records[-1]["checkpoint_index"] if car.checkpoint_records else None
            reference=next((c for c in ranked if checkpoint_index is not None and any(r["checkpoint_index"]==checkpoint_index for r in c.checkpoint_records)),None)
            checkpoint_gap=None
            if reference is not None:
                checkpoint_gap=car.checkpoint_records[-1]["time_s"]-next(r["time_s"] for r in reference.checkpoint_records if r["checkpoint_index"]==checkpoint_index)
            output.append({"id":car.id,"name":car.name,"color":car.color,"x_m":s.x_m,"y_m":s.y_m,
                "heading_rad":s.heading_rad,"speed_mps":s.speed_mps,
                "lap":min(self.total_laps,car.completed_laps+1),"completed_laps":car.completed_laps,
                "progress_m":self.track.length_m if car.status=="finished" else max(0.,normalized)%self.track.length_m,
                "total_progress_m":normalized,"compound":s.tyre.compound,"tyre_age_laps":s.tyre.age_laps,
                "wear":s.tyre.wear,"grip":s.grip,"pit_state":car.pit.state,"status":car.status,
                "rank":rank,"gap_s":gap,"gap_is_estimated":car.status!="finished",
                "checkpoint_index":checkpoint_index,"checkpoint_gap_s":checkpoint_gap,
                "checkpoint_reference_id":reference.id if reference is not None else None,
                "slip_rad":s.slip_rad,"lateral_m":s.lateral_m,"fuel_kg":s.fuel_kg,
                "acceleration_mps2":s.acceleration_mps2,"lateral_acceleration_mps2":s.lateral_acceleration_mps2,
                "friction_utilization":s.friction_utilization})
        self.frames.append({"time_s":self.time_s,"cars":output})
        while self._next_sample<=self.time_s+1e-9:
            self._next_sample+=self.sample_interval

    def snapshot(self):
        return {"schema_version":1,"time_s":self.time_s,"tick":self.tick,"completed":self._done,
            "scenario":deepcopy(self.scenario),"track_id":self.track.id,
            "cars":[{"id":c.id,"state":c.state.to_dict(),"status":c.status,"completed_laps":c.completed_laps,
                "strategy":deepcopy(c.strategy),"stint_index":c.stint_index,"stops":c.stops,"pit":c.pit.to_dict(),
                "lap_records":deepcopy(c.lap_records),"stint_records":deepcopy(c.stint_records),
                "checkpoint_records":deepcopy(c.checkpoint_records)} for c in self.cars],
            "events":deepcopy(self.events)}

    def run(self,cars=None,progress_callback=None,cancel_check=None):
        if not self._initialized:
            self.initialize(cars)
        elif cars is not None and cars!=self._input_cars:
            raise ValueError("run cars differ from initialized roster")
        while not self._done:
            if cancel_check is not None and cancel_check():
                self._cancelled=True; self._done=True
                for car in self.cars:
                    if car.status=="running":
                        car.status="cancelled"
                self.events.append({"time_s":self.time_s,"kind":"cancelled"})
                self._sample(force=True)
                break
            self.step()
            if progress_callback is not None and (self.tick%100==0 or self._done):
                progress_callback({"time_s":self.time_s,"fraction":sum(min(1.,max(0.,c.state.progress_m/(c.route.length_m*self.total_laps))) for c in self.cars)/len(self.cars),
                    "completed_cars":sum(c.status=="finished" for c in self.cars),"total_cars":len(self.cars)})
        return self.result()

    def result(self):
        if not self._initialized:
            raise ValueError("engine not initialized")
        leaderboard=[]
        for rank,c in enumerate(self._ranked(),1):
            penalty=c.report["constraint_penalty"]+c.report["cliff_penalty"]
            leaderboard.append({"id":c.id,"name":c.name,"color":c.color,"rank":rank,"status":c.status,
                "race_time_s":c.finish_time_s,"objective_value":None if c.finish_time_s is None else c.finish_time_s+penalty,
                "penalty":penalty,"completed_laps":c.completed_laps,"stops":c.stops,"compound":c.state.tyre.compound,
                "violations":list(c.report["violations"]),"strategy":deepcopy(c.strategy),"pit_duration_s":c.pit_time_s,
                "tyre_age_laps":c.state.tyre.age_laps,"wear":c.state.tyre.wear})
        quality={"quality":"estimated","calibrated":False,"track_specific_calibration":False,
            "source_analytical_profile":self.model.profile.id,
            "analytical_time_coefficients_used_as_grip":False,
            "mapping":"effective l_max is explicit wear-distance life scale; separate estimated compound μ; physical fuel mass only"}
        status="cancelled" if self._cancelled else "completed" if all(c.status=="finished" for c in self.cars) else "dnf" if self._done else "running"
        return {"schema_version":1,"model_mode":"full_2d","race_mode":self.race_mode,"status":status,
            "track":self.track.to_dict(),"frames":deepcopy(self.frames),"leaderboard":leaderboard,
            "lap_records":sorted([deepcopy(r) for c in self.cars for r in c.lap_records],key=lambda r:(r["time_s"],r["car_id"])),
            "stint_records":[deepcopy(r) for c in self.cars for r in c.stint_records],
            "checkpoint_records":sorted([deepcopy(r) for c in self.cars for r in c.checkpoint_records],key=lambda r:(r["time_s"],r["car_id"])),
            "events":sorted(deepcopy(self.events),key=lambda e:(e["time_s"],e.get("car_id",""),e["kind"])),
            "diagnostics":{**self._diagnostics,"timestep_s":self.dt,"simulated_time_s":self.time_s,
                "steps":self.tick,"physical_model":"reduced_order_planar_frenet_bicycle_friction_circle",
                "quality":quality,"pit_loss_semantics":"pit_service_s (or legacy pit_loss_s alias) is stationary service duration; physical branch transit integrated, no analytical pit/fuel/degradation time added",
                "pit_service_s":self.pits.service_s,"pit_geometry_quality":"estimated",
                "pit_entry_rounding_error_bound_s":self.dt,"gap_method":"distance/current leader speed; finished gaps exact",
                "frame_limit_car_states":200000,"resource_limit_car_steps":3000000,
                "profile_quantization":{"wear":.025,"fuel_kg":3.,"grip_factor":.025,"aero_factor":.05},
                "interactions":"none_independent" if self.race_mode=="ghost" else "frozen_tick_following_dirty_air_lateral_pass_merge_barriers",
                "safety_car":"global speed cap with main-route no-overtake constraint; no physical safety car vehicle"},
            "configuration":{"scenario":deepcopy(self.scenario),"cars":deepcopy(self._input_cars),
                "effective_model":self.model.snapshot(),"physical_mapping":quality,"vehicle":self.vehicle.snapshot(),
                "rules":asdict(self.rules),"realized_event_schedule":deepcopy(self.schedule),
                "config_hash":configuration_hash({"scenario":self.scenario,"cars":self._input_cars,"map":self.track.provenance,"vehicle":self.vehicle.snapshot()})},
            "summary":{"status":status,"total_laps":self.total_laps,"finished":sum(c.status=="finished" for c in self.cars),
                "dnf":sum(c.status=="dnf" for c in self.cars),"cancelled":self._cancelled,
                "simulated_time_s":self.time_s,"roster_dependent":self.race_mode=="arena","calibrated":False}}

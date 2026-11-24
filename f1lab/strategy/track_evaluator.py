"""Independent-lap physical speed-envelope surrogate, not an exact race solver."""
from dataclasses import asdict
import math

from ..config import configuration_hash
from ..models.tyre import AnalyticalTyreModel
from ..schemas import RuleConfig, finite_number, integer
from ..tracks.catalog import TrackCatalog
from ..tracks.geometry import TrackGeometry
from ..physics.vehicle import VehicleParameters, TyreState, load_pace_presets, tyre_parameters
from ..physics.speed_profile import build_speed_profile, racing_line_geometry
from .evaluators import validate_strategy


class TrackBasedEvaluator:
    capabilities={"model":"track_based","interactions":False,"events":False,"exact_reference_available":False}

    def __init__(self,*,track,tyre_model=None,total_laps=None,pit_loss=None,rules=None,
                 pace="balanced",vehicle=None,racing_line="center"):
        self.source_track=TrackCatalog().get_track(track) if isinstance(track,str) else track
        if not isinstance(self.source_track,TrackGeometry):
            raise ValueError("track must be TrackGeometry or catalog id")
        self.track=racing_line_geometry(self.source_track,racing_line)
        self.tyre_model=AnalyticalTyreModel() if tyre_model is None else tyre_model
        self.total_laps=integer("total_laps",getattr(self.tyre_model,"total_laps",5) if total_laps is None else total_laps,1)
        if self.total_laps>200:
            raise ValueError("track_based total_laps must be <=200")
        self.pit_loss=finite_number("pit_loss",getattr(self.tyre_model,"pit_loss",23.2) if pit_loss is None else pit_loss,0)
        self.traffic_penalty=0.
        self.rules=RuleConfig(min_stint_length=1) if rules is None else rules
        if not isinstance(self.rules,RuleConfig):
            raise ValueError("rules must be RuleConfig")
        self.vehicle=VehicleParameters.from_value(vehicle)
        presets=load_pace_presets()["presets"]
        if pace not in presets:
            raise ValueError(f"unsupported pace {pace!r}")
        self.pace=pace
        self.pace_parameters=presets[pace]
        self.racing_line=racing_line
        self._lap_cache={}

    @property
    def safe_limits(self):
        return getattr(self.tyre_model,"safe_limits",{"Soft":22,"Medium":35,"Hard":48})

    def snapshot(self):
        return {"model_mode":"track_based","model":self.tyre_model.snapshot(),
            "track":{"id":self.track.id,"length_m":self.track.length_m,"provenance":self.track.provenance},
            "total_laps":self.total_laps,"pit_loss":self.pit_loss,"rules":asdict(self.rules),
            "pace":self.pace,"racing_line":self.racing_line,"vehicle":self.vehicle.snapshot(),
            "mapping":{"quality":"estimated","analytical_seconds_coefficients_used":False,
                "life_scale":"effective compound l_max laps","wear_load_factor":.82,
                "approximation":"independent periodic laps, midpoint distance wear/fuel, no standing start, pits are scalar loss"}}

    @property
    def configuration_hash(self):
        return configuration_hash(self.snapshot())

    def _lap_time(self,compound,age,race_lap):
        life=tyre_parameters(compound,self.safe_limits)["life_laps"]
        temperature=getattr(self.tyre_model,"t_track",30.)
        wear=(age+.5)*self.pace_parameters["wear_multiplier"]*.82/life*(1.+max(0.,temperature-30.)*.012)
        fuel=max(0.,(self.total_laps-race_lap+.5)*self.track.length_m*self.vehicle.fuel_burn_kg_m)
        # Quantization is declared, deterministic and shared across candidate plans;
        # cache stays small for a long optimizer run without storing lap-time claims.
        wear_bin=round(wear/.02)*.02
        fuel_bin=round(fuel/2.)*2.
        key=(compound,wear_bin,fuel_bin,temperature)
        if key not in self._lap_cache:
            profile=build_speed_profile(self.track,self.vehicle,TyreState(compound,age+.5,wear_bin),self.pace,
                temperature_c=temperature,safe_limits=self.safe_limits,fuel_kg=fuel_bin)
            if len(self._lap_cache)>5000:
                self._lap_cache.clear()
            self._lap_cache[key]=profile.lap_time_s
        return self._lap_cache[key]

    def stint_time(self,compound,length,start_lap,initial_age=0):
        integer("length",length,1); integer("start_lap",start_lap,1)
        finite_number("initial_age",initial_age,0)
        return sum(self._lap_time(compound,initial_age+i,start_lap+i) for i in range(length))

    def evaluate_strategy(self,strategy,detailed=False,*,pit_loss_overrides=None):
        report=validate_strategy(strategy,self.rules,self.total_laps,self.safe_limits)
        plan=report["strategy"]
        overrides={} if pit_loss_overrides is None else dict(pit_loss_overrides)
        for lap,cost in overrides.items():
            integer("pit override lap",lap,1)
            if lap>=self.total_laps:
                raise ValueError("pit override must be before finish")
            finite_number("pit override loss",cost,0)
        running=pit_total=elapsed=0.
        lap_times=[]; lap_records=[]; stint_records=[]
        lap=1
        for idx,(compound,length) in enumerate(plan):
            start=lap
            times=[self._lap_time(compound,age,lap+age) for age in range(length)]
            stint=sum(times)
            pit=overrides.get(lap+length-1,self.pit_loss) if idx<len(plan)-1 else 0.
            running+=stint; pit_total+=pit
            if detailed:
                for age,value in enumerate(times,1):
                    charge=pit if age==length else 0.
                    elapsed+=value+charge
                    lap_times.append(value)
                    lap_records.append({"lap":lap,"stint":idx+1,"compound":compound,"tyre_age":age,
                        "running_time":value,"pit_loss":charge,"traffic_loss":0.,"elapsed_time":elapsed})
                    lap+=1
                stint_records.append({"stint":idx+1,"compound":compound,"start_lap":start,
                    "end_lap":lap-1,"length":length,"running_time":stint,"pit_loss":pit,"traffic_loss":0.})
            else:
                lap+=length
        race_time=running+pit_total
        # Rule-defined risk costs remain separate from physical running time.
        penalty=report["constraint_penalty"]+report["cliff_penalty"]
        score=race_time+penalty
        if not math.isfinite(score):
            raise ValueError("non-finite track evaluator score")
        return score,{"pure_race_time":race_time,"race_time":race_time,"running_time":running,
            "pit_time_loss":pit_total,"traffic_loss":0.,"penalty":penalty,
            "constraint_penalty":report["constraint_penalty"],"cliff_penalty":report["cliff_penalty"],
            "num_stops":len(plan)-1,"compounds_used":sorted({c for c,_ in plan}),
            "is_valid_fia":report["is_valid_fia"],"is_valid":report["is_valid"],
            "violations":report["violations"],"over_cliff":report["over_cliff"],"objective_value":score,
            "lap_times":lap_times,"lap_records":lap_records,"stint_records":stint_records,
            "model_mode":"track_based","exact_reference_available":False,
            "quality":"estimated_uncalibrated","standing_start_included":False}

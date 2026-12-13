"""Bounded observed-state suffix search. No future schedule or optimizer RNG."""
from __future__ import annotations

from itertools import product
import math

from ..config import configuration_hash
from ..physics.vehicle import TyreState, tyre_parameters
from ..physics.speed_profile import build_speed_profile
from ..strategy.evaluators import validate_strategy
from .pit import estimate_pit_loss


_POLICY_KEYS = {"forecast_mode", "forecast_sc_laps", "flag_forecast_s", "min_gain_s"}


def validate_replanning_policy(policy):
    """Validate and normalise a scenario ``replanning_policy`` (empty/None = historical v1 behaviour).

    * ``forecast_mode="fixed"`` (default): assume a flag lasts ``flag_forecast_s`` (default 20 s) — the v1 rule.
    * ``forecast_mode="sc_lap"``: assume the flag lasts ``forecast_sc_laps`` x (lap length / speed cap), i.e. a
      horizon scaled to the caution lap time so the next pit boundary is reachable inside it.
    * ``min_gain_s``: hysteresis; keep the committed plan unless predicted gain strictly exceeds it.
    The forecast is always an assumption; the hidden schedule end is never read.
    """
    if policy is None:
        policy = {}
    if not isinstance(policy, dict) or set(policy) - _POLICY_KEYS:
        raise ValueError(f"replanning_policy must be an object with keys {sorted(_POLICY_KEYS)}")
    mode = policy.get("forecast_mode", "fixed")
    if mode not in ("fixed", "sc_lap"):
        raise ValueError("replanning_policy.forecast_mode must be fixed or sc_lap")
    out = {"forecast_mode": mode}
    for key, default, minimum in (("forecast_sc_laps", 1.0, 0.0), ("flag_forecast_s", 20.0, 0.0), ("min_gain_s", 0.0, 0.0)):
        value = policy.get(key, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < minimum:
            raise ValueError(f"replanning_policy.{key} must be a finite number >= {minimum}")
        out[key] = float(value)
    if out["forecast_sc_laps"] <= 0:
        raise ValueError("replanning_policy.forecast_sc_laps must be > 0")
    return out


class SnapshotSuffixPlanner:
    """Compare stay/next-boundary/future-compound plans from actual tyre/fuel.

    Completed stint prefix is fixed. This is a deterministic bounded model-
    predictive search, not warm-start DAGA and not an exact physics optimizer.
    Current flag is forecast for an *assumed* horizon — either fixed
    ``flag_forecast_s`` (default 20 s, v1 rule) or scaled to caution lap time
    ``forecast_sc_laps * lap_length / speed_cap`` (``forecast_mode="sc_lap"``) —
    independent of the hidden event end time. Only the next pit boundary reached
    within that horizon gets a discount.
    """
    def __init__(self,engine,car,environment,budget=240,flag_forecast_s=20.,*,
                 forecast_mode="fixed",forecast_sc_laps=1.,min_gain_s=0.):
        policy=validate_replanning_policy({"forecast_mode":forecast_mode,"forecast_sc_laps":forecast_sc_laps,
                                           "flag_forecast_s":flag_forecast_s,"min_gain_s":min_gain_s})
        self.engine,self.car,self.environment=engine,car,environment
        self.budget=budget
        self.forecast_mode=policy["forecast_mode"]
        self.min_gain_s=policy["min_gain_s"]
        cap=environment["speed_cap_mps"]
        if environment["flag"]=="green" or cap is None:
            self.flag_forecast_s=0.
        elif self.forecast_mode=="sc_lap":
            # One caution lap = lap length / cap; horizon is a fixed fraction of it, never the hidden flag end.
            self.flag_forecast_s=policy["forecast_sc_laps"]*car.route.length_m/cap
        else:
            self.flag_forecast_s=policy["flag_forecast_s"]
        self.cache={}
        self.pit_loss=estimate_pit_loss(car.route,engine.vehicle,engine.pits.service_s,car.pace)
        self.evaluations=0

    @staticmethod
    def _choices(lower,upper,preferred=()):
        if lower>upper:
            return []
        values={lower,upper,*[v for v in preferred if lower<=v<=upper]}
        if upper-lower<=12:
            values.update(range(lower,upper+1))
        else:
            values.update(round(lower+(upper-lower)*i/6) for i in range(7))
        return sorted(values)

    def _compositions(self,total,count,minimum):
        if count==0:
            if total==0:
                yield ()
            return
        if count==1:
            if total>=minimum:
                yield (total,)
            return
        upper=total-minimum*(count-1)
        choices=self._choices(minimum,upper,(total//count,))
        # Balanced/early/late splits first; cap search independently of total laps.
        choices=sorted(choices,key=lambda v:(abs(v-total/count),v))[:5]
        for first in choices:
            for rest in self._compositions(total-first,count-1,minimum):
                yield (first,*rest)

    def candidates(self):
        e,c=self.engine,self.car
        frozen=list(c.strategy[:c.stint_index])
        frozen_laps=sum(n for _,n in frozen)
        minimum=e.rules.min_stint_length
        lower=max(c.completed_laps+1,frozen_laps+minimum)
        current_end=sum(n for _,n in c.strategy[:c.stint_index+1])
        # Stay is always evaluated first. Interleave number-of-future-stints and
        # end-lap choices so the evaluation cap cannot omit all one-stop plans.
        yield list(c.strategy)
        ends=self._choices(lower,e.total_laps,(current_end,))
        ends=sorted(ends,key=lambda lap:(0 if lap==lower else 1 if lap==current_end else 2,lap))
        max_future=min(3,e.rules.max_stops-c.stint_index)
        for future_count in range(max_future+1):
            for end in ends:
                if future_count==0 and end!=e.total_laps:
                    continue
                for lengths in self._compositions(e.total_laps-end,future_count,minimum):
                    for compounds in product(("Soft","Medium","Hard"),repeat=future_count):
                        yield frozen+[(c.state.tyre.compound,end-frozen_laps)]+list(zip(compounds,lengths))

    def _lap_time(self,compound,wear,fuel):
        key=(compound,round(wear/.025)*.025,round(fuel/3.)*3.)
        if key not in self.cache:
            self.cache[key]=build_speed_profile(self.car.route,self.engine.vehicle,
                TyreState(compound,0.,key[1]),self.car.pace,
                temperature_c=self.environment["temperature_c"],safe_limits=self.engine.model.safe_limits,
                fuel_kg=key[2]).lap_time_s
        return self.cache[key]

    def score(self,plan,report):
        e,c=self.engine,self.car
        lap=c.completed_laps+1
        fractional=c.state.progress_m/c.route.length_m-c.completed_laps
        remaining_fraction=1.-max(0.,min(1.,fractional))
        wear=c.state.tyre.wear
        fuel=c.state.fuel_kg
        elapsed=0.
        discounted=[]
        pace_wear=c.controller.parameters["wear_multiplier"]*.82*(1.+max(0.,self.environment["temperature_c"]-30.)*.012)
        end_laps=[]; n=0
        for _,length in plan:
            n+=length; end_laps.append(n)
        for index in range(c.stint_index,len(plan)):
            compound,length=plan[index]
            if index>c.stint_index:
                wear=0.
            life=tyre_parameters(compound,e.model.safe_limits)["life_laps"]
            end=end_laps[index]
            while lap<=end:
                fraction=remaining_fraction if lap==c.completed_laps+1 else 1.
                midpoint_wear=wear+.5*fraction*pace_wear/life
                midpoint_fuel=max(0.,fuel-.5*fraction*c.route.length_m*e.vehicle.fuel_burn_kg_m)
                green=self._lap_time(compound,midpoint_wear,midpoint_fuel)*fraction
                # Observed flag horizon, not knowledge of schedule duration.
                cap=self.environment["speed_cap_mps"]
                if cap is not None and elapsed<self.flag_forecast_s:
                    capped=max(green,fraction*c.route.length_m/cap)
                    overlap=min(1.,(self.flag_forecast_s-elapsed)/max(1e-6,capped))
                    green+=overlap*(capped-green)
                elapsed+=green
                wear+=fraction*pace_wear/life
                fuel=max(0.,fuel-fraction*c.route.length_m*e.vehicle.fuel_burn_kg_m)
                lap+=1
            if index<len(plan)-1:
                cost=self.pit_loss
                if self.environment["speed_cap_mps"] is not None and not discounted and elapsed<=self.flag_forecast_s:
                    # Only the next real reachable pit can receive the current
                    # flag discount; later boundaries cannot reuse it.
                    green_speed=c.route.length_m/self._lap_time(compound,wear,fuel)
                    cap=self.environment["speed_cap_mps"]
                    discount=e.pits.exit_s_m*max(0.,1./cap-1./max(cap,green_speed))
                    cost=max(e.pits.service_s,cost-discount)
                    discounted.append(end)
                elapsed+=cost
        return elapsed+report["constraint_penalty"]+report["cliff_penalty"],discounted

    def solve(self):
        e,c=self.engine,self.car
        best_plan=list(c.strategy); best=float("inf"); baseline=None; best_discount=[]; baseline_discount=[]
        seen=set()
        for plan in self.candidates():
            key=tuple(plan)
            if key in seen:
                continue
            seen.add(key)
            report=validate_strategy(plan,e.rules,e.total_laps,e.model.safe_limits)
            if not report["is_valid"]:
                continue
            score,discounted=self.score(plan,report)
            self.evaluations+=1
            if baseline is None:
                baseline=score; baseline_discount=discounted
            if score<best-1e-9:
                best=score; best_plan=list(plan); best_discount=discounted
            if self.evaluations>=self.budget:
                break
        raw_gain=(baseline-best) if baseline is not None else 0.
        # Hysteresis: surrogate gains below min_gain_s are inside surrogate-to-engine noise; keep the committed plan.
        hysteresis=self.min_gain_s>0 and raw_gain<=self.min_gain_s
        if hysteresis:
            best_plan=list(c.strategy); best=baseline; best_discount=baseline_discount
        return {"strategy":best_plan,"baseline_remaining_objective_s":baseline,"remaining_objective_s":best,
            "estimated_gain_s":0. if hysteresis else raw_gain,"raw_estimated_gain_s":raw_gain,
            "hysteresis_blocked":bool(hysteresis and raw_gain>1e-9),"min_gain_s":self.min_gain_s,
            "forecast_mode":self.forecast_mode,"evaluations":self.evaluations,
            "method":"snapshot_suffix_search","exact":False,"current_tyre_age_laps":c.state.tyre.age_laps,
            "current_wear":c.state.tyre.wear,"current_fuel_kg":c.state.fuel_kg,
            "current_progress_m":c.state.progress_m,"forecast_flag_s":self.flag_forecast_s,
            "forecast_is_assumed_not_future_schedule":True,"discounted_pit_boundaries":best_discount,
            "snapshot_hash":configuration_hash({"time_s":e.time_s,"state":c.state.to_dict(),"strategy":c.strategy,
                "completed_laps":c.completed_laps,"lap_records":c.lap_records})}

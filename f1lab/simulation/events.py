"""Exogenous event schedules: environment RNG never depends on car roster/order."""
from copy import deepcopy
import random

from ..schemas import finite_number, integer


def generate_event_schedule(config,environment_seed=None):
    seed=integer("environment_seed",config.get("environment_seed",42) if environment_seed is None else environment_seed)
    if seed>2**63-1:
        raise ValueError("environment_seed must be <=2**63-1")
    events=config.get("events",[])
    if not isinstance(events,list) or len(events)>100:
        raise ValueError("events must be a list with <=100 entries")
    schedule=[]
    for index,event in enumerate(events):
        if not isinstance(event,dict) or event.get("kind") not in ("sc","vsc","temperature"):
            raise ValueError(f"events[{index}].kind must be sc, vsc or temperature")
        item=deepcopy(event)
        item["start_s"]=finite_number(f"events[{index}].start_s",item.get("start_s"),0)
        item["duration_s"]=finite_number(f"events[{index}].duration_s",item.get("duration_s"),0)
        if item["duration_s"]<=0 or item["start_s"]>200000 or item["duration_s"]>200000:
            raise ValueError(f"events[{index}] duration/start out of bounds")
        if item["kind"]=="temperature":
            t=finite_number(f"events[{index}].temperature_c",item.get("temperature_c"))
            if not -10<=t<=80:
                raise ValueError("temperature event must be in [-10,80] C")
            item["temperature_c"]=t
        item["id"]=f"event-{index+1}"
        schedule.append(item)
    random_sc=config.get("random_sc",False)
    if not isinstance(random_sc,bool):
        raise ValueError("random_sc must be boolean")
    if random_sc:
        rng=random.Random(seed)
        # Wall-time schedule is intentionally independent of inferred lap times,
        # optimizer seed, grid and roster. Some short races may finish before it.
        count=integer("random_sc_count",config.get("random_sc_count",1),1)
        if count>10:
            raise ValueError("random_sc_count must be <=10")
        for i in range(count):
            schedule.append({"id":f"random-sc-{i+1}","kind":"sc" if rng.random()<.65 else "vsc",
                "start_s":rng.uniform(45,160)+i*200.,"duration_s":rng.uniform(20,50),"source":"environment_rng"})
    return sorted(schedule,key=lambda e:(e["start_s"],e["id"]))


def active_environment(schedule,time_s,base_temperature_c):
    active=[e for e in schedule if e["start_s"]<=time_s<e["start_s"]+e["duration_s"]]
    mode="sc" if any(e["kind"]=="sc" for e in active) else "vsc" if any(e["kind"]=="vsc" for e in active) else "green"
    temperatures=[e for e in active if e["kind"]=="temperature"]
    temperature=temperatures[-1]["temperature_c"] if temperatures else base_temperature_c
    return {"flag":mode,"temperature_c":temperature,"speed_cap_mps":22. if mode=="sc" else 35. if mode=="vsc" else None}

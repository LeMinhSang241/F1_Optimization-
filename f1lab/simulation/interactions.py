"""Small, explicit Arena traffic rules. Not a CFD/contact simulator."""
import math


def interaction_observations(cars,track_length_m,flag,dirty_air=True):
    """Compute from a frozen tick snapshot so iteration order cannot change a tick."""
    result={car.id:{"speed_cap_mps":None,"grip_factor":1.,"aero_factor":1.,"lateral_target_m":0.,"ahead_id":None,"gap_m":None} for car in cars}
    active=[c for c in cars if c.status=="running" and c.pit.state=="track"]
    for car in active:
        obs=result[car.id]
        candidates=[]
        for other in active:
            if other.id==car.id:
                continue
            gap=((other.state.progress_m/other.route.length_m-car.state.progress_m/car.route.length_m)%1.)*track_length_m
            if 1e-6<gap<150.:
                candidates.append((gap,other.id,other))
        if not candidates:
            continue
        gap,_,ahead=min(candidates,key=lambda v:(v[0],v[1]))
        obs.update(ahead_id=ahead.id,gap_m=gap)
        dx,dy=ahead.state.x_m-car.state.x_m,ahead.state.y_m-car.state.y_m
        lateral_separation=abs(-math.sin(car.state.heading_rad)*dx+math.cos(car.state.heading_rad)*dy)
        if dirty_air and gap<70. and lateral_separation<3.:
            strength=math.exp(-gap/30.)
            obs["aero_factor"]=1.-.22*strength
            obs["grip_factor"]=1.-.035*strength
        if flag!="green" or gap<14.:
            if flag=="green" and gap>7. and car.state.speed_mps>ahead.state.speed_mps+.8:
                # A deterministic bounded passing side. Actual lateral movement
                # remains steer/grip integrated rather than rank-swapped.
                obs["lateral_target_m"]=-2.5 if ahead.state.lateral_m>=0 else 2.5
            if flag!="green" or lateral_separation<2.2:
                desired_gap=7.+car.state.speed_mps*(.35 if flag!="green" else .16)
                obs["speed_cap_mps"]=max(0.,ahead.state.speed_mps+(gap-desired_gap)*.7)
    return result


def enforce_safety_order(cars,previous_progress,flag):
    """SC/VSC prohibits main-route overtakes; pits/merges can change order.

    The kinematic barrier is an explicit traffic constraint, not an extra loss
    penalty. It is reported separately in engine diagnostics.
    """
    if flag=="green":
        return []
    from dataclasses import replace
    running=[c for c in cars if c.status=="running" and c.pit.state=="track"]
    order=sorted(running,key=lambda c:(-previous_progress[c.id]/c.route.length_m,c.grid_index,c.id))
    constrained=[]
    for ahead,behind in zip(order,order[1:]):
        limit=(ahead.state.progress_m/ahead.route.length_m-6./ahead.route.length_m)*behind.route.length_m
        if behind.state.progress_m>limit:
            # Never reverse to enforce a newly active restriction.
            progress=max(previous_progress[behind.id],limit)
            if progress<behind.state.progress_m:
                proposed=behind.state.progress_m
                old=previous_progress[behind.id]
                ratio=max(0.,min(1.,(progress-old)/max(1e-9,proposed-old)))
                x,y,h,_=behind.route.sample(progress)
                behind.state=replace(behind.state,progress_m=progress,speed_mps=min(behind.state.speed_mps,ahead.state.speed_mps),
                    x_m=x-math.sin(h)*behind.state.lateral_m,y_m=y+math.cos(h)*behind.state.lateral_m)
                constrained.append((behind.id,ratio))
    # Race-distance order alone misses a leader catching a lapped car. Preserve
    # observed physical cyclic order too; a lap of separation is not permission
    # to drive through another car during SC/VSC. Constraints only reduce motion
    # and never reverse either vehicle.
    for behind in order:
        candidates=[]
        old_behind=previous_progress[behind.id]/behind.route.length_m
        for ahead in order:
            if ahead.id==behind.id:
                continue
            old_ahead=previous_progress[ahead.id]/ahead.route.length_m
            gap=(old_ahead-old_behind)%1.
            if 1e-9<gap<.5:
                candidates.append((gap,ahead.id,ahead,math.floor(old_ahead-old_behind)))
        if not candidates:
            continue
        _,_,ahead,lap_offset=min(candidates,key=lambda value:(value[0],value[1]))
        virtual_ahead=ahead.state.progress_m/ahead.route.length_m-lap_offset
        limit=(virtual_ahead-6./ahead.route.length_m)*behind.route.length_m
        proposed=behind.state.progress_m
        progress=max(previous_progress[behind.id],limit)
        if progress<proposed:
            old=previous_progress[behind.id]
            ratio=max(0.,min(1.,(progress-old)/max(1e-9,proposed-old)))
            x,y,h,_=behind.route.sample(progress)
            behind.state=replace(behind.state,progress_m=progress,speed_mps=min(behind.state.speed_mps,ahead.state.speed_mps),
                x_m=x-math.sin(h)*behind.state.lateral_m,y_m=y+math.cos(h)*behind.state.lateral_m)
            constrained.append((behind.id,ratio))
    # Compose multiple barriers' distance ratios before fuel/wear correction.
    merged={}
    for car_id,ratio in constrained:
        merged[car_id]=merged.get(car_id,1.)*ratio
    return list(merged.items())

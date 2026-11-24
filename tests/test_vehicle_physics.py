from dataclasses import replace
import json
import math
import unittest

from f1lab.config import resolve_model
from f1lab.schemas import RuleConfig
from f1lab.tracks import TrackCatalog, TrackGeometry
from f1lab.physics import VehicleParameters,VehicleState,TyreState,ControlAction,step_vehicle
from f1lab.physics.vehicle import tyre_grip,normal_load,force_limits,load_pace_presets
from f1lab.physics.speed_profile import build_speed_profile,racing_line_geometry
from f1lab.strategy.track_evaluator import TrackBasedEvaluator


def circle(radius=100.,count=200):
    points=tuple((radius*math.cos(2*math.pi*i/count),radius*math.sin(2*math.pi*i/count)) for i in range(count))
    return TrackGeometry('circle','Synthetic circle',points+(points[0],))


class VehiclePhysicsTests(unittest.TestCase):
    def test_acceleration_braking_combined_grip(self):
        p=VehicleParameters(downforce_area_m2=0.)
        state=VehicleState(speed_mps=30.,tyre=TyreState('Soft'))
        env={'vehicle':p}
        new=step_vehicle(state,ControlAction(1.,0.,0.),env,.05)
        self.assertGreater(new.speed_mps,state.speed_mps)
        self.assertLessEqual(new.acceleration_mps2,tyre_grip(state.tyre)*9.80665)
        brake=step_vehicle(state,ControlAction(0.,1.,0.),env,.05)
        self.assertLess(brake.speed_mps,state.speed_mps)
        turning=step_vehicle(state,ControlAction(1.,0.,.4),env,.05)
        self.assertLess(turning.acceleration_mps2,new.acceleration_mps2)
        self.assertLessEqual(turning.friction_utilization,1.+1e-12)
        self.assertLessEqual(abs(turning.lateral_acceleration_mps2),tyre_grip(state.tyre)*9.80665+1e-9)
        self.assertGreater(abs(turning.yaw_rate_rad_s),0.)
        self.assertGreater(new.tyre.age_laps,0.)
        self.assertGreater(new.tyre.wear,0.)
        self.assertLess(new.fuel_kg,state.fuel_kg)
        json.dumps(turning.to_dict(),allow_nan=False)

    def test_force_not_precomputed_time_and_timestep_convergence(self):
        def evolve(dt,p):
            state=VehicleState()
            for _ in range(round(5/dt)):
                state=step_vehicle(state,ControlAction(1.,0.,0.),{'vehicle':p},dt)
            return state
        fast=evolve(.05,VehicleParameters())
        half=evolve(.025,VehicleParameters())
        weak=evolve(.05,VehicleParameters(power_w=200000.))
        heavy=evolve(.05,VehicleParameters(dry_mass_kg=1500.))
        self.assertLess(abs(fast.progress_m-half.progress_m)/half.progress_m,.01)
        self.assertGreater(fast.speed_mps,weak.speed_mps)
        self.assertGreater(fast.speed_mps,heavy.speed_mps)
        self.assertGreater(fast.progress_m,weak.progress_m)

    def test_grip_life_temperature_and_no_time_coefficient_mapping(self):
        fresh=TyreState('Soft',0.,0.)
        used=TyreState('Soft',10.,.8)
        self.assertLess(tyre_grip(used),tyre_grip(fresh))
        self.assertLess(tyre_grip(fresh,60.),tyre_grip(fresh,30.))
        track=circle()
        slow=build_speed_profile(track,VehicleParameters(downforce_area_m2=0.),used)
        fast=build_speed_profile(track,VehicleParameters(downforce_area_m2=0.),fresh)
        self.assertGreater(slow.lap_time_s,fast.lap_time_s)
        rules=RuleConfig(min_stint_length=1)
        model=resolve_model({})
        customized=resolve_model({'model_overrides':{'compounds':{'Soft':{'t_base':999.,'d1':12.,'d2':3.}},'alpha_fuel':99.,'gamma_track':23.}})
        args={'track':track,'total_laps':3,'pit_loss':12.,'rules':rules}
        a=TrackBasedEvaluator(tyre_model=model,**args)
        b=TrackBasedEvaluator(tyre_model=customized,**args)
        plan=[('Soft',1),('Medium',2)]
        self.assertEqual(a.evaluate_strategy(plan)[0],b.evaluate_strategy(plan)[0])
        changed=resolve_model({'model_overrides':{'compounds':{'Soft':{'l_max':1}}}})
        c=TrackBasedEvaluator(tyre_model=changed,**args)
        self.assertGreater(c.stint_time('Soft',1,1),a.stint_time('Soft',1,1))

    def test_speed_envelope_acceleration_braking_lateral_bounds(self):
        p=VehicleParameters()
        track=TrackCatalog().get_track('monza')
        profile=build_speed_profile(track,p,TyreState('Medium'))
        self.assertTrue(all(0<v<=limit+1e-9 for v,limit in zip(profile.speeds_mps,profile.lateral_limits_mps)))
        n=len(profile.speeds_mps)
        for i,v in enumerate(profile.speeds_mps):
            ds=track.s_m[i+1]-track.s_m[i]
            vnext=profile.speeds_mps[(i+1)%n]
            self.assertLessEqual((vnext*vnext-v*v)/(2*ds),p.max_drive_force_n/p.dry_mass_kg+1e-6)
        wetlike=build_speed_profile(track,p,TyreState('Medium'),grip_factor=.7)
        self.assertGreater(wetlike.lap_time_s,profile.lap_time_s)

    def test_power_limited_envelope_and_impossible_propulsion(self):
        track=TrackCatalog().get_track('monza')
        p=VehicleParameters(power_w=20000.,max_drive_force_n=2000.)
        profile=build_speed_profile(track,p,TyreState('Medium'))
        mass=p.dry_mass_kg+10.
        pace=load_pace_presets()['presets']['balanced']
        mu=profile.grip*pace['grip_utilization']
        for i,speed in enumerate(profile.speeds_mps):
            following=profile.speeds_mps[(i+1)%len(profile.speeds_mps)]
            limits=force_limits(p,speed,mass,mu,track.curvature[i])
            acceleration=(limits['drive_n']*pace['throttle_limit']-limits['drag_n']-limits['rolling_n'])/mass
            ds=track.s_m[i+1]-track.s_m[i]
            self.assertLessEqual(following**2,speed**2+2*acceleration*ds+1e-5)
        self.assertLess(max(profile.speeds_mps),35.)
        stalled=VehicleParameters(power_w=1000.,max_drive_force_n=100.)
        state=step_vehicle(VehicleState(),ControlAction(1.,0.,0.),{'vehicle':stalled},.05)
        self.assertEqual(state.speed_mps,0.)
        with self.assertRaisesRegex(ValueError,'propel itself'):
            build_speed_profile(track,stalled)
        evaluator=TrackBasedEvaluator(track=track,total_laps=3,vehicle=stalled)
        with self.assertRaisesRegex(ValueError,'propel itself'):
            evaluator.evaluate_strategy([('Soft',1),('Medium',2)])

    def test_evaluator_fast_detailed_and_explicit_surrogate(self):
        track=TrackCatalog().get_track('silverstone')
        evaluator=TrackBasedEvaluator(track=track,total_laps=5,rules=RuleConfig(min_stint_length=1),pit_loss=11.)
        plan=[('Soft',2),('Medium',3)]
        fast,details=evaluator.evaluate_strategy(plan)
        detailed,records=evaluator.evaluate_strategy(plan,True)
        self.assertEqual(fast,detailed)
        self.assertAlmostEqual(records['race_time'],sum(records['lap_times'])+11.)
        self.assertEqual(len(records['lap_records']),5)
        self.assertFalse(evaluator.capabilities['exact_reference_available'])
        self.assertEqual(records['model_mode'],'track_based')
        self.assertGreater(evaluator.stint_time('Soft',2,1,initial_age=10),evaluator.stint_time('Soft',2,1))
        self.assertNotEqual(racing_line_geometry(track,'balanced').points,track.points)
        json.dumps(evaluator.snapshot(),allow_nan=False)

    def test_reject_malformed_parameters(self):
        for args in ({'power_w':float('nan')},{'mass_kg':900},{'dry_mass_kg':0},{'max_speed_mps':1000}):
            with self.assertRaises(ValueError):
                VehicleParameters.from_value(args)
        with self.assertRaises(ValueError):
            ControlAction(2.,0.,0.)
        with self.assertRaises(ValueError):
            step_vehicle(VehicleState(),ControlAction(),{},0.)
        with self.assertRaises(ValueError):
            build_speed_profile(circle(),pace='teleport')


if __name__=='__main__':
    unittest.main()

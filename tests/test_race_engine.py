from copy import deepcopy
from dataclasses import replace
import json
import math
import unittest

from f1lab.config import resolve_model
from f1lab.schemas import RuleConfig
from f1lab.simulation import RaceEngine
from f1lab.simulation.events import generate_event_schedule
from f1lab.simulation.pit import estimate_pit_loss
from f1lab.tracks import TrackCatalog


PLAN=[['Soft',1],['Medium',2]]


def roster(pace='balanced'):
    return [{'id':'candidate','strategy':deepcopy(PLAN),'pace':pace}]


class RaceEngineTests(unittest.TestCase):
    def test_actual_motion_pit_history_and_freeze(self):
        result=RaceEngine({'total_laps':3}).run(roster('push')+[{'id':'slow','strategy':deepcopy(PLAN),'pace':'save'}])
        self.assertEqual(result['status'],'completed')
        self.assertEqual(len(result['lap_records']),6)
        self.assertEqual(len(result['stint_records']),4)
        self.assertGreater(result['diagnostics']['force_steps'],5000)
        row=result['leaderboard'][0]
        self.assertEqual(row['stops'],1)
        self.assertEqual(row['completed_laps'],3)
        self.assertEqual(row['compound'],'Medium')
        self.assertEqual(row['objective_value'],row['race_time_s'])
        kinds={event['kind'] for event in result['events']}
        self.assertTrue({'pit_entry','pit_service_start','pit_service_complete','pit_exit','finished'}<=kinds)
        service=[e for e in result['events'] if e['kind']=='pit_service_start'][0]
        self.assertEqual(service['duration_s'],2.5)
        candidate=[next(c for c in frame['cars'] if c['id']=='candidate') for frame in result['frames']]
        moving=[c for c in candidate if c['status']=='running' and c['pit_state']=='track']
        self.assertTrue(any(c['acceleration_mps2']>1. for c in moving))
        self.assertTrue(any(c['acceleration_mps2']<-1. for c in moving))
        self.assertGreater(max(c['wear'] for c in moving),0.)
        frozen=[c for c in candidate if c['status']=='finished']
        self.assertGreater(len(frozen),5)
        for state in frozen[1:]:
            for key in ('x_m','y_m','heading_rad','speed_mps','tyre_age_laps','wear','fuel_kg','total_progress_m'):
                self.assertEqual(state[key],frozen[0][key])
        json.dumps(result,allow_nan=False)
        for car_id in ('candidate','slow'):
            laps=[r for r in result['lap_records'] if r['car_id']==car_id]
            finish=next(r for r in result['leaderboard'] if r['id']==car_id)['race_time_s']
            self.assertAlmostEqual(sum(r['lap_time_s'] for r in laps),finish,places=8)
            self.assertAlmostEqual(sum(r['running_time']+r['pit_loss'] for r in laps),finish,places=8)

    def test_effective_total_laps_impossible_vehicle_and_measured_checkpoints(self):
        scenario={'model_overrides':{'total_laps':3}}
        engine=RaceEngine(scenario)
        self.assertEqual(engine.total_laps,3)
        self.assertEqual(engine.total_laps,engine.model.total_laps)
        self.assertEqual(RaceEngine({}).total_laps,resolve_model({}).total_laps)
        result=engine.run(roster())
        checkpoints=result['checkpoint_records']
        self.assertEqual([r['checkpoint_index'] for r in checkpoints],list(range(1,13)))
        self.assertTrue(all(a['time_s']<b['time_s'] for a,b in zip(checkpoints,checkpoints[1:])))
        self.assertAlmostEqual(checkpoints[-1]['time_s'],result['leaderboard'][0]['race_time_s'])
        self.assertEqual(sum(e['kind']=='checkpoint' for e in result['events']),12)
        for frame in result['frames']:
            state=frame['cars'][0]
            if state['checkpoint_index'] is not None:
                self.assertEqual(state['checkpoint_gap_s'],0.)
                self.assertEqual(state['checkpoint_reference_id'],'candidate')
        self.assertEqual(len(engine.snapshot()['cars'][0]['checkpoint_records']),12)
        with self.assertRaisesRegex(ValueError,'propel itself'):
            RaceEngine({'total_laps':3,'vehicle':{'power_w':1000.,'max_drive_force_n':100.}}).run(roster())

    def test_safety_flag_barrier_catches_physically_near_lapped_car(self):
        from f1lab.simulation.interactions import enforce_safety_order
        engine=RaceEngine({'total_laps':3,'race_mode':'arena','retain_frames':False})
        engine.initialize(roster()+[{'id':'lapped','strategy':deepcopy(PLAN)}])
        leader,lapped=engine.cars
        length=leader.route.length_m
        previous={leader.id:1.9*length,lapped.id:.9*length+8.}
        leader.state=replace(leader.state,progress_m=previous[leader.id]+12.,speed_mps=80.)
        lapped.state=replace(lapped.state,progress_m=previous[lapped.id]+1.,speed_mps=20.)
        constrained=enforce_safety_order(engine.cars,previous,'sc')
        self.assertTrue(any(car_id==leader.id for car_id,_ in constrained))
        self.assertLessEqual(leader.state.progress_m-length,lapped.state.progress_m-6.+1e-8)
        self.assertGreaterEqual(leader.state.progress_m,previous[leader.id])

    def test_ghost_reproducible_roster_independent(self):
        scenario={'total_laps':3,'random_sc':True,'environment_seed':19,'sample_interval_s':2.}
        a=RaceEngine(scenario).run(roster())
        b=RaceEngine(scenario).run(roster())
        c=RaceEngine(scenario).run([{'id':'opponent','strategy':deepcopy(PLAN),'pace':'push'}]+roster())
        self.assertEqual(a,b)
        row=lambda result:next(r for r in result['leaderboard'] if r['id']=='candidate')
        for key in ('race_time_s','objective_value','stops','compound','tyre_age_laps','wear'):
            self.assertEqual(row(a)[key],row(c)[key])
        self.assertEqual(a['configuration']['realized_event_schedule'],c['configuration']['realized_event_schedule'])
        a_states={f['time_s']:f['cars'][0] for f in a['frames']}
        for frame in c['frames']:
            if frame['time_s'] in a_states:
                state=next(s for s in frame['cars'] if s['id']=='candidate')
                for key in ('x_m','y_m','speed_mps','wear','tyre_age_laps','compound','total_progress_m'):
                    self.assertEqual(state[key],a_states[frame['time_s']][key])

    def test_pace_tradeoff_physical_and_no_double_count(self):
        results={pace:RaceEngine({'total_laps':3,'retain_frames':False}).run(roster(pace)) for pace in ('push','balanced','save')}
        rows={pace:result['leaderboard'][0] for pace,result in results.items()}
        self.assertLess(rows['push']['race_time_s'],rows['balanced']['race_time_s'])
        self.assertLess(rows['balanced']['race_time_s'],rows['save']['race_time_s'])
        self.assertGreater(rows['push']['wear'],rows['balanced']['wear'])
        self.assertGreater(rows['balanced']['wear'],rows['save']['wear'])
        base={'total_laps':3,'retain_frames':False}
        override={**base,'model_overrides':{'alpha_fuel':99.,'gamma_track':15.,'pit_loss':100.,
                   'compounds':{'Soft':{'t_base':1000.,'d1':100.,'d2':1.}}}}
        a=RaceEngine(base).run(roster())
        b=RaceEngine(override).run(roster())
        self.assertEqual(a['leaderboard'][0]['race_time_s'],b['leaderboard'][0]['race_time_s'])
        held=RaceEngine({**base,'pit_service_s':7.5}).run(roster())
        self.assertAlmostEqual(held['leaderboard'][0]['race_time_s']-a['leaderboard'][0]['race_time_s'],5.,delta=.08)
        alias=RaceEngine({**base,'pit_loss_s':7.5}).run(roster())
        self.assertEqual(held['leaderboard'][0]['race_time_s'],alias['leaderboard'][0]['race_time_s'])
        self.assertEqual(a['frames'],[])

    def test_temperature_flag_and_event_seed_separation(self):
        scenario={'total_laps':3,'retain_frames':False,'random_sc':True,'environment_seed':123}
        schedule=generate_event_schedule(scenario)
        self.assertEqual(schedule,generate_event_schedule({**scenario,'optimizer_seed':999,'cars':['different']}))
        self.assertNotEqual(schedule,generate_event_schedule({**scenario,'environment_seed':124}))
        green=RaceEngine({'total_laps':3,'retain_frames':False}).run(roster())
        sc=RaceEngine({'total_laps':3,'retain_frames':False,'events':[{'kind':'vsc','start_s':10.,'duration_s':30.}]}).run(roster())
        self.assertGreater(sc['leaderboard'][0]['race_time_s'],green['leaderboard'][0]['race_time_s'])
        self.assertTrue(any(e['kind']=='vsc_start' for e in sc['events']))
        hot=RaceEngine({'total_laps':3,'retain_frames':False,'temperature_c':60.}).run(roster())
        self.assertGreater(hot['leaderboard'][0]['wear'],green['leaderboard'][0]['wear'])
        self.assertGreater(hot['leaderboard'][0]['race_time_s'],green['leaderboard'][0]['race_time_s'])

    def test_snapshot_manual_update_immutable_prefix_tyre_and_history(self):
        e=RaceEngine({'total_laps':5,'retain_frames':False})
        e.initialize([{'id':'a','strategy':[['Soft',2],['Medium',3]]}])
        while e.cars[0].completed_laps<1:
            e.step()
        history=deepcopy(e.cars[0].lap_records)
        state=e.cars[0].state
        before=e.snapshot()
        e.apply_strategy_update('a',[['Soft',3],['Medium',2]],snapshot_time_s=e.time_s)
        self.assertEqual(e.cars[0].state,state)
        self.assertEqual(e.cars[0].lap_records,history)
        before['cars'][0]['lap_records'][0]['lap']=999
        self.assertNotEqual(e.cars[0].lap_records[0]['lap'],999)
        with self.assertRaisesRegex(ValueError,'compound'):
            e.apply_strategy_update('a',[['Hard',3],['Medium',2]])
        with self.assertRaisesRegex(ValueError,'stale'):
            e.apply_strategy_update('a',[['Soft',3],['Medium',2]],snapshot_time_s=0.)
        while e.cars[0].stint_index==0 or e.cars[0].pit.state!='track':
            e.step()
        prefix=deepcopy(e.cars[0].stint_records)
        state=e.cars[0].state
        with self.assertRaisesRegex(ValueError,'immutable'):
            e.apply_strategy_update('a',[['Soft',2],['Medium',3]])
        self.assertEqual(e.cars[0].stint_records,prefix)
        self.assertEqual(e.cars[0].state,state)
        json.dumps(e.snapshot(),allow_nan=False)

    def test_snapshot_search_stay_box_tradeoffs_no_future_peeking(self):
        def decision(trigger,duration):
            e=RaceEngine({'total_laps':5,'retain_frames':False,'events':[{'kind':'sc','start_s':trigger,'duration_s':duration}]})
            e.initialize([{'id':'a','strategy':[['Soft',3],['Medium',2]],'replan':True}])
            while e.time_s<trigger+.1:
                e.step()
            decisions=[v for v in e.events if v['kind']=='replan_decision']
            self.assertEqual(len(decisions),1)
            return e,decisions[0]
        early,early_decision=decision(5.,1.)
        self.assertEqual(early_decision['discounted_pit_boundaries'],[])
        self.assertNotEqual(early_decision['strategy'][0][1],1)
        near,near_decision=decision(200.,1.)
        long,long_decision=decision(200.,150.)
        self.assertEqual(near_decision['strategy'],long_decision['strategy'])
        self.assertEqual(near_decision['remaining_objective_s'],long_decision['remaining_objective_s'])
        self.assertEqual(near_decision['method'],'snapshot_suffix_search')
        self.assertLessEqual(near_decision['evaluations'],240)
        self.assertIn(2,near_decision['discounted_pit_boundaries'])
        self.assertEqual(near_decision['strategy'][0][1],2)
        self.assertGreater(near_decision['current_tyre_age_laps'],1.)
        self.assertGreater(near_decision['estimated_gain_s'],0.)
        updates=[v for v in near.events if v['kind']=='strategy_update']
        self.assertEqual(updates[0]['retained_tyre_age_laps'],near_decision['current_tyre_age_laps'])
        self.assertEqual(len(near.cars[0].lap_records),1)

    def test_arena_grid_dependence_sc_no_overtake_mixed_lines(self):
        scenario={'total_laps':3,'race_mode':'arena','retain_frames':True,'events':[{'kind':'sc','start_s':0.,'duration_s':40.}]}
        cars=[{'id':'front','strategy':deepcopy(PLAN),'pace':'save','racing_line':'center'},
              {'id':'back','strategy':deepcopy(PLAN),'pace':'push','racing_line':'balanced'}]
        e=RaceEngine(scenario)
        result=e.run(cars)
        for frame in result['frames']:
            if frame['time_s']<=40:
                states={c['id']:c for c in frame['cars']}
                self.assertGreaterEqual(states['front']['total_progress_m'],states['back']['total_progress_m'])
        swapped=RaceEngine({**scenario,'retain_frames':False}).run(list(reversed(cars)))
        time=lambda r:next(c for c in r['leaderboard'] if c['id']=='back')['race_time_s']
        self.assertNotEqual(time(result),time(swapped))
        self.assertTrue(result['summary']['roster_dependent'])

    def test_tight_map_merge_and_braking_stay_inside_route(self):
        for track in ('monaco','hockenheim'):
            result=RaceEngine({'model_profile':'synthetic_generic','total_laps':3,'track_id':track,
                'retain_frames':False}).run([{'id':'a','strategy':[['Soft',2],['Medium',1]]}])
            self.assertEqual(result['status'],'completed')
            self.assertEqual(result['diagnostics']['route_excursion_count'],0)
            self.assertLess(result['diagnostics']['max_lateral_m'],1.)
            self.assertFalse(any(e['kind']=='model_route_excursion' for e in result['events']))

    def test_mixed_line_pace_flag_demo_has_no_hidden_excursions(self):
        scenario={'model_profile':'synthetic_generic','total_laps':3,'track_id':'monza',
            'retain_frames':False,'events':[{'kind':'sc','start_s':30.,'duration_s':30.}]}
        cars=[{'id':'balanced','strategy':deepcopy(PLAN),'racing_line':'balanced','pace':'balanced','replan':True},
              {'id':'push','strategy':deepcopy(PLAN),'racing_line':'late_apex','pace':'push'},
              {'id':'save','strategy':deepcopy(PLAN),'racing_line':'center','pace':'save'}]
        result=RaceEngine(scenario).run(cars)
        self.assertEqual(result['status'],'completed')
        self.assertEqual(result['diagnostics']['route_excursion_count'],0)
        self.assertLess(result['diagnostics']['max_lateral_m'],1.)
        self.assertTrue(any(e['kind']=='replan_decision' for e in result['events']))

    def test_timestep_halving_and_three_map_smoke(self):
        for track in ('monza','silverstone','suzuka'):
            coarse=RaceEngine({'total_laps':3,'track_id':track,'timestep_s':.05,'retain_frames':True}).run(roster())
            fine=RaceEngine({'total_laps':3,'track_id':track,'timestep_s':.025,'retain_frames':True}).run(roster())
            self.assertEqual(coarse['status'],'completed')
            self.assertEqual(fine['status'],'completed')
            a,b=coarse['leaderboard'][0]['race_time_s'],fine['leaderboard'][0]['race_time_s']
            self.assertLess(abs(a-b)/b,.01)
            for result in (coarse,fine):
                self.assertLess(max(abs(f['cars'][0]['lateral_m']) for f in result['frames']),4.)
                self.assertTrue(all(f['cars'][0]['friction_utilization']<=1.+1e-10 for f in result['frames']))
                json.dumps(result,allow_nan=False)

    def test_cancel_dnf_validation_and_resource_bounds(self):
        calls=[0]
        def cancel():
            calls[0]+=1
            return calls[0]>20
        cancelled=RaceEngine({'total_laps':3}).run(roster(),cancel_check=cancel)
        self.assertEqual(cancelled['status'],'cancelled')
        self.assertEqual(cancelled['leaderboard'][0]['status'],'cancelled')
        self.assertIsNone(cancelled['leaderboard'][0]['race_time_s'])
        dnf=RaceEngine({'total_laps':3,'max_time_s':1.}).run(roster())
        self.assertEqual(dnf['status'],'dnf')
        self.assertIsNone(dnf['leaderboard'][0]['race_time_s'])
        self.assertTrue(any(e['kind']=='time_limit_dnf' for e in dnf['events']))
        for value in ({'timestep_s':float('nan')},{'temperature_c':99.},{'timestep_s':.001},{'total_laps':True},{'events':[{'kind':'sc','start_s':0.,'duration_s':0.}]}):
            with self.assertRaises(ValueError):
                RaceEngine(value)
        with self.assertRaises(ValueError):
            RaceEngine({'total_laps':3}).run([{'id':'a','strategy':[['Soft',3]]}])
        with self.assertRaises(ValueError):
            RaceEngine({'total_laps':3}).run(roster()+roster())
        with self.assertRaisesRegex(ValueError,'resource bound'):
            RaceEngine({'total_laps':200,'timestep_s':.01}).run([{'id':str(i),'strategy':[['Soft',100],['Medium',100]]} for i in range(4)])


if __name__=='__main__':
    unittest.main()

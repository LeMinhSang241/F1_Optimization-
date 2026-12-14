import test from 'node:test';
import assert from 'node:assert/strict';
import {
  distributionGroups,
  empiricalCdf,
  lapTime,
  metricUnit,
  monteCarloGroups,
  monteCarloPoints,
  quantile,
  treatmentKey,
  treatmentLabel,
} from './results';
const row={status:'completed',solver:'daga',pace:'balanced',racing_line:'center',ablation:'baseline',replan:false,race_time_s:100};
test('distribution never pools unlike paces lines or replanning by solver',()=>{const groups=distributionGroups([row,{...row,pace:'push'},{...row,racing_line:'late_apex'},{...row,replan:true},{...row,ablation:'no_chaos'}],'race_time_s');assert.equal(groups.length,5);});
test('same treatment seeds share descriptive distribution',()=>{assert.deepEqual(distributionGroups([row,{...row,optimizer_seed:2,race_time_s:102}],'race_time_s')[0][1],[100,102]);});
test('backend treatment IDs preserve distinct optimizer configurations',()=>{assert.notEqual(treatmentKey({...row,treatment_id:'one'}),treatmentKey({...row,treatment_id:'two'}));});
test('failed and nonfinite measurements are not plotted as valid times',()=>assert.equal(distributionGroups([{...row,status:'failed'},{...row,race_time_s:NaN},{...row,race_time_s:null}],'race_time_s').length,0));
test('treatment labels expose policy and tuning dimensions',()=>{assert.match(treatmentLabel({...row,replan:true}),/daga \/ balanced \/ center \/ baseline \/ replan/);});
test('count and objective axes do not use seconds',()=>{assert.equal(metricUnit('evaluation_count'),'eval');assert.equal(metricUnit('objective_value'),'objective');assert.equal(metricUnit('runtime_s'),'s');});
test('physical lap records prefer lap durations over cumulative timestamps',()=>assert.equal(lapTime({lap_time_s:85,time_s:170}),85));
test('analytical lap records include pit and traffic components',()=>assert.equal(lapTime({running_time:82,pit_loss:23,traffic_loss:1}),106));
test('cumulative timestamp alone is not a lap duration',()=>assert.equal(lapTime({time_s:170}),null));

test('quantiles use linear interpolation without mutating the samples', () => {
  const values = [30, 0, 20, 10];
  assert.ok(Math.abs(quantile(values, 0.05)! - 1.5) < 1e-12);
  assert.equal(quantile(values, 0.25), 7.5);
  assert.equal(quantile(values, 0.5), 15);
  assert.equal(quantile(values, 0.75), 22.5);
  assert.ok(Math.abs(quantile(values, 0.95)! - 28.5) < 1e-12);
  assert.deepEqual(values, [30, 0, 20, 10]);
  assert.equal(quantile([7], 0.95), 7);
  assert.equal(quantile([], 0.5), null);
  assert.equal(quantile([NaN, Infinity], 0.5), null);
  assert.equal(quantile([7], -1), null);
  assert.equal(quantile([7], NaN), null);
});

test('ECDF combines ties into right-continuous probability jumps', () => {
  assert.deepEqual(empiricalCdf([20, 10, NaN, 10, Infinity]), [
    { x: 10, y: 2 / 3 },
    { x: 20, y: 1 },
  ]);
  assert.deepEqual(empiricalCdf([7]), [{ x: 7, y: 1 }]);
  assert.deepEqual(empiricalCdf([]), []);
});

test('fan statistics use only actual samples at each generation and retain every run', () => {
  const rows = [
    { ...row, id: 'one', history: { best_so_far: [100, 90, 80] } },
    { ...row, id: 'two', history: { best_so_far: [120, null] } },
    { ...row, id: 'three', history: { best_time: [110, 100] } },
  ];
  const [group] = monteCarloGroups(rows, 'convergence');
  assert.equal(group.runs.length, 3);
  assert.deepEqual(group.summary.map((point) => [point.x, point.count, point.p50]), [
    [0, 3, 110], [1, 2, 95], [2, 1, 80],
  ]);
  assert.equal(group.summary[0].p5, 101);
  assert.equal(group.summary[0].p25, 105);
  assert.equal(group.summary[0].p75, 115);
  assert.equal(group.summary[0].p95, 119);
  assert.deepEqual(group.outcomes, [80, 120, 100]);
});

test('Monte Carlo keeps cohorts and optimizer configurations separate', () => {
  const base = { ...row, history: { best_so_far: [100] }, cohort_id: 'a' };
  const groups = monteCarloGroups([
    { ...base, treatment_id: 'one' },
    { ...base, treatment_id: 'one', optimizer_seed: 2 },
    { ...base, treatment_id: 'two' },
    { ...base, treatment_id: 'one', cohort_id: 'b' },
  ], 'convergence');
  assert.deepEqual(groups.map((group) => group.runs.length), [2, 1, 1]);
  assert.equal(new Set(groups.map((group) => group.label)).size, 3);
});

test('failed, invalid and missing series remain in denominators without contributing samples', () => {
  const base = { ...row, history: { best_so_far: [100, 90] } };
  const [group] = monteCarloGroups([
    base,
    { ...base, status: 'failed' },
    { ...base, status: 'cancelled' },
    { ...base, violations: ['invalid strategy'] },
    { ...base, history: { best_so_far: [null, NaN, Infinity] } },
    { ...base, history: null },
  ], 'convergence');
  assert.equal(group.requested, 6);
  assert.equal(group.runs.length, 1);
  assert.deepEqual(group.outcomes, [90]);
  assert.deepEqual(monteCarloGroups([], 'convergence'), []);
});

test('lap fan uses stored lap numbers and component losses with one ECDF sample per run', () => {
  const [group] = monteCarloGroups([
    { ...row, lap_records: [
      { lap: 3, running_time: 80, pit_loss: 20, traffic_loss: 2 },
      { lap: 1, lap_time_s: 90, time_s: 90 },
      { lap: 2, time_s: 180 },
    ] },
    { ...row, lap_records: [{ lap: 1, lap_time: 100 }] },
  ], 'lap');
  assert.deepEqual(group.runs[0].points, [{ x: 1, y: 90 }, { x: 3, y: 102 }]);
  assert.deepEqual(group.outcomes, [96, 100]);
  assert.deepEqual(group.summary.map((point) => [point.x, point.count, point.p50]), [[1, 2, 95], [3, 1, 102]]);
});

test('series extraction handles legacy and malformed records without inventing telemetry', () => {
  assert.deepEqual(monteCarloPoints({ history: { best_so_far: null, best_time: [100, null, 80] } }, 'convergence'), [
    { x: 0, y: 100 }, { x: 2, y: 80 },
  ]);
  assert.deepEqual(monteCarloPoints({ history: { best_so_far: [], best_time: [100] } }, 'convergence'), []);
  assert.deepEqual(monteCarloPoints({ lap_records: [null, { lap_time_s: 90 }] }, 'lap'), [{ x: 2, y: 90 }]);
  assert.deepEqual(monteCarloPoints({ lap_records: [{ lap: 1, lap_time_s: 90 }, { lap: 1, lap_time_s: 92 }] }, 'lap'), [{ x: 1, y: 92 }]);
  assert.deepEqual(monteCarloPoints({ lap_records: {} }, 'lap'), []);
});

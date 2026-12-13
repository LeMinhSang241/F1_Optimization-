import { finite, isRecord, type JsonRecord } from '../types';

export function treatmentLabel(row: JsonRecord): string {
  const parts = [
    row.solver,
    row.pace,
    row.racing_line,
    row.ablation ?? 'baseline',
    row.replan === true ? 'replan' : 'fixed',
  ];
  if (isRecord(row.optimizer) && typeof row.optimizer.init_prior === 'string') {
    parts.push(row.optimizer.init_prior);
  }
  return parts.map((value) => String(value ?? 'unknown')).join(' / ');
}

export function treatmentKey(row: JsonRecord): string {
  if (typeof row.treatment_id === 'string') return row.treatment_id;
  return JSON.stringify([
    row.solver,
    row.pace,
    row.racing_line,
    row.ablation ?? 'baseline',
    row.replan ?? false,
    row.optimizer ?? null,
  ]);
}

export function distributionGroups(rows: JsonRecord[], metric: string): [string, number[]][] {
  const groups = new Map<string, { label: string; values: number[] }>();
  for (const row of rows) {
    if (row.status !== 'completed' || !finite(row[metric])) continue;
    const key = treatmentKey(row);
    const group = groups.get(key) ?? { label: treatmentLabel(row), values: [] };
    group.values.push(row[metric]);
    groups.set(key, group);
  }
  const counts = new Map<string, number>();
  return Array.from(groups.values()).map((group) => {
    const count = (counts.get(group.label) ?? 0) + 1;
    counts.set(group.label, count);
    return [count > 1 ? `${group.label} [config ${count}]` : group.label, group.values];
  });
}

export function metricUnit(metric: string): string {
  if (['race_time_s', 'runtime_s', 'optimizer_runtime_s', 'simulation_runtime_s'].includes(metric)) {
    return 's';
  }
  if (metric === 'evaluation_count') return 'eval';
  if (metric === 'objective_value') return 'objective';
  return '';
}

export function lapTime(record: JsonRecord): number | null {
  if (finite(record.lap_time_s)) return record.lap_time_s;
  if (finite(record.lap_time)) return record.lap_time;
  if (finite(record.running_time)) {
    return record.running_time
      + (finite(record.pit_loss) ? record.pit_loss : 0)
      + (finite(record.traffic_loss) ? record.traffic_loss : 0);
  }
  return null;
}

export function modelQuality(profile: unknown): string {
  return isRecord(profile) && isRecord(profile.provenance)
    ? String(profile.provenance.quality ?? profile.provenance.data_quality ?? 'unverified')
    : 'unverified';
}

export type MonteCarloSource = 'convergence' | 'lap';
export interface SamplePoint {
  x: number;
  y: number;
}
export interface MonteCarloRun {
  id: string;
  points: SamplePoint[];
}
export interface FanPoint {
  x: number;
  count: number;
  p5: number;
  p25: number;
  p50: number;
  p75: number;
  p95: number;
}
export interface MonteCarloGroup {
  key: string;
  label: string;
  runs: MonteCarloRun[];
  requested: number;
  summary: FanPoint[];
  outcomes: number[];
}

export function quantile(values: number[], probability: number): number | null {
  const sorted = values.filter(finite).sort((left, right) => left - right);
  if (!sorted.length || !finite(probability) || probability < 0 || probability > 1) return null;
  const position = (sorted.length - 1) * probability;
  const lower = Math.floor(position);
  const fraction = position - lower;
  return sorted[lower] * (1 - fraction) + sorted[Math.ceil(position)] * fraction;
}

export function empiricalCdf(values: number[]): SamplePoint[] {
  const sorted = values.filter(finite).sort((left, right) => left - right);
  return sorted.flatMap((value, index) => {
    if (index + 1 < sorted.length && value === sorted[index + 1]) return [];
    return [{ x: value, y: (index + 1) / sorted.length }];
  });
}

export function monteCarloPoints(row: JsonRecord, source: MonteCarloSource): SamplePoint[] {
  if (source === 'convergence') {
    const history = isRecord(row.history) ? row.history : {};
    const values = Array.isArray(history.best_so_far) ? history.best_so_far : history.best_time;
    if (!Array.isArray(values)) return [];
    return values.flatMap((value, index) => finite(value) ? [{ x: index, y: value }] : []);
  }
  const records = Array.isArray(row.lap_records) ? row.lap_records : [];
  const points = new Map<number, number>();
  for (const [index, record] of records.entries()) {
    if (!isRecord(record)) continue;
    const value = lapTime(record);
    const lap = finite(record.lap) ? record.lap : index + 1;
    if (finite(value)) points.set(lap, value);
  }
  return Array.from(points, ([x, y]) => ({ x, y })).sort((left, right) => left.x - right.x);
}

export function monteCarloGroups(rows: JsonRecord[], source: MonteCarloSource): MonteCarloGroup[] {
  const groups = new Map<string, MonteCarloGroup>();
  for (const row of rows) {
    const key = JSON.stringify([row.cohort_id ?? null, treatmentKey(row)]);
    const group = groups.get(key) ?? {
      key,
      label: treatmentLabel(row),
      runs: [],
      requested: 0,
      summary: [],
      outcomes: [],
    };
    group.requested += 1;
    groups.set(key, group);
    if (row.status !== 'completed' || (Array.isArray(row.violations) && row.violations.length)) continue;
    const points = monteCarloPoints(row, source);
    if (!points.length) continue;
    group.runs.push({ id: String(row.id ?? group.runs.length), points });
    const outcome = source === 'convergence'
      ? points[points.length - 1].y
      : points.reduce((sum, point) => sum + point.y, 0) / points.length;
    group.outcomes.push(outcome);
  }
  const labelCounts = new Map<string, number>();
  return Array.from(groups.values()).map((group) => {
    const count = (labelCounts.get(group.label) ?? 0) + 1;
    labelCounts.set(group.label, count);
    if (count > 1) group.label += ` [config ${count}]`;
    const samples = new Map<number, number[]>();
    for (const run of group.runs) {
      for (const point of run.points) {
        const values = samples.get(point.x) ?? [];
        values.push(point.y);
        samples.set(point.x, values);
      }
    }
    group.summary = Array.from(samples, ([x, values]) => ({
      x,
      count: values.length,
      p5: quantile(values, 0.05)!,
      p25: quantile(values, 0.25)!,
      p50: quantile(values, 0.5)!,
      p75: quantile(values, 0.75)!,
      p95: quantile(values, 0.95)!,
    })).sort((left, right) => left.x - right.x);
    return group;
  });
}

import { useEffect, useMemo, useState } from 'react';
import {
  ArrowRight,
  Beaker,
  Check,
  ChevronRight,
  ClipboardList,
  Download,
  Eye,
  History,
  Play,
  RefreshCw,
  Upload,
} from 'lucide-react';
import { api, downloadJson, importJson } from '../api';
import { useJob, usePersisted } from '../hooks';
import {
  activeJob,
  DEFAULT_OPTIMIZER,
  DEFAULT_SCENARIO,
  errorText,
  isRecord,
  pretty,
  type Catalog,
  type ExperimentEntry,
  type ExperimentPlan,
  type JsonRecord,
  type ModelMode,
  type OptimizerConfig,
  type Scenario,
} from '../types';
import {
  Empty,
  ErrorNotice,
  Field,
  JobProgress,
  Metric,
  Panel,
  Status,
  Toggle,
} from '../components/ui';
import { JsonEditor, OptimizerEditor, ScenarioEditor } from '../components/ScenarioEditor';
import { CampaignPanel } from './CampaignPanel';
interface MatrixState {
  scenario: Scenario;
  track_ids: string[];
  solvers: string[];
  paces: string[];
  lines: string[];
  optimizer_seeds: string;
  environment_seeds: string;
  sweep: JsonRecord;
  ablations: JsonRecord[];
  optimizer: OptimizerConfig;
  compare_replan?: boolean;
  replay_policy: { mode: string; count: number };
  workers: number;
  max_runs: number;
  max_evaluations: number;
}
const initial: MatrixState = {
  scenario: { ...DEFAULT_SCENARIO, model_mode: 'analytical', total_laps: 8 },
  track_ids: ['monza'],
  solvers: ['daga', 'sga', 'greedy', 'dp'],
  paces: ['balanced'],
  lines: ['center'],
  optimizer_seeds: '1, 2, 3',
  environment_seeds: '42',
  sweep: {},
  ablations: [{ name: 'baseline' }],
  optimizer: DEFAULT_OPTIMIZER,
  replay_policy: { mode: 'none', count: 1 },
  workers: 2,
  max_runs: 500,
  max_evaluations: 2000000,
};
function seeds(text: string) {
  const values = text
    .split(/[,\s]+/)
    .filter(Boolean)
    .map(Number);
  if (
    !values.length ||
    values.some((value) => !Number.isInteger(value) || value < 0 || value > 2147483647)
  )
    throw new Error('Seeds must be comma-separated non-negative integers (max 2147483647).');
  return [...new Set(values)];
}
export function ExperimentsPage({
  catalog,
  onOpenResults,
}: {
  catalog: Catalog | null;
  onOpenResults: (id: string) => void;
}) {
  const [mode, setMode] = useState<'campaign' | 'matrix'>('campaign');
  const [matrix, setMatrix] = usePersisted<MatrixState>('apex:matrix:v2', initial);
  const [advanced, setAdvanced] = useState(false);
  const [customSpec, setCustomSpec] = useState<JsonRecord | null>(null);
  const [plan, setPlan] = useState<ExperimentPlan | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState<ExperimentEntry[]>([]);
  const [jobId, setJobId] = usePersisted<string | null>('apex:experiment-job', null);
  const { job, error: jobError } = useJob(jobId, () => setJobId(null));
  const [previewSignature, setPreviewSignature] = useState('');
  const change = (patch: Partial<MatrixState>) => {
    setMatrix({ ...matrix, ...patch });
    setCustomSpec(null);
    setPlan(null);
  };
  const spec = useMemo(
    () =>
      customSpec ?? {
        name: `${matrix.scenario.track_id} / ${matrix.scenario.model_mode}`,
        scenarios: (matrix.track_ids.length ? matrix.track_ids : [matrix.scenario.track_id]).map(
          (track_id) => ({ ...matrix.scenario, track_id }),
        ),
        solvers: matrix.solvers,
        paces: matrix.paces,
        racing_lines: matrix.lines,
        optimizer_seeds: seedsSafe(matrix.optimizer_seeds),
        environment_seeds: seedsSafe(matrix.environment_seeds),
        sweep: matrix.sweep,
        ablations: matrix.ablations,
        optimizer: matrix.optimizer,
        replanning: matrix.compare_replan ? [false, true] : [false],
        replay_policy: matrix.replay_policy,
        limits: { max_runs: matrix.max_runs, max_evaluations: matrix.max_evaluations },
      },
    [matrix, customSpec],
  );
  const signature = pretty(spec);
  const ready = plan && signature === previewSignature;
  const refresh = () =>
    api
      .experiments()
      .then((data) => setHistory(data.experiments))
      .catch((issue) => setError(errorText(issue)));
  useEffect(() => {
    void refresh();
  }, []);
  useEffect(() => {
    if (job && !activeJob(job)) void refresh();
  }, [job]);
  async function preview() {
    setBusy(true);
    setError('');
    try {
      if (!customSpec) {
        seeds(matrix.optimizer_seeds);
        seeds(matrix.environment_seeds);
      }
      const result = await api.preview(spec);
      setPlan(result);
      setPreviewSignature(signature);
    } catch (issue) {
      setError(errorText(issue));
    } finally {
      setBusy(false);
    }
  }
  async function start() {
    if (!ready) return;
    setBusy(true);
    setError('');
    try {
      const result = await api.startExperiment(spec, matrix.workers);
      setJobId(result.job_id);
      void refresh();
    } catch (issue) {
      setError(errorText(issue));
    } finally {
      setBusy(false);
    }
  }
  async function resume(id: string) {
    setBusy(true);
    try {
      const result = await api.resume(id, matrix.workers);
      setJobId(result.job_id);
      void refresh();
    } catch (issue) {
      setError(errorText(issue));
    } finally {
      setBusy(false);
    }
  }
  const localCount =
    (matrix.compare_replan ? 2 : 1) *
    (matrix.track_ids.length || 1) *
    matrix.solvers.length *
    matrix.paces.length *
    matrix.lines.length *
    seedsSafe(matrix.optimizer_seeds).length *
    seedsSafe(matrix.environment_seeds).length *
    Math.max(1, matrix.ablations.length) *
    Object.values(matrix.sweep).reduce<number>(
      (total, values) => total * (Array.isArray(values) ? values.length : 1),
      1,
    );
  const modeNav = (
    <div className="page-subbar">
      <div className="subbar-left">
        <div className="subbar-segmented">
          <button
            className={mode === 'campaign' ? 'active' : ''}
            onClick={() => setMode('campaign')}
          >
            End-to-end campaign
          </button>
          <button className={mode === 'matrix' ? 'active' : ''} onClick={() => setMode('matrix')}>
            Custom matrix
          </button>
        </div>
        <span className="subbar-meta">Full Experiments · Bounded local execution</span>
      </div>
      <span className="subbar-meta monospace">Workers 1–4 · CPU deterministic</span>
    </div>
  );
  if (mode === 'campaign')
    return (
      <div className="experiments-shell">
        {modeNav}
        <div className="experiments-body">
          <CampaignPanel onOpenResults={onOpenResults} />
        </div>
      </div>
    );
  return (
    <div className="experiments-shell">
      {modeNav}
      <div className="matrix-page">
        <div className="page-intro">
          <button className="secondary-button" onClick={() => setAdvanced(!advanced)}>
            <ClipboardList size={15} />
            {advanced ? 'Matrix builder' : 'Spec editor'}
          </button>
        </div>
      <ErrorNotice message={error} onClose={() => setError('')} />
      <div className="experiment-workspace">
        <div className="experiment-config">
          <Panel title="Experimental design" kicker="MATRIX BUILDER" action={<Beaker size={17} />}>
            <div className="panel-content">
              {advanced ? (
                <>
                  <JsonEditor
                    key={signature}
                    label="Complete experiment spec"
                    value={spec}
                    onChange={(value) => {
                      setCustomSpec(value);
                      setPlan(null);
                    }}
                    hint="JSON only. No executable code; all fields are validated by the local backend."
                  />
                  <div className="button-row">
                    <button
                      className="small-button"
                      onClick={() => downloadJson('apex-experiment.json', spec)}
                    >
                      <Download size={12} />
                      Export spec
                    </button>
                    <label className="button small-button">
                      <Upload size={12} />
                      Import spec
                      <input
                        hidden
                        type="file"
                        accept=".json,application/json"
                        onChange={async (event) => {
                          const file = event.target.files?.[0];
                          if (!file) return;
                          try {
                            const imported = await importJson(file);
                            if (!isRecord(imported))
                              throw new Error('Experiment spec must be an object.');
                            setCustomSpec(imported);
                            setPlan(null);
                          } catch (issue) {
                            setError(errorText(issue));
                          }
                          event.target.value = '';
                        }}
                      />
                    </label>
                  </div>
                </>
              ) : (
                <>
                  <ScenarioEditor
                    scenario={matrix.scenario}
                    onChange={(scenario) =>
                      change({
                        scenario,
                        track_ids: [scenario.track_id],
                        solvers:
                          scenario.model_mode === 'analytical'
                            ? matrix.solvers
                            : matrix.solvers.filter((solver) => solver !== 'dp'),
                      })
                    }
                    catalog={catalog}
                    experiment
                  />
                  <details className="setup-details">
                    <summary>
                      Multi-circuit benchmark <span>{matrix.track_ids.length} maps</span>
                    </summary>
                    <div className="track-selection-actions">
                      <button
                        className="small-button"
                        onClick={() =>
                          change({ track_ids: catalog?.tracks.map((track) => track.id) ?? [] })
                        }
                      >
                        Entire offline catalog
                      </button>
                      <button
                        className="small-button"
                        onClick={() => change({ track_ids: [matrix.scenario.track_id] })}
                      >
                        Selected circuit only
                      </button>
                    </div>
                    <div className="checkbox-grid tracks-checklist">
                      {catalog?.tracks.map((track) => (
                        <label key={track.id}>
                          <input
                            type="checkbox"
                            checked={matrix.track_ids.includes(track.id)}
                            onChange={(event) =>
                              change({
                                track_ids: event.target.checked
                                  ? [...matrix.track_ids, track.id]
                                  : matrix.track_ids.filter((id) => id !== track.id),
                              })
                            }
                          />
                          {track.name}
                        </label>
                      ))}
                    </div>
                    <p className="muted small">
                      Cross-map summaries use ranks / relative gaps, never a mean of raw seconds
                      across maps. Model coefficients remain explicit and may not be calibrated for
                      selected maps.
                    </p>
                  </details>
                  <Dimension
                    label="Solvers"
                    values={[
                      'daga',
                      'sga',
                      'greedy',
                      ...(matrix.scenario.model_mode === 'analytical' ? ['dp'] : []),
                    ]}
                    selected={matrix.solvers}
                    onChange={(solvers) => change({ solvers })}
                  />
                  <Dimension
                    label="Pace controllers"
                    values={['balanced', 'push', 'save']}
                    selected={matrix.paces}
                    onChange={(paces) => change({ paces })}
                  />
                  <Dimension
                    label="Racing lines"
                    values={['center', 'balanced', 'late_apex']}
                    selected={matrix.lines}
                    onChange={(lines) => change({ lines })}
                  />
                  <div className="field-grid">
                    <Field label="Optimizer seeds" hint="Independent optimizer trials">
                      <input
                        value={matrix.optimizer_seeds}
                        onChange={(event) => change({ optimizer_seeds: event.target.value })}
                      />
                    </Field>
                    <Field label="Environment seeds" hint="Paired across treatments">
                      <input
                        value={matrix.environment_seeds}
                        onChange={(event) => change({ environment_seeds: event.target.value })}
                      />
                    </Field>
                  </div>
                  <OptimizerEditor
                    value={matrix.optimizer}
                    onChange={(optimizer) => change({ optimizer })}
                  />
                  {matrix.scenario.model_mode === 'full_2d' && (
                    <div className="toggle-stack">
                      <Toggle
                        label="Compare fixed plan vs SC / VSC replanning"
                        checked={matrix.compare_replan ?? false}
                        onChange={(compare_replan) => change({ compare_replan })}
                        hint="Paired environment schedules; optimizer changes only the remaining suffix after an observed event."
                      />
                    </div>
                  )}
                  <details className="setup-details">
                    <summary>Parameter sweeps & ablation variants</summary>
                    <JsonEditor
                      label="Scenario sweeps"
                      value={matrix.sweep}
                      onChange={(sweep) => change({ sweep })}
                      hint={
                        'Dot-path keys map to arrays, e.g. {"temperature_c":[25,35],"rules.max_stops":[2,3]}.'
                      }
                    />
                    <div className="toggle-stack">
                      {[
                        { name: 'no_adaptive', key: 'adaptive', label: 'Without adaptive rates' },
                        { name: 'no_chaos', key: 'chaos', label: 'Without chaos' },
                        {
                          name: 'no_split_merge',
                          key: 'split_merge',
                          label: 'Without structural mutation',
                        },
                        {
                          name: 'no_physics_repair',
                          key: 'physics_repair',
                          label: 'Without physics-aware repair',
                        },
                      ].map((ablation) => (
                        <Toggle
                          key={ablation.name}
                          label={ablation.label}
                          checked={matrix.ablations.some((value) => value.name === ablation.name)}
                          onChange={(checked) =>
                            change({
                              ablations: checked
                                ? [
                                    ...matrix.ablations,
                                    { name: ablation.name, optimizer: { [ablation.key]: false } },
                                  ]
                                : matrix.ablations.filter((value) => value.name !== ablation.name),
                            })
                          }
                        />
                      ))}
                    </div>
                    <p className="muted small">
                      Baseline is always retained. Ablation flags are applied to each solver;
                      exact/heuristic solvers may not use GA-specific flags.
                    </p>
                  </details>
                </>
              )}
              <details className="setup-details">
                <summary>Resource limits & replay persistence</summary>
                <div className="field-grid">
                  <Field label="Parallel workers">
                    <select
                      value={matrix.workers}
                      onChange={(event) => change({ workers: Number(event.target.value) })}
                    >
                      {[1, 2, 3, 4].map((value) => (
                        <option key={value}>{value}</option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Maximum runs">
                    <input
                      type="number"
                      min="1"
                      max="10000"
                      value={matrix.max_runs}
                      onChange={(event) => change({ max_runs: Number(event.target.value) })}
                    />
                  </Field>
                  <Field label="Maximum evaluations">
                    <input
                      type="number"
                      min="1"
                      value={matrix.max_evaluations}
                      onChange={(event) => change({ max_evaluations: Number(event.target.value) })}
                    />
                  </Field>
                  <Field label="Replay policy">
                    <select
                      value={matrix.replay_policy.mode}
                      onChange={(event) =>
                        change({
                          replay_policy: { ...matrix.replay_policy, mode: event.target.value },
                        })
                      }
                    >
                      <option value="none">None - numerical results only</option>
                      <option value="top">Top valid runs</option>
                      <option value="all">All runs - resource intensive</option>
                    </select>
                  </Field>
                  {matrix.replay_policy.mode === 'top' && (
                    <Field label="Top replay count">
                      <input
                        type="number"
                        min="1"
                        max="20"
                        value={matrix.replay_policy.count}
                        onChange={(event) =>
                          change({
                            replay_policy: {
                              ...matrix.replay_policy,
                              count: Number(event.target.value),
                            },
                          })
                        }
                      />
                    </Field>
                  )}
                </div>
              </details>
            </div>
          </Panel>
        </div>
        <div className="experiment-side">
          <Panel
            title="Execution plan"
            kicker="PREVIEW BEFORE RUN"
            action={<span className="number-tag">02</span>}
          >
            <div className="panel-content">
              <div className="plan-metrics">
                <Metric
                  label={plan ? 'VALIDATED CASES' : 'LOCAL CASE ESTIMATE'}
                  value={plan?.total_runs ?? (customSpec ? '—' : localCount)}
                />
                <Metric
                  label="EVALUATION BUDGET"
                  value={plan ? plan.estimated_evaluations.toLocaleString() : '—'}
                />
              </div>
              <p className="muted">
                No matrix runs until the server validates its size, rules, models, maps and resource
                limits.
              </p>
              <button
                className="secondary-button full-width"
                disabled={busy || activeJob(job) || !catalog}
                onClick={() => void preview()}
              >
                <Eye size={15} />
                {busy ? 'Validating…' : 'Preview matrix'}
              </button>
              {plan && (
                <>
                  <div className="plan-confirm">
                    <Check size={15} />
                    {ready
                      ? 'Plan validated - ready to execute'
                      : 'Settings changed - preview again'}
                  </div>
                  {plan.warnings.map((warning, index) => (
                    <div className="notice warning" key={index}>
                      {warning}
                    </div>
                  ))}
                  <div className="plan-preview">
                    {plan.preview?.slice(0, 5).map((item, index) => (
                      <div key={index}>
                        <span>{String(index + 1).padStart(2, '0')}</span>
                        <div>
                          <strong>
                            {String(item.solver)} / {String(item.pace)}
                          </strong>
                          <small>
                            {String(isRecord(item.scenario) ? item.scenario.track_id : '')} - seed{' '}
                            {String(item.optimizer_seed)} - {String(item.racing_line)}
                          </small>
                        </div>
                      </div>
                    ))}
                    {plan.total_runs > 5 && (
                      <small className="muted">+ {plan.total_runs - 5} additional cases</small>
                    )}
                  </div>
                </>
              )}
              <button
                className="primary-button full-width"
                disabled={!ready || busy || activeJob(job)}
                onClick={() => void start()}
              >
                <Play size={14} fill="currentColor" />
                Run experiment
                <ArrowRight size={15} />
              </button>
              <p className="muted small">
                Persisted case-by-case. You can cancel safely and resume missing / interrupted cases
                later.
              </p>
            </div>
          </Panel>
          <JobProgress job={job} error={jobError} onError={setError} />
          {job?.experiment_id && (
            <button
              className="secondary-button full-width"
              onClick={() => onOpenResults(job.experiment_id!)}
            >
              Inspect experiment results
              <ChevronRight size={14} />
            </button>
          )}
          <Panel
            title="Experiment archive"
            kicker="ON DISK / NOT JUST THIS TAB"
            action={
              <button
                className="icon-button"
                aria-label="Refresh experiments"
                onClick={() => void refresh()}
              >
                <RefreshCw size={14} />
              </button>
            }
          >
            {history.length ? (
              <div className="experiment-history">
                {history.map((item) => (
                  <div key={item.id}>
                    <button onClick={() => onOpenResults(item.id)}>
                      <div>
                        <strong>{String(item.name ?? item.id)}</strong>
                        <small>{item.created_at ?? item.id}</small>
                      </div>
                      <Status value={item.status ?? 'saved'} />
                      <ChevronRight size={14} />
                    </button>
                    {!['running', 'queued', 'completed'].includes(item.status ?? '') && (
                      <button
                        className="small-button resume-button"
                        disabled={busy || activeJob(job)}
                        onClick={() => void resume(item.id)}
                      >
                        <History size={12} />
                        Resume missing cases
                      </button>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <Empty icon={<Beaker size={22} />} title="No experiments yet">
                Start with one circuit and three optimizer seeds. Increase the matrix only after
                inspecting the preview.
              </Empty>
            )}
          </Panel>
          <div className="scientific-note">
            <p>
              <strong>Failure-aware comparisons.</strong> Incomplete cohorts are not eligible for
              mean-time ranking. DP is an exact reference only for its analytical state space. Arena
              heats are roster-dependent, not independent samples.
            </p>
          </div>
        </div>
      </div>
      </div>
    </div>
  );
}
function seedsSafe(text: string) {
  try {
    return seeds(text);
  } catch {
    return [];
  }
}
function Dimension({
  label,
  values,
  selected,
  onChange,
}: {
  label: string;
  values: string[];
  selected: string[];
  onChange: (values: string[]) => void;
}) {
  return (
    <div className="dimension">
      <span className="field-label">{label}</span>
      <div className="choice-chips">
        {values.map((value) => (
          <button
            key={value}
            className={selected.includes(value) ? 'active' : ''}
            onClick={() =>
              onChange(
                selected.includes(value)
                  ? selected.filter((item) => item !== value)
                  : [...selected, value],
              )
            }
          >
            {selected.includes(value) && <Check size={12} />} {value.replaceAll('_', ' ')}
          </button>
        ))}
      </div>
    </div>
  );
}
export function makeScenarioMode(scenario: Scenario, mode: ModelMode) {
  return { ...scenario, model_mode: mode };
}

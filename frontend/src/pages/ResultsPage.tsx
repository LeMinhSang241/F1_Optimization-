import { useEffect, useMemo, useState } from 'react';
import {
  ArrowDownToLine,
  BarChart3,
  ChevronRight,
  FileJson,
  Flag,
  RefreshCw,
  Table2,
} from 'lucide-react';
import { api, downloadJson } from '../api';
import {
  activeJob,
  errorText,
  finite,
  isRecord,
  type ExperimentDetail,
  type ExperimentEntry,
  type JsonRecord,
  type RunResult,
} from '../types';
import {
  DistributionChart,
  EcdfChart,
  historySeries,
  LineChart,
  MonteCarloFanChart,
} from '../components/Charts';
import { MetricsTable, type Column } from '../components/MetricsTable';
import {
  Empty,
  ErrorNotice,
  Field,
  JsonDetails,
  Metric,
  Panel,
  Provenance,
  Status,
  formatTime,
} from '../components/ui';
import { ReplayViewer, buildTelemetrySeries } from '../replay/ReplayViewer';
import { cohortIds, cohortRuns } from '../lib/setup';
import { monteCarloGroups } from '../lib/results';
const runColumns: Column[] = [
  { key: 'id', label: 'Run' },
  { key: 'status' },
  { key: 'solver' },
  { key: 'pace' },
  { key: 'race_time_s', label: 'Race time / s' },
  { key: 'objective_value', label: 'Objective' },
  { key: 'runtime_s', label: 'Total wall runtime / s' },
  { key: 'optimizer_runtime_s', label: 'Optimizer runtime / s' },
  { key: 'evaluation_count', label: 'Evaluations' },
  { key: 'optimizer_seed', label: 'Opt seed' },
  { key: 'environment_seed', label: 'Env seed' },
  { key: 'racing_line' },
  { key: 'track_id' },
  { key: 'model_mode' },
  { key: 'optimality_gap_pct' },
  { key: 'reference_type' },
  { key: 'strategy' },
  { key: 'violations' },
  { key: 'cohort_id' },
  { key: 'config_hash' },
  { key: 'error' },
];
export function ResultsPage({
  selectedId,
  onSelect,
}: {
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const [history, setHistory] = useState<ExperimentEntry[]>([]);
  const [detail, setDetail] = useState<ExperimentDetail | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [tab, setTab] = useState('runs');
  const [selectedRun, setSelectedRun] = useState<RunResult | null>(null);
  const [chart, setChart] = useState('distribution');
  const [chartMetric, setChartMetric] = useState('race_time_s');
  const [tableScope, setTableScope] = useState('selected');
  const [serverPlot, setServerPlot] = useState('');
  const [cohort, setCohort] = useState('');
  const refresh = async () => {
    if (!selectedId) return;
    setError('');
    try {
      const response = await api.experiment(selectedId);
      setDetail(response);
      setSelectedRun((previous) =>
        previous
          ? (response.runs.find((run) => run.id === previous.id) ?? previous)
          : (response.runs[0] ?? null),
      );
    } catch (issue) {
      setError(errorText(issue));
    }
  };
  useEffect(() => {
    void api
      .experiments()
      .then((data) => {
        setHistory(data.experiments);
        if (!selectedId && data.experiments[0]) onSelect(data.experiments[0].id);
      })
      .catch((issue) => setError(errorText(issue)));
  }, []);
  useEffect(() => {
    setSelectedRun(null);
    setDetail(null);
    setLoading(true);
    void refresh().finally(() => setLoading(false));
  }, [selectedId]);
  useEffect(() => {
    if (!detail || !['running', 'queued'].includes(detail.experiment.status ?? '')) return;
    let alive = true;
    const timer = window.setTimeout(() => {
      if (alive) void refresh();
    }, 1800);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [detail, selectedId]);
  const allRuns = detail?.runs ?? [];
  const cohorts = cohortIds(allRuns);
  const effectiveCohort = cohorts.includes(cohort) ? cohort : (cohorts[0] ?? '');
  const runs = useMemo(() => cohortRuns(allRuns, effectiveCohort), [allRuns, effectiveCohort]);
  const allGroups =
    isRecord(detail?.summary) && Array.isArray(detail?.summary.groups)
      ? (detail.summary.groups as JsonRecord[])
      : [];
  const groups = allGroups.filter((group) => group.cohort_id === effectiveCohort);
  const groupsRows = groups.map((group) => ({
    ...group,
    race_time_mean: isRecord(group.race_time) ? group.race_time.mean : null,
    race_time_std: isRecord(group.race_time) ? group.race_time.std : null,
    mean_ci: isRecord(group.race_time) ? group.race_time.mean_ci : null,
    runtime_mean: isRecord(group.runtime) ? group.runtime.mean : null,
  }));
  const source = tableScope === 'all' ? runs : selectedRun ? [selectedRun] : [];
  const rows = useMemo(() => {
    if (tab === 'runs') return runs as JsonRecord[];
    if (tab === 'groups') return groupsRows;
    if (tab === 'comparisons')
      return detail?.comparisons.filter((row) => row.cohort_id === effectiveCohort) ?? [];
    if (tab === 'generations') return source.flatMap((run) => historyRows(run));
    if (['laps', 'stints', 'events'].includes(tab)) {
      const key = tab === 'laps' ? 'lap_records' : tab === 'stints' ? 'stint_records' : 'events';
      return source.flatMap((run) =>
        (Array.isArray(run[key]) ? run[key] : []).map((row) => ({
          run_id: run.id,
          solver: run.solver,
          ...row,
        })),
      );
    }
    return [];
  }, [tab, runs, source, detail, groupsRows]);
  const successful = runs.filter((run) => run.status === 'completed' && finite(run.race_time_s));
  const best = successful.reduce<number | null>(
    (value, run) => (value === null ? run.race_time_s : Math.min(value, run.race_time_s!)),
    null,
  );
  useEffect(() => {
    if (selectedRun?.cohort_id !== effectiveCohort) setSelectedRun(runs[0] ?? null);
  }, [effectiveCohort, selectedRun?.cohort_id]);
  async function selectRun(row: JsonRecord) {
    if (!selectedId) return;
    try {
      const run = await api.run(selectedId, String(row.id));
      setSelectedRun(run);
    } catch (issue) {
      setError(errorText(issue));
    }
  }
  return (
    <>
      <div className="page-intro">
        <div>
          <h1>Experiment data</h1>
        </div>
        <div className="row">
          <select
            aria-label="Select experiment"
            value={selectedId ?? ''}
            onChange={(event) => onSelect(event.target.value)}
          >
            <option value="" disabled>
              Select an experiment
            </option>
            {history.map((item) => (
              <option key={item.id} value={item.id}>
                {String(item.name ?? item.id)} - {item.status ?? 'saved'}
              </option>
            ))}
          </select>
          <button
            className="icon-button"
            aria-label="Refresh results"
            onClick={() => void refresh()}
          >
            <RefreshCw size={16} />
          </button>
        </div>
      </div>
      <ErrorNotice message={error} onClose={() => setError('')} />
      {!detail ? (
        <Panel title="Experiment results">
          <Empty
            icon={<BarChart3 size={26} />}
            title={loading ? 'Loading experiment…' : 'Your evidence starts with an experiment'}
          >
            Run a validated matrix in Experiments, then inspect its persisted measurements here.
          </Empty>
        </Panel>
      ) : (
        <>
          <div className="results-topline">
            <div className="row">
              <Status value={detail.experiment.status ?? 'saved'} />
              <code>{detail.experiment.id}</code>
            </div>
            <div className="button-row">
              {['csv', 'json', 'parquet'].map((format) => (
                <a
                  key={format}
                  className="small-button"
                  href={api.exportUrl(detail.experiment.id, format)}
                  download
                >
                  <ArrowDownToLine size={12} />
                  {format.toUpperCase()}
                </a>
              ))}
              <button
                className="small-button"
                onClick={() =>
                  downloadJson(`${detail.experiment.id}-summary.json`, {
                    summary: detail.summary,
                    comparisons: detail.comparisons,
                  })
                }
              >
                <FileJson size={12} />
                Summary
              </button>
            </div>
          </div>
          <div className="cohort-selector">
            <Field label="Comparable cohort">
              <select
                aria-label="Comparable cohort"
                value={effectiveCohort}
                onChange={(event) => setCohort(event.target.value)}
              >
                {cohorts.map((id, index) => {
                  const run = allRuns.find((item) => item.cohort_id === id);
                  return (
                    <option key={id} value={id}>
                      {index + 1}. {run?.track_id} / {run?.model_mode} / {run?.model_profile} - {id}
                    </option>
                  );
                })}
              </select>
            </Field>
            <p>
              Tables, raw-time plots, and best time are restricted to this cohort. Exports retain
              the complete experiment. Cross-cohort ranks / relative gaps are available in the
              summary JSON.
            </p>
          </div>
          <div className="results-metrics">
            <Metric
              label="REQUESTED"
              value={String(detail.summary.requested_count ?? '—')}
              hint={`${allRuns.length} persisted experiment records`}
            />
            <Metric
              label="SUCCESSFUL"
              value={String(detail.summary.successful_count ?? successful.length)}
              hint={`${String(detail.summary.unsuccessful_count ?? 0)} unsuccessful; ${String(detail.summary.not_executed_count ?? 0)} not executed`}
            />
            <Metric
              label="BEST VALID TIME"
              value={formatTime(best)}
              hint="Selected comparable cohort only; not a mean ranking"
            />
            <Metric
              label="ELIGIBLE TREATMENTS"
              value={groups.filter((group) => group.eligible_for_ranking).length}
              unit={`/ ${groups.length}`}
              hint="Incomplete groups excluded from mean ranking"
            />
          </div>
          {Array.isArray(detail.summary.warnings) && detail.summary.warnings.length > 0 && (
            <div className="notice warning">{detail.summary.warnings.map(String).join(' - ')}</div>
          )}
          <Panel
            title="Performance lens"
            kicker="INTERACTIVE / RAW MEASUREMENTS"
            action={
              <div className="row">
                <select
                  aria-label="Chart type"
                  value={chart}
                  onChange={(event) => setChart(event.target.value)}
                >
                  <option value="distribution">Run distribution</option>
                  <option value="convergence">GA convergence / Monte Carlo fan</option>
                  <option value="convergence_ecdf">GA final objective / ECDF</option>
                  <option value="adaptation">Adaptive rates / diversity</option>
                  <option value="lap">Lap progression / Monte Carlo fan</option>
                  <option value="lap_ecdf">Mean recorded lap time / ECDF</option>
                  <option value="speed">Replay speed</option>
                  <option value="wear">Replay wear</option>
                  <option value="success">Cohort success rate</option>
                </select>
                {chart === 'distribution' && (
                  <select
                    aria-label="Distribution metric"
                    value={chartMetric}
                    onChange={(event) => setChartMetric(event.target.value)}
                  >
                    <option value="race_time_s">Race time</option>
                    <option value="runtime_s">Total wall runtime</option>
                    <option value="optimizer_runtime_s">Optimizer runtime</option>
                    <option value="objective_value">Objective</option>
                    <option value="evaluation_count">Evaluations</option>
                  </select>
                )}
              </div>
            }
          >
            <ResultChart
              chart={chart}
              metric={chartMetric}
              runs={runs}
              selected={selectedRun}
              groups={groups}
            />
            <div className="chart-footnote">
              {chart === 'distribution'
                ? 'Dots show completed measurements only; all unsuccessful records remain in the table below. Do not compare raw seconds across unlike models/maps.'
                : ['convergence', 'convergence_ecdf', 'lap', 'lap_ecdf'].includes(chart)
                  ? 'All completed runs without violations in this cohort; configurations remain separate. Bands use available samples at each recorded index. ECDF uses one final recorded objective or mean recorded lap duration per run. Missing records are not filled; n shows recorded / persisted runs.'
                  : `Selected run: ${selectedRun?.id ?? 'none'} - select a row below to change it.`}
            </div>
            <details className="server-plots">
              <summary>Publication plots / server-side exports</summary>
              <div className="button-row">
                {[
                  'convergence',
                  'monte_carlo_fan',
                  'ecdf',
                  'distribution',
                  'success',
                  'runtime',
                  'ablation',
                  'sensitivity',
                  'pit',
                  'wear',
                  'speed',
                  'heatmap',
                  'lap_time',
                  'cumulative_delta',
                ].map((kind) => (
                  <button
                    key={kind}
                    className={`small-button ${serverPlot === kind ? 'active' : ''}`}
                    onClick={() => setServerPlot(kind)}
                  >
                    {kind}
                  </button>
                ))}
              </div>
              {serverPlot && (
                <>
                  <div className="button-row">
                    {['svg', 'png'].map((format) => (
                      <a
                        key={format}
                        className="small-button"
                        href={api.plotUrl(
                          detail.experiment.id,
                          serverPlot,
                          format,
                          effectiveCohort,
                        )}
                        download
                      >
                        {format.toUpperCase()} <ArrowDownToLine size={12} />
                      </a>
                    ))}
                  </div>
                  <img
                    className="server-plot"
                    src={api.plotUrl(detail.experiment.id, serverPlot, 'svg', effectiveCohort)}
                    alt={`${serverPlot} plot from recorded experiment`}
                    onError={() => {
                      setError(
                        `The server could not render the ${serverPlot} plot for this dataset. Try a different plot or export the raw data.`,
                      );
                      setServerPlot('');
                    }}
                  />
                </>
              )}
            </details>
          </Panel>
          <Panel
            title="Result explorer"
            kicker="SEARCH / SORT / CUSTOM COLUMNS / SAVED VIEWS"
            action={<Table2 size={17} />}
          >
            <div className="tab-bar">
              {[
                'runs',
                'groups',
                'comparisons',
                'laps',
                'stints',
                'events',
                'generations',
                'manifest',
              ].map((value) => (
                <button
                  className={tab === value ? 'active' : ''}
                  key={value}
                  onClick={() => setTab(value)}
                >
                  {value}
                </button>
              ))}
            </div>
            {!['runs', 'groups', 'comparisons', 'manifest'].includes(tab) && (
              <div className="table-scope">
                <Field label="Record scope">
                  <select
                    value={tableScope}
                    onChange={(event) => setTableScope(event.target.value)}
                  >
                    <option value="selected">Selected run</option>
                    <option value="all">All persisted runs</option>
                  </select>
                </Field>
                <span className="muted">{selectedRun?.id ?? 'Select a run first'}</span>
              </div>
            )}
            {tab === 'manifest' ? (
              <div className="panel-content">
                <JsonDetails title="Experiment specification" value={detail.experiment.spec} open />
                {selectedRun && (
                  <>
                    <JsonDetails
                      title="Selected run manifest / resolved scenario and checksums"
                      value={selectedRun.manifest}
                      open
                    />
                    <Provenance value={selectedRun.manifest.provenance} />
                    <JsonDetails
                      title="Full selected run (without replay frames)"
                      value={{
                        ...selectedRun,
                        replay: selectedRun.replay
                          ? {
                              ...selectedRun.replay,
                              frames: `${selectedRun.replay.frames?.length ?? 0} frames (not shown)`,
                            }
                          : undefined,
                      }}
                    />
                  </>
                )}
              </div>
            ) : (
              <MetricsTable
                key={tab}
                viewId={`results-${tab}`}
                rows={rows}
                columns={tab === 'runs' ? runColumns : undefined}
                onSelect={tab === 'runs' ? (row) => void selectRun(row) : undefined}
                selectedId={selectedRun?.id}
                empty="This artifact has no records for the chosen scope; no values are generated by the browser."
              />
            )}
          </Panel>
          {selectedRun && (
            <Panel
              title="Run inspector"
              kicker="COMPLETE ARTIFACT"
              action={
                <div className="row">
                  <Status value={selectedRun.status} />
                  <span className="monospace">{selectedRun.id}</span>
                </div>
              }
            >
              <div className="run-inspector">
                <div>
                  <span className="eyebrow">STINT STRATEGY</span>
                  <div className="strategy-result">
                    {selectedRun.strategy?.length ? (
                      selectedRun.strategy.map(([compound, laps], index) => (
                        <div className={`compound-bg-${compound}`} key={index}>
                          <strong>{compound}</strong>
                          <span>{laps} laps</span>
                          {index < selectedRun.strategy.length - 1 && <ChevronRight size={12} />}
                        </div>
                      ))
                    ) : (
                      <p className="muted">No valid strategy returned.</p>
                    )}
                  </div>
                  <p className="muted small">
                    Race time is the measured / evaluated score. Objective may include invalidity
                    penalties. Optimizer runtime is separate.
                  </p>
                </div>
                <div className="run-inspector-metrics">
                  <Metric label="RACE TIME" value={formatTime(selectedRun.race_time_s)} />
                  <Metric
                    label="OBJECTIVE"
                    value={
                      finite(selectedRun.objective_value)
                        ? selectedRun.objective_value.toFixed(3)
                        : '—'
                    }
                  />
                  <Metric
                    label="TOTAL WALL TIME"
                    value={formatTime(selectedRun.runtime_s, 3)}
                    hint={`Optimizer: ${formatTime(selectedRun.optimizer_runtime_s, 3)}`}
                  />
                  <Metric
                    label="REFERENCE GAP"
                    value={
                      finite(selectedRun.optimality_gap_pct)
                        ? `${selectedRun.optimality_gap_pct.toFixed(4)}%`
                        : '—'
                    }
                    hint={selectedRun.reference_type ?? 'No exact reference'}
                  />
                </div>
              </div>
              {selectedRun.error && (
                <div className="panel-content">
                  <ErrorNotice message={selectedRun.error} />
                </div>
              )}
              {selectedRun.violations?.length > 0 && (
                <div className="notice warning">
                  Violations:{' '}
                  {selectedRun.violations
                    .map((value) => (typeof value === 'string' ? value : JSON.stringify(value)))
                    .join(' - ')}
                </div>
              )}
              {selectedRun.replay?.frames?.length ? (
                <ReplayViewer result={selectedRun.replay} />
              ) : (
                <div className="replay-unavailable">
                  <Flag size={15} />
                  <span>
                    No replay was persisted for this case. Choose a replay policy before the batch;
                    numerical records are still complete.
                  </span>
                </div>
              )}
            </Panel>
          )}
        </>
      )}
    </>
  );
}
function historyRows(run: RunResult) {
  const arrays = Object.entries(run.history ?? {}).filter(([, value]) => Array.isArray(value));
  const length = Math.max(0, ...arrays.map(([, value]) => (value as unknown[]).length));
  return Array.from({ length }, (_, index) => ({
    run_id: run.id,
    solver: run.solver,
    generation: index,
    ...Object.fromEntries(arrays.map(([key, value]) => [key, (value as unknown[])[index] ?? null])),
  }));
}
function ResultChart({
  chart,
  metric,
  runs,
  selected,
  groups,
}: {
  chart: string;
  metric: string;
  runs: RunResult[];
  selected: RunResult | null;
  groups: JsonRecord[];
}) {
  const source = chart.startsWith('lap') ? 'lap' : 'convergence';
  const showMonteCarlo = ['convergence', 'convergence_ecdf', 'lap', 'lap_ecdf'].includes(chart);
  const monteCarlo = useMemo(
    () => showMonteCarlo ? monteCarloGroups(runs, source) : [],
    [runs, source, showMonteCarlo],
  );
  if (chart === 'distribution') return <DistributionChart rows={runs} metric={metric} />;
  if (chart === 'convergence' || chart === 'lap') {
    return (
      <MonteCarloFanChart
        groups={monteCarlo}
        source={source}
        xLabel={source === 'lap' ? 'Lap' : 'Recorded generation index (0-based)'}
        yLabel={source === 'lap' ? 'Lap time / s' : 'Objective / s'}
      />
    );
  }
  if (chart === 'convergence_ecdf' || chart === 'lap_ecdf') {
    return (
      <EcdfChart
        groups={monteCarlo}
        source={source}
        xLabel={source === 'lap' ? 'Mean recorded lap time / s' : 'Final recorded objective / s'}
      />
    );
  }
  if (chart === 'success')
    return (
      <div className="success-chart">
        {groups.length ? (
          groups.map((group, index) => {
            const rate = finite(group.success_rate) ? group.success_rate : 0;
            return (
              <div key={index}>
                <span>
                  {String(group.solver)} / {String(group.pace)}
                  <small>{String(group.ablation ?? 'baseline')}</small>
                </span>
                <div>
                  <i style={{ width: `${rate * 100}%` }} />
                </div>
                <b>{(rate * 100).toFixed(0)}%</b>
                <small>
                  {String(group.successful_count)} / {String(group.requested_count)}
                </small>
              </div>
            );
          })
        ) : (
          <Empty title="No cohort summary" />
        )}
      </div>
    );
  if (!selected)
    return (
      <Empty title="Select a run">Click any run in the table to inspect its recorded series.</Empty>
    );
  if (chart === 'adaptation') {
    const series = historySeries(selected.history ?? {}).filter(
      (line) => !line.name.includes('time') && !line.name.includes('best'),
    );
    return (
      <LineChart
        series={series}
        yLabel="Recorded optimizer state"
      />
    );
  }
  if (chart === 'speed' || chart === 'wear') {
    const replay = selected.replay;
    return (
      <LineChart
        series={
          replay?.frames?.length
            ? replay.frames[0].cars.map((car, index) => ({
                name: car.name ?? car.id,
                color: car.color ?? ['#1D4ED8', '#D63A24'][index % 2],
                points: buildTelemetrySeries(
                  replay.frames,
                  car.id,
                  chart === 'speed' ? 'speed_mps' : 'wear',
                ),
              }))
            : []
        }
        xLabel="Simulation time / s"
        yLabel={chart === 'speed' ? 'Speed / m/s' : 'Tyre wear'}
      />
    );
  }
  return null;
}
export { activeJob };

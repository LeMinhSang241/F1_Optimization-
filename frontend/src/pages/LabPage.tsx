import { useEffect, useState } from 'react';
import {
  ArrowDownToLine,
  ArrowUpFromLine,
  Check,
  ChevronRight,
  History,
  Play,
  Square,
  Trash2,
} from 'lucide-react';
import { api, downloadJson, importJson } from '../api';
import { useJob, usePersisted } from '../hooks';
import {
  activeJob,
  DEFAULT_CARS,
  DEFAULT_OPTIMIZER,
  DEFAULT_SCENARIO,
  errorText,
  finite,
  formatTime,
  isRecord,
  type CarConfig,
  type Catalog,
  type JsonRecord,
  type RaceResult,
  type Setup,
  type TrackGeometry,
} from '../types';
import { ErrorNotice, Field, JsonDetails, Status } from '../components/ui';
import { ScenarioEditor, OptimizerEditor } from '../components/ScenarioEditor';
import { StrategyEditor } from '../components/StrategyEditor';
import { QuickSetupPanel } from '../components/QuickSetupPanel';
import { Drawer } from '../components/Drawer';
import { ReplayViewer } from '../replay/ReplayViewer';
import { MetricsTable } from '../components/MetricsTable';
import { parseSetup } from '../lib/setup';
import { ModelsTracksPage } from './ModelsTracksPage';
type DrawerTab = 'session' | 'garage' | 'models' | 'presets' | 'records';
export function LabPage({
  catalog,
  importedSetup,
  onConsumeImport,
}: {
  catalog: Catalog | null;
  importedSetup: Setup | null;
  onConsumeImport: () => void;
}) {
  const [setup, setSetup] = usePersisted<Setup>('apex:setup:v2', {
    scenario: DEFAULT_SCENARIO,
    cars: DEFAULT_CARS,
    optimizer: DEFAULT_OPTIMIZER,
  });
  const [presets, setPresets] = usePersisted<{ name: string; setup: Setup }[]>(
    'apex:presets:v1',
    [],
  );
  const [presetName, setPresetName] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [jobId, setJobId] = usePersisted<string | null>('apex:lab-job', null);
  const { job, error: jobError } = useJob(jobId, () => setJobId(null));
  const [result, setResult] = useState<RaceResult | null>(null);
  const [track, setTrack] = useState<TrackGeometry | null>(null);
  const [history, setHistory] = useState<JsonRecord[]>([]);
  const [inspectorTab, setInspectorTab] = useState<'setup' | 'telemetry'>('setup');
  const [drawer, setDrawer] = useState<DrawerTab | null>(null);
  const [recordsTab, setRecordsTab] = useState('classification');
  const [notice, setNotice] = useState('');
  const refresh = () =>
    api
      .labRuns()
      .then((data) => setHistory(data.runs))
      .catch((issue) => setError(errorText(issue)));
  useEffect(() => {
    void refresh();
  }, []);
  useEffect(() => {
    if (importedSetup) {
      setSetup(importedSetup);
      setResult(null);
      onConsumeImport();
    }
  }, [importedSetup, onConsumeImport, setSetup]);
  useEffect(() => {
    if (isRecord(setup.scenario.track_geometry)) {
      setTrack(setup.scenario.track_geometry as unknown as TrackGeometry);
      return;
    }
    const controller = new AbortController();
    api
      .track(setup.scenario.track_id, controller.signal)
      .then(setTrack)
      .catch((issue) => {
        if (issue.name !== 'AbortError') setTrack(null);
      });
    return () => controller.abort();
  }, [setup.scenario.track_id, setup.scenario.track_geometry]);
  useEffect(() => {
    if (job?.status === 'completed' && isRecord(job.result) && Array.isArray(job.result.frames)) {
      setResult(job.result as unknown as RaceResult);
      setInspectorTab('telemetry');
      setNotice('Simulation ready');
      void refresh();
    }
    if (job?.error) setError(job.error);
  }, [job]);
  const run = async () => {
    setError('');
    setBusy(true);
    try {
      const data = await api.runLab(
        parseSetup({ ...setup, scenario: { ...setup.scenario, model_mode: 'full_2d' } }),
      );
      setJobId(data.job_id);
      setNotice('');
      setDrawer(null);
    } catch (issue) {
      setError(errorText(issue));
    } finally {
      setBusy(false);
    }
  };
  async function loadImported(file: File) {
    try {
      setSetup(parseSetup(await importJson(file)));
      setResult(null);
      setError('');
      setNotice('Setup imported');
    } catch (issue) {
      setError(errorText(issue));
    }
  }
  async function openRun(id: string) {
    setBusy(true);
    setError('');
    try {
      setResult(await api.labRun(id));
      setInspectorTab('telemetry');
      setNotice('Archived replay - configuration is recorded');
    } catch (issue) {
      setError(errorText(issue));
    } finally {
      setBusy(false);
    }
  }
  function updateCar(id: string, patch: Partial<CarConfig>) {
    setSetup((previous) => ({
      ...previous,
      cars: previous.cars.map((car) => (car.id === id ? { ...car, ...patch } : car)),
    }));
  }
  function useSetup(next: Setup) {
    setSetup(next);
    setResult(null);
    setDrawer(null);
    setNotice('Setup applied');
  }
  const effectiveScenario = result?.configuration?.scenario ?? setup.scenario;
  const running = busy || activeJob(job);
  const progress = job?.progress ?? {};
  const progressText = Object.entries(progress)
    .filter(([, value]) => typeof value === 'string' || typeof value === 'number')
    .slice(0, 3)
    .map(
      ([key, value]) =>
        `${key.replaceAll('_', ' ')} ${typeof value === 'number' ? Number(value.toFixed(1)) : value}`,
    )
    .join(' - ');
  const cancelActive = () => {
    if (job) void api.cancel(job.id).catch((issue) => setError(errorText(issue)));
  };
  const leader = result?.leaderboard?.[0];
  const second = result?.leaderboard?.[1];
  const gapToSecond =
    leader && second && finite(leader.race_time_s) && finite(second.race_time_s)
      ? second.race_time_s - leader.race_time_s
      : null;
  const scCount = effectiveScenario.events?.filter((e) => e.kind === 'sc' || e.kind === 'vsc').length ?? 0;
  const modeLabel =
    (result?.race_mode ?? setup.scenario.race_mode) === 'arena' ? 'Arena' : 'Ghost';

  const winnerStrip =
    result && leader ? (
      <div className="result-summary-strip">
        <div className="result-summary-winner">
          <span
            className="winner-dot"
            style={{ background: leader.color ?? '#1D4ED8' }}
          />
          <span>
            P1 {leader.name ?? leader.id} · {formatTime(leader.race_time_s)}
            {gapToSecond !== null ? ` · -${gapToSecond.toFixed(2)}s vs P2` : ''} · {leader.stops}{' '}
            stop{leader.stops === 1 ? '' : 's'}
          </span>
        </div>
        <button type="button" className="text-action" onClick={() => setDrawer('records')}>
          Inspect tables →
        </button>
      </div>
    ) : undefined;

  return (
    <div className="race-workspace">
      <div className="race-toolbar">
        <div className="race-toolbar-left">
          <h1>{result?.track.name ?? track?.name ?? setup.scenario.track_id}</h1>
          <span className="toolbar-meta">
            {effectiveScenario.total_laps} Laps · {effectiveScenario.temperature_c}°C ·{' '}
            {modeLabel} · {setup.cars.length} Cars
            {scCount > 0 ? ` · SC ×${scCount}` : ''}
          </span>
        </div>
        <div className="race-toolbar-right">
          <select
            aria-label="Saved race replays"
            value={result?.id ?? ''}
            onChange={(event) => {
              if (event.target.value) void openRun(event.target.value);
            }}
          >
            <option value="">Saved replays{history.length ? ` (${history.length})` : ''}</option>
            {history.map((item) => (
              <option key={String(item.id)} value={String(item.id)}>
                {String(item.track_id ?? 'Circuit')} · {String(item.race_mode ?? 'ghost')} ·{' '}
                {String(item.created_at ?? item.id).slice(0, 16)}
              </option>
            ))}
          </select>
          <button
            type="button"
            className="ghost-button"
            aria-label="Models and maps"
            onClick={() => setDrawer('models')}
          >
            Models
          </button>
          <button
            type="button"
            className="ghost-button"
            aria-label="Setup presets"
            onClick={() => setDrawer('presets')}
          >
            Presets
          </button>
          <button
            type="button"
            className="ghost-button"
            aria-label="Recorded data"
            onClick={() => setDrawer('records')}
          >
            Records
          </button>
          <button
            type="button"
            className="ghost-button"
            aria-label="Session settings"
            onClick={() => setDrawer('session')}
          >
            Advanced
          </button>
          <span className="toolbar-divider" aria-hidden="true" />
          {running ? (
            <button
              type="button"
              className="stop-run-button"
              onClick={cancelActive}
              disabled={!activeJob(job)}
            >
              <Square size={12} />
              Cancel
            </button>
          ) : (
            <button
              type="button"
              className="primary-button"
              onClick={() => void run()}
              disabled={!catalog}
            >
              Run simulation
            </button>
          )}
        </div>
      </div>
      <ErrorNotice message={error || jobError} onClose={() => setError('')} />
      <div className="race-workbench">
        <ReplayViewer
          viewerFirst
          autoPlay
          result={result}
          track={track}
          configs={setup.cars}
          totalLaps={setup.scenario.total_laps}
          onChangeCar={updateCar}
          onOpenGarage={() => setDrawer('garage')}
          winnerStrip={winnerStrip}
          activeInspectorTab={inspectorTab}
          onInspectorTabChange={setInspectorTab}
          setupPanel={
            <QuickSetupPanel
              setup={setup}
              catalog={catalog}
              result={result}
              onChange={setSetup}
              onOpenDrawer={(tab) => setDrawer(tab)}
              onOpenTelemetry={() => setInspectorTab('telemetry')}
            />
          }
        />
      </div>
      <div className="race-status-line" role="status">
        <span className={running ? 'running-label' : ''}>
          {running ? (
            <>
              <i className="live-dot" /> {job?.status ?? 'Starting'}
              {progressText ? ` - ${progressText}` : ''}
            </>
          ) : (
            <>
              <Check size={11} />
              {notice || 'Ready - choose a saved replay or run your candidates'}
            </>
          )}
        </span>
        <div>
          <a href="/THIRD_PARTY_NOTICES.txt" target="_blank" rel="noreferrer">
            MIT notices
          </a>
        </div>
      </div>
      <Drawer
        open={drawer !== null}
        title={drawer === 'models' ? 'Models & maps' : 'Session configuration'}
        wide={drawer === 'models' || drawer === 'records'}
        onClose={() => setDrawer(null)}
      >
        <div className="drawer-tabs">
          {(['session', 'garage', 'models', 'presets', 'records'] as const).map((tab) => (
            <button
              key={tab}
              className={drawer === tab ? 'active' : ''}
              onClick={() => setDrawer(tab)}
            >
              {tab === 'session'
                ? 'Race setup'
                : tab === 'garage'
                  ? 'Candidates'
                  : tab === 'models'
                    ? 'Models & maps'
                    : tab === 'presets'
                      ? 'Presets'
                      : 'Recorded data'}
            </button>
          ))}
        </div>
        {drawer === 'session' && (
          <>
            <ScenarioEditor
              scenario={setup.scenario}
              onChange={(scenario) => setSetup({ ...setup, scenario })}
              catalog={catalog}
            />
            <OptimizerEditor
              value={setup.optimizer}
              onChange={(optimizer) => setSetup({ ...setup, optimizer })}
            />
            <div className="drawer-bottom-actions">
              <button className="secondary-button" onClick={() => setDrawer('garage')}>
                Edit {setup.cars.length} candidates
                <ChevronRight size={13} />
              </button>
              <button
                className="primary-button"
                disabled={running || !catalog}
                onClick={() => void run()}
              >
                <Play size={13} />
                Run session
              </button>
            </div>
          </>
        )}
        {drawer === 'garage' && (
          <>
            <p className="muted small">
              Choose an optimizer or write each stint. Pace, racing line and SC response are
              independent per car. Changes apply to the next run.
            </p>
            <StrategyEditor
              cars={setup.cars}
              totalLaps={setup.scenario.total_laps}
              onChange={(cars) => setSetup({ ...setup, cars })}
            />
            <button
              className="primary-button full-width drawer-run"
              disabled={running || !catalog}
              onClick={() => void run()}
            >
              <Play size={13} />
              Run {setup.cars.length} candidates
            </button>
          </>
        )}
        {drawer === 'models' && <ModelsTracksPage catalog={catalog} onUseSetup={useSetup} />}
        {drawer === 'presets' && (
          <>
            <Field label="Save current setup">
              <div className="row">
                <input
                  aria-label="Setup preset name"
                  value={presetName}
                  placeholder="Name this setup…"
                  maxLength={70}
                  onChange={(event) => setPresetName(event.target.value)}
                />
                <button
                  className="small-button"
                  disabled={!presetName.trim()}
                  onClick={() => {
                    setPresets([
                      ...presets.filter((item) => item.name !== presetName.trim()),
                      { name: presetName.trim(), setup: structuredClone(setup) },
                    ]);
                    setPresetName('');
                  }}
                >
                  Save
                </button>
              </div>
            </Field>
            {presets.map((preset, index) => (
              <div className="preset-row" key={preset.name}>
                <button onClick={() => useSetup(structuredClone(preset.setup))}>
                  {preset.name}
                  <ChevronRight size={13} />
                </button>
                <button
                  className="icon-button"
                  aria-label={`Delete preset ${preset.name}`}
                  onClick={() => setPresets(presets.filter((_, i) => i !== index))}
                >
                  <Trash2 size={12} />
                </button>
              </div>
            ))}
            <div className="button-row">
              <button
                className="small-button"
                onClick={() => downloadJson('apex-setup.json', setup)}
              >
                <ArrowDownToLine size={13} />
                Export setup
              </button>
              <label className="button small-button">
                <ArrowUpFromLine size={13} />
                Import JSON
                <input
                  type="file"
                  accept=".json,application/json"
                  hidden
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file) void loadImported(file);
                    event.target.value = '';
                  }}
                />
              </label>
            </div>
            <p className="muted small">
              Browser presets are local. Portable JSON is validated; archived run manifests remain
              immutable.
            </p>
          </>
        )}
        {drawer === 'records' &&
          (result ? (
            <>
              <div className="tab-bar">
                {['classification', 'laps', 'stints', 'events', 'manifest'].map((tab) => (
                  <button
                    key={tab}
                    className={recordsTab === tab ? 'active' : ''}
                    onClick={() => setRecordsTab(tab)}
                  >
                    {tab}
                  </button>
                ))}
                {result.id && (
                  <a
                    className="small-button"
                    href={`/api/lab/runs/${encodeURIComponent(result.id)}/export`}
                    download
                  >
                    <ArrowDownToLine size={12} />
                    JSON
                  </a>
                )}
              </div>
              {recordsTab === 'manifest' ? (
                <>
                  <JsonDetails title="Effective configuration" value={result.configuration} open />
                  <JsonDetails title="Diagnostics & scientific limits" value={result.diagnostics} />
                  <JsonDetails title="Optimization histories" value={result.optimization ?? {}} />
                </>
              ) : (
                <MetricsTable
                  viewId={`lab-${recordsTab}`}
                  rows={
                    (recordsTab === 'classification'
                      ? result.leaderboard
                      : recordsTab === 'laps'
                        ? result.lap_records
                        : recordsTab === 'stints'
                          ? result.stint_records
                          : result.events) as unknown as JsonRecord[]
                  }
                />
              )}
            </>
          ) : (
            <div className="no-records">
              <History size={25} />
              <p>No recorded session selected.</p>
              {history.map((item) => (
                <button
                  className="small-button"
                  key={String(item.id)}
                  onClick={() => void openRun(String(item.id))}
                >
                  {String(item.track_id)} <Status value={String(item.status ?? 'saved')} />
                </button>
              ))}
            </div>
          ))}
      </Drawer>
    </div>
  );
}

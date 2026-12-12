import { useEffect, useMemo, useState } from 'react';
import {
  ArrowDownToLine,
  ArrowRight,
  CheckCircle2,
  Download,
  Eye,
  Play,
  RefreshCw,
  Square,
} from 'lucide-react';
import { ApiError, api, downloadJson } from '../api';
import { useJob, usePersisted } from '../hooks';
import { activeJob, errorText, finite, isRecord, pretty, type JsonRecord } from '../types';
import {
  Empty,
  ErrorNotice,
  Field,
  JsonDetails,
  JobProgress,
  Panel,
  Status,
} from '../components/ui';
import { JsonEditor } from '../components/ScenarioEditor';
export function CampaignPanel({ onOpenResults }: { onOpenResults: (id: string) => void }) {
  const [preset, setPreset] = usePersisted<string>('apex:campaign-preset', 'smoke');
  const [presets, setPresets] = useState<{ id: string; spec: JsonRecord }[]>([]);
  const [budget, setBudget] = usePersisted<JsonRecord>('apex:campaign-budget', {});
  const [customSpec, setCustomSpec] = useState<JsonRecord | null>(null);
  const [workers, setWorkers] = usePersisted<number>('apex:campaign-workers', 2);
  const [shards, setShards] = useState(1);
  const [plan, setPlan] = useState<JsonRecord | null>(null);
  const [planSignature, setPlanSignature] = useState('');
  const [jobId, setJobId] = usePersisted<string | null>('apex:campaign-job', null);
  const { job, error: jobError } = useJob(jobId, () => setJobId(null));
  const [campaignId, setCampaignId] = usePersisted<string | null>('apex:selected-campaign', null);
  const [report, setReport] = useState<JsonRecord | null>(null);
  const [archive, setArchive] = useState<JsonRecord[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [bundle, setBundle] = useState<{
    download_url: string;
    note: string;
    submitted: false;
  } | null>(null);
  const selectedPresetBudget = useMemo(() => {
    const found = presets.find((item) => item.id === preset);
    return isRecord(found?.spec?.budget) ? found.spec.budget : null;
  }, [presets, preset]);
  const spec = useMemo(() => {
    if (customSpec) return customSpec;
    const cleanBudget: JsonRecord = {};
    for (const [k, v] of Object.entries(budget)) {
      if (finite(v) && v > 0) cleanBudget[k] = v;
    }
    return { preset, ...(Object.keys(cleanBudget).length ? { budget: cleanBudget } : {}) };
  }, [customSpec, preset, budget]);
  const signature = pretty(spec);
  const previewReady = Boolean(plan && planSignature === signature);
  const running = activeJob(job);
  const refreshArchive = () =>
    api
      .campaigns()
      .then((data) => setArchive(data.campaigns))
      .catch((issue) => setError(errorText(issue)));
  useEffect(() => {
    void api
      .campaignPresets()
      .then((data) => setPresets(data.presets))
      .catch((issue) => setError(errorText(issue)));
    void refreshArchive();
  }, []);
  useEffect(() => {
    if (!campaignId) return;
    let alive = true;
    let timer: number | undefined;
    const load = async () => {
      try {
        const value = await api.campaign(campaignId);
        if (!alive) return;
        setReport(value);
        if (['running', 'queued'].includes(String(value.status)))
          timer = window.setTimeout(load, 1700);
      } catch (issue) {
        if (!alive) return;
        if (
          issue instanceof ApiError &&
          issue.status === 404 &&
          jobId &&
          ((!job && !jobError) ||
            (job?.kind === 'campaign' && job.campaign_id === campaignId && activeJob(job)))
        ) {
          timer = window.setTimeout(load, 1700);
          return;
        }
        setError(errorText(issue));
      }
    };
    void load();
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [campaignId, jobId, job?.status, job?.kind, job?.campaign_id, jobError]);
  useEffect(() => {
    if (job && !activeJob(job)) {
      void refreshArchive();
      if (isRecord(job.result)) setReport(job.result);
    }
  }, [job]);
  const [workerWarning, setWorkerWarning] = useState('');
  const choose = (id: string) => {
    setPreset(id);
    setPlan(null);
    setBundle(null);
    setCustomSpec(null);
    setBudget({});
  };
  async function preview() {
    setBusy('preview');
    setError('');
    try {
      const next = await api.campaignPreview(spec);
      setPlan(next);
      setPlanSignature(signature);
      setBundle(null);
      const max =
        isRecord(next.budget) && finite(next.budget.max_workers)
          ? Math.min(4, next.budget.max_workers)
          : 4;
      if (workers > max) {
        setWorkers(Math.max(1, max));
        setWorkerWarning(`Worker count reduced to ${max} to match the validated campaign budget.`);
      } else setWorkerWarning('');
    } catch (issue) {
      setError(errorText(issue));
    } finally {
      setBusy('');
    }
  }
  async function start(resumeSpec: JsonRecord = spec) {
    setBusy('run');
    setError('');
    try {
      const data = await api.startCampaign(resumeSpec, workers);
      setJobId(data.job_id);
      setCampaignId(data.campaign_id);
      void refreshArchive();
    } catch (issue) {
      setError(errorText(issue));
    } finally {
      setBusy('');
    }
  }
  async function prepare() {
    setBusy('bundle');
    setError('');
    try {
      const data = await api.prepareKaggle(spec, shards);
      setBundle(data);
    } catch (issue) {
      setError(errorText(issue));
    } finally {
      setBusy('');
    }
  }
  const stages = Array.isArray(plan?.stages) ? plan.stages.filter(isRecord) : [];
  const reportStages = Array.isArray(report?.stages) ? report.stages.filter(isRecord) : [];
  const progress = isRecord(report?.progress) ? report.progress : {};
  const archivedSpec =
    isRecord(report?.plan) && isRecord(report.plan.spec)
      ? report.plan.spec
      : isRecord(report?.spec)
        ? report.spec
        : null;
  return (
    <div className="campaign-workspace">
      <div className="campaign-design">
        <Panel
          title="End-to-end campaign"
          action={<span className="campaign-bounded">BOUNDED COMPUTE</span>}
        >
          <div className="panel-content">
            <p className="campaign-description">
              Reference → tuning → ablation → sensitivity → physical validation → holdout. Each
              stage is a real, persisted experiment with fixed denominators and paired seeds.
            </p>
            <div className="campaign-presets" role="radiogroup" aria-label="Campaign presets">
              {(presets.length
                ? presets.map((item) => ({
                    id: item.id,
                    name: String(item.spec.name ?? item.id),
                    description: String(item.spec.description ?? ''),
                    budget: isRecord(item.spec.budget) ? item.spec.budget : null,
                  }))
                : [
                    {
                      id: 'smoke',
                      name: 'Smoke',
                      description: 'Check the complete pipeline before spending a larger budget.',
                      budget: null,
                    },
                    {
                      id: 'research',
                      name: 'Research',
                      description: 'Paired replicates, ablations, and held-out validation.',
                      budget: null,
                    },
                    {
                      id: 'extended',
                      name: 'Extended',
                      description: 'A larger, still bounded campaign for offline execution.',
                      budget: null,
                    },
                  ]
              ).map((item) => {
                const active = preset === item.id && !customSpec;
                return (
                  <button
                    key={item.id}
                    type="button"
                    role="radio"
                    aria-checked={active}
                    className={active ? 'active' : ''}
                    onClick={() => choose(item.id)}
                  >
                    <span className={`radio-dot ${active ? 'checked' : ''}`} aria-hidden="true" />
                    <div>
                      <strong>{item.name}</strong>
                      <small>
                        {item.description || `Inspect the ${item.id} stage plan before execution.`}
                      </small>
                    </div>
                    {item.budget && finite(item.budget.max_cases) && (
                      <span className="preset-limit-tag">
                        ≤{Number(item.budget.max_cases).toLocaleString()} cases
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
            <details className="setup-details">
              <summary>Budget overrides & complete stage specification</summary>
              <div className="field-grid">
                {[
                  { key: 'max_cases', label: 'Maximum cases' },
                  { key: 'max_evaluations', label: 'Maximum evaluations' },
                  { key: 'max_wall_time_s', label: 'Wall budget / s' },
                ].map((item) => {
                  const presetDefault = selectedPresetBudget?.[item.key];
                  return (
                    <Field
                      key={item.key}
                      label={item.label}
                      hint={
                        finite(presetDefault)
                          ? `Preset default: ${presetDefault.toLocaleString()}`
                          : undefined
                      }
                    >
                      <input
                        aria-label={`Campaign ${item.label}`}
                        type="number"
                        min="1"
                        placeholder={
                          finite(presetDefault)
                            ? `Default: ${presetDefault.toLocaleString()}`
                            : 'Preset limit'
                        }
                        value={finite(budget[item.key]) ? Number(budget[item.key]) : ''}
                        onChange={(event) => {
                          const next = { ...budget };
                          const parsed = Number(event.target.value);
                          if (event.target.value === '' || !Number.isFinite(parsed) || parsed <= 0) {
                            delete next[item.key];
                          } else {
                            next[item.key] = parsed;
                          }
                          setBudget(next);
                          setCustomSpec(null);
                          setPlan(null);
                        }}
                      />
                    </Field>
                  );
                })}
                <Field label="Workers">
                  <select
                    aria-label="Campaign workers"
                    value={workers}
                    onChange={(event) => setWorkers(Number(event.target.value))}
                  >
                    {[1, 2, 3, 4].map((value) => (
                      <option key={value}>{value}</option>
                    ))}
                  </select>
                </Field>
              </div>
              <JsonEditor
                label="Campaign specification"
                value={spec}
                onChange={(value) => {
                  setCustomSpec(value);
                  setPlan(null);
                }}
                hint="Use a preset or explicit named stages with an ExperimentSpec and a finite campaign budget."
              />
            </details>
            <div className="campaign-run-actions">
              <button
                className="secondary-button"
                disabled={Boolean(busy) || running}
                onClick={() => void preview()}
              >
                <Eye size={14} />
                {busy === 'preview' ? 'Validating stages…' : 'Preview stages & cost'}
              </button>
              <button
                className="primary-button"
                disabled={!previewReady || Boolean(busy) || running}
                onClick={() => void start()}
              >
                <Play size={13} />
                {busy === 'run' ? 'Starting…' : 'Run campaign locally'}
              </button>
            </div>
            {previewReady && (
              <p className="validated-line">
                <CheckCircle2 size={13} />
                Plan validated. {String(plan?.total_runs ?? '—')} unique cases;{' '}
                {Number(plan?.estimated_evaluations ?? 0).toLocaleString()} planned evaluations.
              </p>
            )}
            {workerWarning && <p className="muted small">{workerWarning}</p>}
            <ErrorNotice message={error} onClose={() => setError('')} />
          </div>
        </Panel>
        {plan && (
          <Panel
            title="Validated stage plan"
            action={
              <button
                className="small-button"
                onClick={() => downloadJson('apex-campaign-plan.json', plan)}
              >
                <Download size={12} />
                Plan JSON
              </button>
            }
          >
            <div className="campaign-plan-summary">
              <span>
                <small>UNIQUE CASES</small>
                <strong>{String(plan.total_runs ?? '—')}</strong>
              </span>
              <span>
                <small>EVALUATIONS</small>
                <strong>{Number(plan.estimated_evaluations ?? 0).toLocaleString()}</strong>
              </span>
              <span>
                <small>WALL LIMIT</small>
                <strong>
                  {finite(plan.max_wall_time_s)
                    ? `${Math.round(plan.max_wall_time_s / 60)} min`
                    : '—'}
                </strong>
              </span>
            </div>
            <div className="campaign-stage-list">
              {stages.map((stage, index) => (
                <div key={String(stage.id ?? index)}>
                  <span>{String(index + 1).padStart(2, '0')}</span>
                  <div>
                    <strong>{String(stage.name ?? stage.id)}</strong>
                    <small>
                      {String(stage.role ?? 'experiment')} -{' '}
                      {Array.isArray(stage.model_modes) ? stage.model_modes.join(' / ') : ''}
                    </small>
                  </div>
                  <b>{String(stage.unique_runs ?? stage.total_runs ?? '—')} cases</b>
                </div>
              ))}
            </div>
            <div className="panel-content">
              {Array.isArray(plan.warnings) &&
                plan.warnings.map((warning, index) => (
                  <div className="notice warning" key={index}>
                    {String(warning)}
                  </div>
                ))}
              <p className="muted small">
                CPU-only execution. GPU acceleration is not implemented. Sampling uncertainty and
                invalid / failed runs remain explicit; no infinite compute and no account rotation.
              </p>
              <JsonDetails
                title="Resolved source fingerprint & budget"
                value={{
                  plan_hash: plan.plan_hash,
                  source_fingerprint: plan.source_fingerprint,
                  budget: plan.budget,
                  estimated_car_steps: plan.estimated_car_steps,
                }}
              />
            </div>
          </Panel>
        )}
        <Panel title="Offline Kaggle kit" action={<ArrowDownToLine size={15} />}>
          <div className="panel-content">
            <div className="campaign-kaggle-actions">
              <Field label="Compute shards">
                <input
                  aria-label="Kaggle compute shards"
                  type="number"
                  min="1"
                  max="16"
                  value={shards}
                  onChange={(event) => setShards(Number(event.target.value))}
                />
              </Field>
              <button
                className="secondary-button"
                disabled={
                  !previewReady ||
                  Boolean(busy) ||
                  !Number.isInteger(shards) ||
                  shards < 1 ||
                  shards > 16
                }
                onClick={() => void prepare()}
              >
                <Download size={13} />
                {busy === 'bundle' ? 'Preparing bundle…' : 'Prepare downloadable kit'}
              </button>
            </div>
            {bundle && (
              <div className="prepared-bundle">
                <CheckCircle2 size={16} />
                <div>
                  <strong>Kit prepared - not submitted</strong>
                  <p>{bundle.note}</p>
                  <a className="primary-button" href={bundle.download_url} download>
                    <ArrowDownToLine size={13} />
                    Download kit ZIP
                  </a>
                </div>
              </div>
            )}
            <p className="credentials-notice">
              No credentials are requested or stored here. Revoke any keys previously exposed in
              chat and create new ones only in your own trusted environment.
            </p>
          </div>
        </Panel>
      </div>
      <div className="campaign-status">
        <JobProgress job={job} error={jobError} onError={setError} />
        {report && (
          <Panel
            title="Campaign progress"
            action={<Status value={String(report.status ?? 'saved')} />}
          >
            <div className="panel-content">
              <div className="campaign-report-counts">
                <span>
                  <b>{String(progress.finished ?? 0)}</b> /{' '}
                  {String(progress.total ?? plan?.total_runs ?? '—')} finished
                </span>
                <span>
                  {String(progress.failed ?? 0)} failed - {String(progress.invalid ?? 0)} invalid -{' '}
                  {String(progress.pending ?? 0)} pending
                </span>
              </div>
              {finite(progress.total) && progress.total > 0 && (
                <progress
                  className="campaign-progress"
                  max={progress.total}
                  value={finite(progress.finished) ? progress.finished : 0}
                />
              )}
              <div className="campaign-stage-reports">
                {reportStages.map((stage, index) => (
                  <div key={String(stage.id ?? index)}>
                    <div>
                      <strong>{String(stage.name ?? stage.id)}</strong>
                      <Status value={String(stage.status ?? 'pending')} />
                    </div>
                    {typeof stage.experiment_id === 'string' && (
                      <button
                        className="small-button"
                        onClick={() => onOpenResults(String(stage.experiment_id))}
                      >
                        Open analysis
                        <ArrowRight size={12} />
                      </button>
                    )}
                  </div>
                ))}
              </div>
              <div className="button-row">
                <button
                  className="small-button"
                  onClick={() =>
                    downloadJson(
                      `${String(report.id ?? report.campaign_id ?? 'campaign')}-report.json`,
                      report,
                    )
                  }
                >
                  <Download size={12} />
                  Report JSON
                </button>
                {running && job && (
                  <button
                    className="small-button"
                    onClick={() =>
                      void api.cancel(job.id).catch((issue) => setError(errorText(issue)))
                    }
                  >
                    <Square size={11} />
                    Cancel safely
                  </button>
                )}
                {!running &&
                  archivedSpec &&
                  typeof report.status === 'string' &&
                  !['completed', 'running', 'queued'].includes(report.status) && (
                    <button
                      className="small-button"
                      onClick={() => void start(archivedSpec)}
                      disabled={Boolean(busy)}
                    >
                      Resume same campaign
                    </button>
                  )}
              </div>
              <JsonDetails
                title="Summary, comparisons & artifacts"
                value={{
                  summary: report.summary,
                  comparisons: report.comparisons,
                  artifacts: report.artifacts,
                }}
              />
            </div>
          </Panel>
        )}
        <Panel
          title="Saved campaigns"
          action={
            <button
              className="icon-button"
              aria-label="Refresh campaigns"
              onClick={() => void refreshArchive()}
            >
              <RefreshCw size={14} />
            </button>
          }
        >
          {archive.length ? (
            <div className="campaign-archive">
              {archive.map((item, index) => (
                <button
                  key={String(item.id ?? item.campaign_id ?? index)}
                  onClick={() => {
                    setCampaignId(String(item.id ?? item.campaign_id));
                    setReport(null);
                  }}
                >
                  <div>
                    <strong>{String(item.name ?? item.id ?? item.campaign_id)}</strong>
                    <small>{String(item.created_at ?? 'Persisted locally')}</small>
                  </div>
                  <Status value={String(item.status ?? 'saved')} />
                </button>
              ))}
            </div>
          ) : (
            <Empty title="No campaigns saved">
              Preview the smoke preset to inspect a complete, bounded pipeline.
            </Empty>
          )}
        </Panel>
      </div>
    </div>
  );
}

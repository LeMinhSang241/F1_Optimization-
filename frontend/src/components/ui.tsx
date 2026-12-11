import type { ReactNode } from 'react';
import { AlertCircle, CheckCircle2, LoaderCircle, Square, X } from 'lucide-react';
import { api } from '../api';
import { activeJob, finite, formatTime, isRecord, pretty, type Job } from '../types';
export function Panel({
  title,
  kicker,
  action,
  children,
  className = '',
}: {
  title?: ReactNode;
  kicker?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`panel ${className}`}>
      {title && (
        <div className="panel-heading">
          <div>
            <h2 title={typeof kicker === 'string' ? kicker : undefined}>{title}</h2>
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}
export function Field({
  label,
  children,
  hint,
  className = '',
}: {
  label: string;
  children: ReactNode;
  hint?: string;
  className?: string;
}) {
  return (
    <label className={`field ${className}`}>
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  );
}
export function Toggle({
  label,
  checked,
  onChange,
  hint,
  disabled = false,
}: {
  label: string;
  checked: boolean;
  onChange: (value: boolean) => void;
  hint?: string;
  disabled?: boolean;
}) {
  return (
    <label className="toggle">
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        disabled={disabled}
      />
      <span className="toggle-track" />
      <span>
        {label}
        {hint && <small>{hint}</small>}
      </span>
    </label>
  );
}
export function ErrorNotice({ message, onClose }: { message: string; onClose?: () => void }) {
  if (!message) return null;
  return (
    <div className="notice error" role="alert">
      <AlertCircle size={17} />
      <span>{message}</span>
      {onClose && (
        <button className="icon-button" aria-label="Dismiss error" onClick={onClose}>
          <X size={14} />
        </button>
      )}
    </div>
  );
}
export function Empty({
  title,
  children,
  icon,
}: {
  title: string;
  children?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <div className="empty">
      {icon && <div className="empty-icon">{icon}</div>}
      <strong>{title}</strong>
      <p>{children}</p>
    </div>
  );
}
export function Status({ value }: { value: string }) {
  return (
    <span className={`status status-${value}`}>
      <i />
      {value.replaceAll('_', ' ')}
    </span>
  );
}
export function Metric({
  label,
  value,
  unit,
  hint,
}: {
  label: string;
  value: ReactNode;
  unit?: string;
  hint?: string;
}) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>
        {value} {unit && <small>{unit}</small>}
      </strong>
      {hint && <small>{hint}</small>}
    </div>
  );
}
export function JobProgress({
  job,
  error,
  onError,
}: {
  job: Job | null;
  error?: string;
  onError?: (message: string) => void;
}) {
  if (!job && !error) return null;
  const progress = job?.progress ?? {};
  const numerator =
    progress.finished ??
    progress.completed ??
    progress.completed_runs ??
    progress.current ??
    progress.time_s;
  const denominator = progress.total ?? progress.total_runs ?? progress.max_time_s;
  const fraction =
    finite(numerator) && finite(denominator) && denominator > 0
      ? Math.min(1, numerator / denominator)
      : null;
  return (
    <div className="job-progress" aria-live="polite">
      <div className="row">
        <strong>
          {job && activeJob(job) ? (
            <LoaderCircle size={15} className="spin" />
          ) : (
            <CheckCircle2 size={15} />
          )}{' '}
          {job?.kind === 'campaign'
            ? 'Campaign'
            : job?.kind === 'experiment'
              ? 'Experiment'
              : 'Simulation'}{' '}
          - {job?.status ?? 'request failed'}
        </strong>
        {job && activeJob(job) && (
          <button
            className="small-button"
            onClick={() =>
              void api.cancel(job.id).catch((issue) => onError?.(String(issue.message)))
            }
          >
            <Square size={11} />
            Cancel
          </button>
        )}
      </div>
      {fraction !== null && <progress value={fraction} max={1} />}
      <div className="progress-data">
        {Object.entries(progress)
          .slice(0, 8)
          .map(([key, value]) => (
            <span key={key}>
              {key.replaceAll('_', ' ')}{' '}
              <b>
                {typeof value === 'number'
                  ? Number(value.toFixed(2))
                  : typeof value === 'object'
                    ? JSON.stringify(value)
                    : String(value)}
              </b>
            </span>
          ))}
      </div>
      {(error || job?.error) && <ErrorNotice message={error || job?.error || ''} />}
    </div>
  );
}
export function JsonDetails({
  title = 'Configuration snapshot',
  value,
  open = false,
}: {
  title?: string;
  value: unknown;
  open?: boolean;
}) {
  return (
    <details className="json-details" open={open}>
      <summary>{title}</summary>
      <pre>{pretty(value)}</pre>
    </details>
  );
}
export function valueText(value: unknown): string {
  if (value === null || value === undefined) return '—';
  if (typeof value === 'number')
    return Number.isFinite(value) ? Number(value.toFixed(5)).toLocaleString() : 'non-finite';
  if (typeof value === 'boolean') return value ? 'yes' : 'no';
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}
export function Provenance({ value }: { value: unknown }) {
  if (!isRecord(value))
    return <p className="muted">No provenance metadata supplied by this artifact.</p>;
  return (
    <dl className="provenance">
      {Object.entries(value).map(([key, item]) => (
        <div key={key}>
          <dt>{key.replaceAll('_', ' ')}</dt>
          <dd>
            {typeof item === 'string' && /^https?:\/\//.test(item) ? (
              <a href={item} target="_blank" rel="noreferrer">
                {item}
              </a>
            ) : (
              valueText(item)
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}
export { formatTime };

import { useEffect, useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import type { Catalog, JsonRecord, ModelMode, OptimizerConfig, Scenario } from '../types';
import { isRecord, pretty } from '../types';
import { ErrorNotice, Field, Toggle } from './ui';
export function JsonEditor({
  label,
  value,
  onChange,
  hint,
}: {
  label: string;
  value: unknown;
  onChange: (value: JsonRecord) => void;
  hint?: string;
}) {
  const serialized = pretty(value);
  const [text, setText] = useState(serialized);
  const [error, setError] = useState('');
  useEffect(() => {
    setText(serialized);
    setError('');
  }, [serialized]);
  return (
    <div className="json-editor">
      <Field label={label} hint={hint}>
        <textarea
          rows={7}
          spellCheck={false}
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            setError('');
          }}
        />
      </Field>
      <div className="row">
        <button
          className="small-button"
          onClick={() => {
            try {
              const parsed = JSON.parse(text);
              if (!isRecord(parsed)) throw new Error('Use a JSON object.');
              onChange(parsed);
              setError('');
            } catch (issue) {
              setError((issue as Error).message);
            }
          }}
        >
          Apply JSON
        </button>
        <button
          className="small-button"
          onClick={() => {
            setText(pretty(value));
            setError('');
          }}
        >
          Revert editor
        </button>
      </div>
      <ErrorNotice message={error} />
    </div>
  );
}
export function ScenarioEditor({
  scenario,
  onChange,
  catalog,
  experiment = false,
}: {
  scenario: Scenario;
  onChange: (scenario: Scenario) => void;
  catalog: Catalog | null;
  experiment?: boolean;
}) {
  const update = (patch: Partial<Scenario>) => onChange({ ...scenario, ...patch });
  const rule = (key: string, value: number) =>
    update({ rules: { ...scenario.rules, [key]: value } });
  const models = catalog?.models ?? [];
  const tracks = catalog?.tracks ?? [];
  return (
    <div className="scenario-editor">
      <div className="field-grid">
        <Field label="Circuit">
          <select
            value={scenario.track_id}
            onChange={(event) => {
              const next = { ...scenario, track_id: event.target.value };
              delete next.track_geometry;
              onChange(next);
            }}
            disabled={!tracks.length}
          >
            {!tracks.length && <option value={scenario.track_id}>{scenario.track_id}</option>}
            {tracks.map((track) => (
              <option key={track.id} value={track.id}>
                {track.name}
              </option>
            ))}
            {scenario.track_geometry !== undefined && (
              <option value="custom_preview">Imported sandbox</option>
            )}
          </select>
        </Field>
        <Field label="Model profile" hint="Map geometry and model coefficients are independent.">
          <select
            value={scenario.model_profile}
            onChange={(event) => {
              const next = { ...scenario, model_profile: event.target.value };
              delete next.model_overrides;
              onChange(next);
            }}
          >
            {!models.length && (
              <option value={scenario.model_profile}>{scenario.model_profile}</option>
            )}
            {models.map((model) => (
              <option key={model.id} value={model.id}>
                {model.id.replaceAll('_', ' ')}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Race length / laps">
          <input
            type="number"
            min="2"
            max="100"
            value={scenario.total_laps}
            onChange={(event) => update({ total_laps: Number(event.target.value) })}
          />
        </Field>
        <Field label="Track temperature / °C">
          <input
            type="number"
            min="0"
            max="80"
            value={scenario.temperature_c}
            onChange={(event) => update({ temperature_c: Number(event.target.value) })}
          />
        </Field>
        {experiment && (
          <Field label="Evaluation model">
            <select
              value={scenario.model_mode}
              onChange={(event) =>
                update({ model_mode: event.target.value as ModelMode, pit_loss_s: null })
              }
            >
              <option value="analytical">Analytical reference</option>
              <option value="track_based">Track-based speed profile</option>
              <option value="full_2d">Full planar simulation</option>
            </select>
          </Field>
        )}
        <Field label="Environment seed">
          <input
            type="number"
            min="0"
            max="2147483647"
            value={scenario.environment_seed}
            onChange={(event) => update({ environment_seed: Number(event.target.value) })}
          />
        </Field>
        <Field
          label={scenario.model_mode === 'full_2d' ? 'Pit service hold / s' : 'Fixed pit loss / s'}
          hint={
            scenario.model_mode === 'full_2d'
              ? 'Blank = 2.5 s service. Lane entry/traversal/exit adds physical time.'
              : 'Blank = selected profile; includes total fixed pit loss.'
          }
        >
          <input
            type="number"
            min="0"
            max="600"
            step="0.1"
            placeholder="Default"
            value={
              (scenario.model_mode === 'full_2d'
                ? (scenario.pit_service_s ?? scenario.pit_loss_s)
                : scenario.pit_loss_s) ?? ''
            }
            onChange={(event) =>
              update(
                scenario.model_mode === 'full_2d'
                  ? {
                      pit_service_s: event.target.value === '' ? null : Number(event.target.value),
                      pit_loss_s: null,
                    }
                  : { pit_loss_s: event.target.value === '' ? null : Number(event.target.value) },
              )
            }
          />
        </Field>
      </div>
      {!experiment && (
        <div className="race-mode-switch" role="group" aria-label="Race mode">
          <button
            className={scenario.race_mode === 'ghost' ? 'active' : ''}
            onClick={() => update({ race_mode: 'ghost', collisions: false, off_track: false })}
          >
            <strong>Ghost Lab</strong>
            <span>Independent candidates - clean comparison</span>
          </button>
          <button
            className={scenario.race_mode === 'arena' ? 'active' : ''}
            onClick={() => update({ race_mode: 'arena' })}
          >
            <strong>Race Arena</strong>
            <span>Shared track - roster-dependent interactions</span>
          </button>
        </div>
      )}
      <details className="setup-details">
        <summary>Rules & race interactions</summary>
        <div className="field-grid">
          <Field label="Minimum stops">
            <input
              type="number"
              min="0"
              max="7"
              value={scenario.rules.min_stops}
              onChange={(event) => rule('min_stops', Number(event.target.value))}
            />
          </Field>
          <Field label="Maximum stops">
            <input
              type="number"
              min="0"
              max="7"
              value={scenario.rules.max_stops}
              onChange={(event) => rule('max_stops', Number(event.target.value))}
            />
          </Field>
          <Field label="Minimum stint / laps">
            <input
              type="number"
              min="1"
              max="100"
              value={scenario.rules.min_stint_length}
              onChange={(event) => rule('min_stint_length', Number(event.target.value))}
            />
          </Field>
          <Field label="Distinct compounds">
            <input
              type="number"
              min="1"
              max="3"
              value={scenario.rules.min_compounds}
              onChange={(event) => rule('min_compounds', Number(event.target.value))}
            />
          </Field>
        </div>
        <div className="toggle-stack">
          <Toggle
            label="Dirty air"
            hint="Only affects Arena interactions"
            checked={scenario.dirty_air}
            onChange={(dirty_air) => update({ dirty_air })}
          />
          <Toggle
            label="Contact / collision model"
            hint="Experimental; disabled for fair benchmarks"
            checked={scenario.collisions}
            disabled={scenario.race_mode === 'ghost'}
            onChange={(collisions) => update({ collisions })}
          />
          <Toggle
            label="Off-track failures"
            checked={scenario.off_track}
            disabled={scenario.race_mode === 'ghost'}
            onChange={(off_track) => update({ off_track })}
          />
          <Toggle
            label="Seeded random safety car"
            checked={scenario.random_sc}
            onChange={(random_sc) => update({ random_sc })}
          />
        </div>
      </details>
      <details className="setup-details">
        <summary>
          SC, VSC & temperature schedule <span>{scenario.events.length} events</span>
        </summary>
        <p className="muted small">
          Schedule uses simulation seconds and the same environment seed for every candidate.
        </p>
        {scenario.events.map((event, index) => (
          <div className="event-editor" key={index}>
            <select
              aria-label={`Event ${index + 1} kind`}
              value={event.kind}
              onChange={(change) =>
                update({
                  events: scenario.events.map((item, i) =>
                    i === index ? { ...item, kind: change.target.value } : item,
                  ),
                })
              }
            >
              <option value="sc">Safety car</option>
              <option value="vsc">Virtual SC</option>
              <option value="temperature">Temperature</option>
            </select>
            <Field label="Start / s">
              <input
                type="number"
                min="0"
                value={event.start_s ?? 0}
                onChange={(change) =>
                  update({
                    events: scenario.events.map((item, i) =>
                      i === index ? { ...item, start_s: Number(change.target.value) } : item,
                    ),
                  })
                }
              />
            </Field>
            <Field label="Duration / s">
              <input
                type="number"
                min="0"
                value={event.duration_s ?? 30}
                onChange={(change) =>
                  update({
                    events: scenario.events.map((item, i) =>
                      i === index ? { ...item, duration_s: Number(change.target.value) } : item,
                    ),
                  })
                }
              />
            </Field>
            {event.kind === 'temperature' && (
              <Field label="°C">
                <input
                  type="number"
                  min="0"
                  max="80"
                  value={event.temperature_c ?? 30}
                  onChange={(change) =>
                    update({
                      events: scenario.events.map((item, i) =>
                        i === index
                          ? { ...item, temperature_c: Number(change.target.value) }
                          : item,
                      ),
                    })
                  }
                />
              </Field>
            )}
            <button
              className="icon-button"
              aria-label={`Remove event ${index + 1}`}
              onClick={() => update({ events: scenario.events.filter((_, i) => i !== index) })}
            >
              <Trash2 size={13} />
            </button>
          </div>
        ))}
        <button
          className="small-button"
          onClick={() =>
            update({ events: [...scenario.events, { kind: 'sc', start_s: 120, duration_s: 30 }] })
          }
        >
          <Plus size={12} />
          Add event
        </button>
      </details>
      <details className="setup-details">
        <summary>
          Dynamics, vehicle & model overrides{' '}
          {scenario.model_overrides && <span className="warning-text">custom</span>}
        </summary>
        <div className="field-grid">
          <Field label="Physics timestep / s">
            <input
              type="number"
              min="0.01"
              max="0.1"
              step="0.01"
              value={scenario.timestep_s}
              onChange={(event) => update({ timestep_s: Number(event.target.value) })}
            />
          </Field>
          <Field label="Replay sample / s">
            <input
              type="number"
              min="0.1"
              max="5"
              step="0.1"
              value={scenario.sample_interval_s}
              onChange={(event) => update({ sample_interval_s: Number(event.target.value) })}
            />
          </Field>
          <Field label="Simulation time cap / s">
            <input
              type="number"
              min="1"
              placeholder="Automatic"
              value={scenario.max_time_s ?? ''}
              onChange={(event) =>
                update({
                  max_time_s: event.target.value === '' ? null : Number(event.target.value),
                })
              }
            />
          </Field>
        </div>
        <JsonEditor
          label="Vehicle parameter overrides"
          value={scenario.vehicle}
          onChange={(vehicle) => update({ vehicle })}
          hint="SI units; server validates recognized parameters."
        />
        <JsonEditor
          label="Model coefficient overrides"
          value={scenario.model_overrides ?? {}}
          onChange={(model_overrides) => update({ model_overrides })}
          hint="compounds.{Soft,Medium,Hard}.{t_base,d1,d2,l_max}, alpha_fuel, gamma_track, t_ref. Time coefficients apply to analytical evaluation, not physical μ; l_max affects physical tyre life. These are not calibrated grip parameters."
        />
      </details>
    </div>
  );
}
export function OptimizerEditor({
  value,
  onChange,
}: {
  value: OptimizerConfig;
  onChange: (value: OptimizerConfig) => void;
}) {
  return (
    <details className="setup-details">
      <summary>Optimizer budget & ablations</summary>
      <div className="field-grid">
        <Field label="Population">
          <input
            type="number"
            min="4"
            max="500"
            value={value.population}
            onChange={(event) => onChange({ ...value, population: Number(event.target.value) })}
          />
        </Field>
        <Field label="Generations">
          <input
            type="number"
            min="1"
            max="1000"
            value={value.generations}
            onChange={(event) => onChange({ ...value, generations: Number(event.target.value) })}
          />
        </Field>
        <Field label="Evaluation budget">
          <input
            type="number"
            min="1"
            placeholder="Population × generations"
            value={value.evaluation_budget ?? ''}
            onChange={(event) =>
              onChange({
                ...value,
                evaluation_budget: event.target.value === '' ? null : Number(event.target.value),
              })
            }
          />
        </Field>
      </div>
      <div className="toggle-stack">
        {(['adaptive', 'chaos', 'split_merge', 'physics_repair'] as const).map((key) => (
          <Toggle
            key={key}
            label={
              {
                adaptive: 'Adaptive crossover / mutation',
                chaos: 'Chaos perturbation',
                split_merge: 'Structural split / merge',
                physics_repair: 'Physics-aware repair',
              }[key]
            }
            checked={value[key]}
            onChange={(checked) => onChange({ ...value, [key]: checked })}
          />
        ))}
      </div>
    </details>
  );
}

import { AlertTriangle, Plus, X } from 'lucide-react';
import {
  DEFAULT_CARS,
  DEFAULT_OPTIMIZER,
  DEFAULT_SCENARIO,
  finite,
  type CarConfig,
  type Catalog,
  type RaceResult,
  type Setup,
  type Strategy,
} from '../types';
import { Field } from './ui';

type DrawerTab = 'session' | 'garage' | 'models' | 'presets' | 'records';

const CAR_COLORS = ['#1D4ED8', '#D97706', '#0F766E', '#6D28D9', '#D63A24', '#334155'];
const LAP_PRESETS = [5, 15, 30, 53];

interface QuickTemplate {
  id: string;
  label: string;
  matches: (setup: Setup) => boolean;
  build: () => Setup;
}

const TEMPLATES: QuickTemplate[] = [
  {
    id: 'monza-5l',
    label: 'Monza 5L',
    matches: (s) =>
      s.scenario.track_id === 'monza' &&
      s.scenario.total_laps === 5 &&
      s.scenario.race_mode === 'ghost' &&
      s.scenario.events.length === 0,
    build: () => ({
      scenario: {
        ...structuredClone(DEFAULT_SCENARIO),
        track_id: 'monza',
        total_laps: 5,
        temperature_c: 30,
        race_mode: 'ghost',
        dirty_air: true,
        collisions: false,
        events: [],
      },
      cars: structuredClone(DEFAULT_CARS),
      optimizer: { ...DEFAULT_OPTIMIZER },
    }),
  },
  {
    id: 'monza-30l',
    label: 'Monza 30L',
    matches: (s) =>
      s.scenario.track_id === 'monza' &&
      s.scenario.total_laps === 30 &&
      s.scenario.race_mode === 'ghost' &&
      s.scenario.events.length === 0,
    build: () => ({
      scenario: {
        ...structuredClone(DEFAULT_SCENARIO),
        track_id: 'monza',
        total_laps: 30,
        temperature_c: 32,
        race_mode: 'ghost',
        dirty_air: true,
        collisions: false,
        events: [],
      },
      cars: structuredClone(DEFAULT_CARS),
      optimizer: { ...DEFAULT_OPTIMIZER },
    }),
  },
  {
    id: 'sc-test',
    label: 'Safety Car',
    matches: (s) =>
      s.scenario.track_id === 'monza' &&
      s.scenario.total_laps === 15 &&
      s.scenario.events.some((e) => e.kind === 'sc'),
    build: () => ({
      scenario: {
        ...structuredClone(DEFAULT_SCENARIO),
        track_id: 'monza',
        total_laps: 15,
        temperature_c: 30,
        race_mode: 'ghost',
        dirty_air: true,
        collisions: false,
        events: [{ kind: 'sc', start_s: 420, duration_s: 120 }],
      },
      cars: [
        {
          id: 'daga-replan',
          name: 'DAGA / replan',
          color: '#1D4ED8',
          solver: 'daga',
          pace: 'balanced',
          racing_line: 'balanced',
          replan: true,
          optimizer_seed: 42,
        },
        {
          id: 'sga-fixed',
          name: 'SGA / fixed',
          color: '#D97706',
          solver: 'sga',
          pace: 'push',
          racing_line: 'late_apex',
          replan: false,
          optimizer_seed: 42,
        },
        {
          id: 'greedy-fixed',
          name: 'Greedy / fixed',
          color: '#0F766E',
          solver: 'greedy',
          pace: 'save',
          racing_line: 'center',
          replan: false,
          optimizer_seed: 42,
        },
      ],
      optimizer: { ...DEFAULT_OPTIMIZER },
    }),
  },
  {
    id: 'arena-duel',
    label: 'Arena',
    matches: (s) => s.scenario.race_mode === 'arena',
    build: () => ({
      scenario: {
        ...structuredClone(DEFAULT_SCENARIO),
        track_id: 'monza',
        total_laps: 10,
        temperature_c: 30,
        race_mode: 'arena',
        dirty_air: true,
        collisions: true,
        events: [],
      },
      cars: structuredClone(DEFAULT_CARS),
      optimizer: { ...DEFAULT_OPTIMIZER },
    }),
  },
];

function fitStrategyToLaps(strategy: Strategy, totalLaps: number): Strategy {
  if (!strategy.length) {
    const first = Math.max(1, Math.floor(totalLaps * 0.4));
    return [
      ['Soft', first],
      ['Medium', Math.max(1, totalLaps - first)],
    ];
  }
  const cloned = strategy.map(
    ([c, l]) => [c, Math.max(1, Math.round(l))] as [Strategy[number][0], number],
  );
  const sumExceptLast = cloned.slice(0, -1).reduce((acc, [, laps]) => acc + laps, 0);
  if (totalLaps - sumExceptLast >= 1) {
    cloned[cloned.length - 1][1] = totalLaps - sumExceptLast;
    return cloned;
  }
  const first = Math.max(1, Math.floor(totalLaps * 0.4));
  return [
    [cloned[0][0], first],
    [
      cloned[cloned.length - 1][0] === cloned[0][0] ? 'Medium' : cloned[cloned.length - 1][0],
      Math.max(1, totalLaps - first),
    ],
  ];
}

export function QuickSetupPanel({
  setup,
  catalog,
  result,
  onChange,
  onOpenDrawer,
  onOpenTelemetry,
}: {
  setup: Setup;
  catalog: Catalog | null;
  result: RaceResult | null;
  onChange: (next: Setup) => void;
  onOpenDrawer: (tab: DrawerTab) => void;
  onOpenTelemetry?: () => void;
}) {
  const { scenario, cars } = setup;
  const tracks = catalog?.tracks ?? [];
  const hasScEvent = scenario.events.some((event) => event.kind === 'sc');

  const updateScenario = (patch: Partial<Setup['scenario']>) =>
    onChange({ ...setup, scenario: { ...scenario, ...patch } });

  const updateCar = (index: number, patch: Partial<CarConfig>) =>
    onChange({
      ...setup,
      cars: cars.map((car, i) => (i === index ? { ...car, ...patch } : car)),
    });

  const addCar = () => {
    if (cars.length >= 12) return;
    const nextIdx = cars.length + 1;
    onChange({
      ...setup,
      cars: [
        ...cars,
        {
          id: `car-${Date.now()}`,
          name: `Car ${nextIdx} / DAGA`,
          color: CAR_COLORS[cars.length % CAR_COLORS.length],
          solver: 'daga',
          pace: 'balanced',
          racing_line: 'balanced',
          replan: false,
          optimizer_seed: 42 + nextIdx,
        },
      ],
    });
  };

  const toggleSafetyCar = (enabled: boolean) => {
    const others = scenario.events.filter((event) => event.kind !== 'sc');
    if (enabled) {
      const start = Math.max(60, Math.round(scenario.total_laps * 35));
      updateScenario({ events: [...others, { kind: 'sc', start_s: start, duration_s: 120 }] });
    } else {
      updateScenario({ events: others });
    }
  };

  const leader = result?.leaderboard?.[0];
  const leaderStrategy = Array.isArray(leader?.strategy)
    ? (leader.strategy as [string, number][])
    : null;
  const leaderLaps = leaderStrategy?.reduce((sum, [, l]) => sum + l, 0) ?? 0;

  return (
    <div className="setup-inspector">
      <div className="setup-inspector-sections">
        <div className="setup-block">
          <div className="setup-block-head">
            <span>Quick presets</span>
          </div>
          <div className="preset-segmented" role="group" aria-label="Quick scenarios">
            {TEMPLATES.map((template) => (
              <button
                key={template.id}
                type="button"
                className={template.matches(setup) ? 'active' : ''}
                onClick={() => onChange(template.build())}
              >
                {template.label}
              </button>
            ))}
          </div>
        </div>

        <div className="setup-block">
          <div className="setup-block-head">
            <span>Circuit &amp; conditions</span>
          </div>

          <Field label="Circuit">
            <select
              aria-label="Quick setup circuit"
              value={scenario.track_id}
              disabled={!tracks.length}
              onChange={(event) => {
                const next = { ...scenario, track_id: event.target.value };
                delete next.track_geometry;
                onChange({ ...setup, scenario: next });
              }}
            >
              {!tracks.length && <option value={scenario.track_id}>{scenario.track_id}</option>}
              {tracks.map((track) => (
                <option key={track.id} value={track.id}>
                  {track.name}
                  {track.length_m ? ` · ${(track.length_m / 1000).toFixed(2)} km` : ''}
                </option>
              ))}
            </select>
          </Field>

          <div className="quick-two-col">
            <div className="field">
              <div className="laps-label-row">
                <span>Laps</span>
                <span className="lap-quick-links">
                  {LAP_PRESETS.map((laps, idx) => (
                    <span key={laps}>
                      {idx > 0 && ' · '}
                      <button
                        type="button"
                        className={scenario.total_laps === laps ? 'active' : ''}
                        onClick={() => updateScenario({ total_laps: laps })}
                      >
                        {laps}
                      </button>
                    </span>
                  ))}
                </span>
              </div>
              <input
                aria-label="Quick setup total laps"
                type="number"
                min={2}
                max={100}
                value={scenario.total_laps}
                onChange={(event) => {
                  const val = Math.max(
                    2,
                    Math.min(100, Math.round(Number(event.target.value) || 2)),
                  );
                  updateScenario({ total_laps: val });
                }}
              />
            </div>

            <Field label="Track Temp °C">
              <input
                aria-label="Quick setup track temperature"
                type="number"
                min={0}
                max={80}
                value={scenario.temperature_c}
                onChange={(event) => {
                  const val = Math.max(0, Math.min(80, Number(event.target.value) || 0));
                  updateScenario({ temperature_c: val });
                }}
              />
            </Field>
          </div>

          <div className="quick-mode-row">
            <div className="quick-mode-group">
              <span>Mode</span>
              <div className="mode-toggle" role="group" aria-label="Race mode">
                <button
                  type="button"
                  className={scenario.race_mode === 'ghost' ? 'active' : ''}
                  onClick={() => updateScenario({ race_mode: 'ghost', collisions: false })}
                >
                  Ghost
                </button>
                <button
                  type="button"
                  className={scenario.race_mode === 'arena' ? 'active' : ''}
                  onClick={() =>
                    updateScenario({ race_mode: 'arena', dirty_air: true, collisions: true })
                  }
                >
                  Arena
                </button>
              </div>
            </div>

            <label className="sc-switch-label">
              <span>Safety Car</span>
              <button
                type="button"
                role="switch"
                aria-checked={hasScEvent}
                className={`hairline-switch ${hasScEvent ? 'checked' : ''}`}
                onClick={() => toggleSafetyCar(!hasScEvent)}
              >
                <span />
              </button>
            </label>
          </div>
        </div>

        <div className="setup-block setup-candidates-block">
          <div className="setup-block-head setup-candidates-head">
            <span>Candidates ({cars.length}/12)</span>
            <div className="setup-head-actions">
              <button
                type="button"
                className="text-action"
                onClick={() => onOpenDrawer('garage')}
              >
                Garage
              </button>
              <button
                type="button"
                className="text-action"
                disabled={cars.length >= 12}
                onClick={addCar}
              >
                <Plus size={13} />
                Add
              </button>
            </div>
          </div>

          <div className="candidate-rows">
            {cars.map((car, index) => {
              const stintSum = car.strategy?.reduce((acc, [, laps]) => acc + laps, 0);
              const mismatch = stintSum !== undefined && stintSum !== scenario.total_laps;
              return (
                <div className="candidate-row-wrap" key={car.id}>
                  <div className="candidate-row">
                    <label
                      className="candidate-color-bar"
                      style={{ background: car.color }}
                      title="Change car color"
                    >
                      <input
                        type="color"
                        aria-label={`${car.name} color`}
                        value={car.color}
                        onChange={(event) => updateCar(index, { color: event.target.value })}
                      />
                    </label>
                    <input
                      className="candidate-name-input"
                      aria-label={`Car ${index + 1} name`}
                      value={car.name}
                      maxLength={80}
                      onChange={(event) => updateCar(index, { name: event.target.value })}
                    />
                    <div className="candidate-selects">
                      <select
                        aria-label={`${car.name} solver`}
                        value={car.strategy ? 'manual' : (car.solver ?? 'daga')}
                        onChange={(event) => {
                          if (event.target.value === 'manual') {
                            const first = Math.max(1, Math.floor(scenario.total_laps * 0.4));
                            updateCar(index, {
                              strategy: [
                                ['Soft', first],
                                ['Medium', Math.max(1, scenario.total_laps - first)],
                              ],
                            });
                          } else {
                            const nextCar = {
                              ...car,
                              solver: event.target.value as CarConfig['solver'],
                            };
                            delete nextCar.strategy;
                            onChange({
                              ...setup,
                              cars: cars.map((entry, i) => (i === index ? nextCar : entry)),
                            });
                          }
                        }}
                      >
                        <option value="daga">DAGA</option>
                        <option value="sga">SGA</option>
                        <option value="greedy">Greedy</option>
                        <option value="manual">Manual</option>
                      </select>
                      <select
                        aria-label={`${car.name} pace`}
                        value={car.pace}
                        onChange={(event) =>
                          updateCar(index, { pace: event.target.value as CarConfig['pace'] })
                        }
                      >
                        <option value="balanced">Balanced</option>
                        <option value="push">Push</option>
                        <option value="save">Save</option>
                      </select>
                      {cars.length > 1 && (
                        <button
                          type="button"
                          className="row-remove-btn"
                          aria-label={`Remove ${car.name}`}
                          onClick={() =>
                            onChange({ ...setup, cars: cars.filter((_, i) => i !== index) })
                          }
                        >
                          <X size={12} />
                        </button>
                      )}
                    </div>
                  </div>
                  {mismatch && car.strategy && (
                    <div className="candidate-warning">
                      <AlertTriangle size={12} />
                      <span>
                        Stints {stintSum}L ≠ {scenario.total_laps}L
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          updateCar(index, {
                            strategy: fitStrategyToLaps(car.strategy!, scenario.total_laps),
                          })
                        }
                      >
                        Fit laps
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {result && result.leaderboard?.length > 0 && (
        <div className="setup-timing-preview">
          <div className="setup-timing-head">
            <span>Recorded classification</span>
            {onOpenTelemetry && (
              <button type="button" className="text-action" onClick={onOpenTelemetry}>
                Full telemetry →
              </button>
            )}
          </div>
          <div className="setup-timing-rows">
            {result.leaderboard.slice(0, 4).map((entry, idx) => {
              const p1 = result.leaderboard[0];
              const gap =
                idx === 0 || !finite(entry.race_time_s) || !finite(p1?.race_time_s)
                  ? null
                  : entry.race_time_s - p1.race_time_s;
              const comp = String(entry.compound ?? 'Medium');
              return (
                <div className="setup-timing-row" key={entry.id}>
                  <div>
                    <span className="timing-rank">{String(idx + 1).padStart(2, '0')}</span>
                    <span className={`tyre-dot tyre-${comp}`} />
                    <span className="tyre-code">{comp[0]}</span>
                    <span className="timing-name">{entry.name ?? entry.id}</span>
                  </div>
                  <span className="timing-gap">
                    {idx === 0
                      ? 'LEADER'
                      : gap !== null
                        ? `+${gap.toFixed(2)}s`
                        : entry.status.toUpperCase()}
                  </span>
                </div>
              );
            })}
          </div>
          {leaderStrategy && leaderLaps > 0 && (
            <div className="setup-stint-preview">
              <div>
                <span>{leader?.name ?? 'Leader'} stint plan</span>
                <span className="monospace">
                  {leaderStrategy.map(([c, l]) => `${c[0]} ${l}L`).join(' | ')}
                </span>
              </div>
              <div className="proportional-stint-bar">
                {leaderStrategy.map(([c, l], i) => (
                  <span
                    key={i}
                    className={`tyre-bar-${c}`}
                    style={{ width: `${(l / leaderLaps) * 100}%` }}
                    title={`${c}: ${l} laps`}
                  />
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

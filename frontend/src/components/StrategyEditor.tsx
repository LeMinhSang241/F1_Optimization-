import { Copy, Plus, Trash2 } from 'lucide-react';
import { Field, Toggle } from './ui';
import type { CarConfig, Compound, Strategy } from '../types';
const colors = ['#1D4ED8', '#D97706', '#0F766E', '#6D28D9', '#D63A24', '#334155'];
export function StrategyEditor({
  cars,
  totalLaps,
  onChange,
}: {
  cars: CarConfig[];
  totalLaps: number;
  onChange: (cars: CarConfig[]) => void;
}) {
  const update = (index: number, patch: Partial<CarConfig>) =>
    onChange(cars.map((car, i) => (i === index ? { ...car, ...patch } : car)));
  const setStints = (index: number, stints: Strategy) => update(index, { strategy: stints });
  return (
    <div className="strategy-editor">
      {cars.map((car, index) => {
        const stints = car.strategy;
        const sum = stints?.reduce((value, stint) => value + stint[1], 0) ?? 0;
        return (
          <div
            className="car-card"
            key={car.id}
            style={{ '--car-color': car.color } as React.CSSProperties}
          >
            <div className="car-card-title">
              <input
                className="color-input"
                type="color"
                aria-label={`Car ${index + 1} color`}
                value={car.color}
                onChange={(event) => update(index, { color: event.target.value })}
              />
              <input
                aria-label={`Car ${index + 1} name`}
                value={car.name}
                maxLength={100}
                onChange={(event) => update(index, { name: event.target.value })}
              />
              <button
                className="icon-button"
                title="Duplicate car"
                aria-label={`Duplicate ${car.name}`}
                disabled={cars.length >= 12}
                onClick={() =>
                  onChange([
                    ...cars,
                    {
                      ...structuredClone(car),
                      id: `car-${Date.now()}`,
                      name: `${car.name} copy`,
                      color: colors[cars.length % colors.length],
                    },
                  ])
                }
              >
                <Copy size={13} />
              </button>
              <button
                className="icon-button"
                aria-label={`Remove ${car.name}`}
                disabled={cars.length <= 1}
                onClick={() => onChange(cars.filter((_, i) => i !== index))}
              >
                <Trash2 size={13} />
              </button>
            </div>
            <div className="car-fields">
              <Field label="Strategy source">
                <select
                  value={stints ? 'manual' : (car.solver ?? 'daga')}
                  onChange={(event) => {
                    if (event.target.value === 'manual')
                      update(index, {
                        strategy: [
                          ['Soft', Math.max(1, Math.floor(totalLaps * 0.4))],
                          [
                            'Medium',
                            Math.max(1, totalLaps - Math.max(1, Math.floor(totalLaps * 0.4))),
                          ],
                        ],
                      });
                    else {
                      const next = { ...car, solver: event.target.value as CarConfig['solver'] };
                      delete next.strategy;
                      onChange(cars.map((entry, i) => (i === index ? next : entry)));
                    }
                  }}
                >
                  <option value="daga">DAGA - adaptive GA</option>
                  <option value="sga">SGA - fixed-rate GA</option>
                  <option value="greedy">Greedy heuristic</option>
                  <option value="manual">Manual stint plan</option>
                </select>
              </Field>
              <Field label="Pace">
                <select
                  value={car.pace}
                  onChange={(event) =>
                    update(index, { pace: event.target.value as CarConfig['pace'] })
                  }
                >
                  <option value="balanced">Balanced</option>
                  <option value="push">Push</option>
                  <option value="save">Save tyres</option>
                </select>
              </Field>
              <Field label="Racing line">
                <select
                  value={car.racing_line}
                  onChange={(event) =>
                    update(index, { racing_line: event.target.value as CarConfig['racing_line'] })
                  }
                >
                  <option value="center">Centerline</option>
                  <option value="balanced">Balanced</option>
                  <option value="late_apex">Late apex</option>
                </select>
              </Field>
            </div>
            {stints && (
              <div className="stint-editor">
                <div className="stint-bar">
                  {stints.map(([compound, laps], i) => (
                    <span
                      key={i}
                      className={`stint-segment compound-bg-${compound}`}
                      style={{ flex: laps }}
                    >
                      {compound[0]} - {laps}L
                    </span>
                  ))}
                </div>
                {stints.map(([compound, laps], i) => (
                  <div className="stint-row" key={i}>
                    <span className="muted">{String(i + 1).padStart(2, '0')}</span>
                    <select
                      aria-label={`Car ${index + 1} stint ${i + 1} compound`}
                      value={compound}
                      onChange={(event) =>
                        setStints(
                          index,
                          stints.map((stint, j) =>
                            j === i ? [event.target.value as Compound, stint[1]] : stint,
                          ),
                        )
                      }
                    >
                      {['Soft', 'Medium', 'Hard'].map((value) => (
                        <option key={value}>{value}</option>
                      ))}
                    </select>
                    <input
                      aria-label={`Car ${index + 1} stint ${i + 1} laps`}
                      type="number"
                      min="1"
                      max="100"
                      value={laps}
                      onChange={(event) =>
                        setStints(
                          index,
                          stints.map((stint, j) =>
                            j === i ? [stint[0], Number(event.target.value)] : stint,
                          ),
                        )
                      }
                    />
                    <span className="muted">laps</span>
                    <button
                      className="icon-button"
                      aria-label={`Remove stint ${i + 1} from car ${index + 1}`}
                      disabled={stints.length <= 1}
                      onClick={() =>
                        setStints(
                          index,
                          stints.filter((_, j) => j !== i),
                        )
                      }
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                ))}
                <div className="row">
                  <button
                    className="small-button"
                    disabled={stints.length >= 8}
                    onClick={() =>
                      setStints(index, [...stints, ['Hard', Math.max(1, totalLaps - sum)]])
                    }
                  >
                    <Plus size={12} />
                    Add stint
                  </button>
                  <span className={sum === totalLaps ? 'valid-text' : 'warning-text'}>
                    {sum} / {totalLaps} laps {sum !== totalLaps ? '- must match' : ''}
                  </span>
                </div>
              </div>
            )}
            <details className="car-advanced">
              <summary>Seed & event response</summary>
              <div className="car-fields">
                <Field label="Optimizer seed">
                  <input
                    type="number"
                    min="0"
                    max="2147483647"
                    value={car.optimizer_seed}
                    onChange={(event) =>
                      update(index, { optimizer_seed: Number(event.target.value) })
                    }
                  />
                </Field>
                <Toggle
                  label="Replan on SC / VSC"
                  hint="Suffix only; completed history is retained"
                  checked={car.replan}
                  onChange={(replan) => update(index, { replan })}
                />
              </div>
            </details>
          </div>
        );
      })}
      <button
        className="add-car"
        disabled={cars.length >= 12}
        onClick={() =>
          onChange([
            ...cars,
            {
              id: `car-${Date.now()}`,
              name: `Candidate ${cars.length + 1}`,
              color: colors[cars.length % colors.length],
              solver: 'daga',
              pace: 'balanced',
              racing_line: 'balanced',
              replan: false,
              optimizer_seed: 42,
            },
          ])
        }
      >
        <Plus size={15} />
        Add candidate <small>{cars.length} / 12</small>
      </button>
    </div>
  );
}

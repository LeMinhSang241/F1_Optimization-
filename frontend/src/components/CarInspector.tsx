import { Flag, SlidersHorizontal } from 'lucide-react';
import type { CarConfig, Compound, Strategy } from '../types';
import { Field, Toggle } from './ui';
export function CarInspector({
  car,
  totalLaps,
  generatedSolver,
  onChange,
  onOpenGarage,
}: {
  car: CarConfig | null;
  totalLaps: number;
  generatedSolver?: string;
  onChange?: (patch: Partial<CarConfig>) => void;
  onOpenGarage?: () => void;
}) {
  if (!car)
    return (
      <div className="car-inspector-empty">
        <Flag size={19} />
        <p>Select a car in the timing order.</p>
        {onOpenGarage && (
          <button className="small-button" onClick={onOpenGarage}>
            Add candidates
          </button>
        )}
      </div>
    );
  const patch = (value: Partial<CarConfig>) => onChange?.(value);
  const strategy = car.strategy;
  const setStrategy = (next: Strategy) => patch({ strategy: next });
  return (
    <section className="car-inspector">
      <div className="inspector-heading">
        <span style={{ background: car.color }} />
        <strong>{car.name}</strong>
        <small>{onChange ? 'NEXT RUN' : 'RECORDED SETUP'}</small>
      </div>
      <p className="inspector-hint">
        {onChange
          ? 'Changes apply to your next run, never to recorded telemetry.'
          : 'This archived setup is read-only.'}
      </p>
      <div className="inspector-fields">
        <Field label="Pace">
          <select
            aria-label="Selected car pace"
            disabled={!onChange}
            value={car.pace}
            onChange={(event) => patch({ pace: event.target.value as CarConfig['pace'] })}
          >
            <option value="balanced">Balanced</option>
            <option value="push">Push</option>
            <option value="save">Save tyres</option>
          </select>
        </Field>
        <Field label="Racing line">
          <select
            aria-label="Selected car racing line"
            disabled={!onChange}
            value={car.racing_line}
            onChange={(event) =>
              patch({ racing_line: event.target.value as CarConfig['racing_line'] })
            }
          >
            <option value="center">Centerline</option>
            <option value="balanced">Balanced</option>
            <option value="late_apex">Late apex</option>
          </select>
        </Field>
        <Field label="Strategy source">
          <select
            aria-label="Selected car strategy"
            disabled={!onChange}
            value={
              !onChange && generatedSolver
                ? generatedSolver
                : strategy
                  ? 'manual'
                  : (car.solver ?? 'daga')
            }
            onChange={(event) => {
              if (event.target.value === 'manual')
                patch({
                  strategy: [
                    ['Soft', Math.max(1, Math.floor(totalLaps * 0.4))],
                    ['Medium', Math.max(1, totalLaps - Math.max(1, Math.floor(totalLaps * 0.4)))],
                  ],
                });
              else
                patch({ solver: event.target.value as CarConfig['solver'], strategy: undefined });
            }}
          >
            <option value="daga">{!onChange ? 'DAGA generated' : 'DAGA'}</option>
            <option value="sga">{!onChange ? 'SGA generated' : 'SGA'}</option>
            <option value="greedy">{!onChange ? 'Greedy generated' : 'Greedy'}</option>
            <option value="manual">Manual stints</option>
          </select>
        </Field>
      </div>
      {strategy && (
        <div className="inspector-stints">
          <div className="stint-bar">
            {strategy.map(([compound, laps], index) => (
              <span
                key={index}
                className={`stint-segment compound-bg-${compound}`}
                style={{ flex: laps }}
              >
                {compound[0]} {laps}L
              </span>
            ))}
          </div>
          {onChange &&
            strategy.map(([compound, laps], index) => (
              <div className="stint-row" key={index}>
                <select
                  aria-label={`Selected car stint ${index + 1} compound`}
                  value={compound}
                  onChange={(event) =>
                    setStrategy(
                      strategy.map((stint, i) =>
                        i === index ? [event.target.value as Compound, stint[1]] : stint,
                      ),
                    )
                  }
                >
                  {['Soft', 'Medium', 'Hard'].map((value) => (
                    <option key={value}>{value}</option>
                  ))}
                </select>
                <input
                  type="number"
                  aria-label={`Selected car stint ${index + 1} laps`}
                  min="1"
                  max="100"
                  value={laps}
                  onChange={(event) =>
                    setStrategy(
                      strategy.map((stint, i) =>
                        i === index ? [stint[0], Number(event.target.value)] : stint,
                      ),
                    )
                  }
                />
                <span>laps</span>
              </div>
            ))}
        </div>
      )}
      <div className="inspector-event-policy">
        <Toggle
          label="Replan on SC / VSC"
          checked={car.replan}
          disabled={!onChange}
          onChange={(replan) => patch({ replan })}
        />
      </div>
      {onOpenGarage && (
        <button className="small-button full-width" onClick={onOpenGarage}>
          <SlidersHorizontal size={12} />
          Garage & full strategy settings
        </button>
      )}
    </section>
  );
}

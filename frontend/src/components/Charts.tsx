import { useMemo, useRef, useState, type ReactNode } from 'react';
import { Download } from 'lucide-react';
import { Empty } from './ui';
import { finite, type JsonRecord } from '../types';
import {
  distributionGroups,
  empiricalCdf,
  metricUnit,
  quantile,
  type MonteCarloGroup,
  type SamplePoint,
} from '../lib/results';
export interface Series {
  name: string;
  color: string;
  points: { x: number; y: number }[];
}
const palette = ['#1D4ED8', '#D63A24', '#0F766E', '#D97706', '#6D28D9', '#334155'];
export function LineChart({
  series,
  xLabel = 'Generation',
  yLabel = 'Objective / s',
  height = 245,
}: {
  series: Series[];
  xLabel?: string;
  yLabel?: string;
  height?: number;
}) {
  const svg = useRef<SVGSVGElement>(null);
  const [hover, setHover] = useState<number | null>(null);
  const lines = series.filter((item) => item.points.length > 0);
  const width = 760,
    pad = { left: 70, right: 25, top: 30, bottom: 45 },
    all = lines.flatMap((item) => item.points);
  const minX = Math.min(...all.map((point) => point.x)),
    maxX = Math.max(...all.map((point) => point.x));
  const rawMin = Math.min(...all.map((point) => point.y)),
    rawMax = Math.max(...all.map((point) => point.y));
  const dy = Math.max(1, (rawMax - rawMin) * 0.12);
  const minY = rawMin - dy,
    maxY = rawMax + dy;
  const sx = (x: number) =>
      pad.left + ((x - minX) / (maxX - minX || 1)) * (width - pad.left - pad.right),
    sy = (y: number) =>
      height - pad.bottom - ((y - minY) / (maxY - minY || 1)) * (height - pad.top - pad.bottom);
  function save() {
    if (!svg.current) return;
    const serialized = new XMLSerializer().serializeToString(svg.current);
    const url = URL.createObjectURL(new Blob([serialized], { type: 'image/svg+xml' }));
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = 'apex-chart.svg';
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  if (!all.length)
    return (
      <Empty title="No numerical series">
        Run an optimizer with recorded history, or select a run with telemetry.
      </Empty>
    );
  return (
    <div className="chart">
      <div className="chart-legend">
        {lines.map((item) => (
          <span key={item.name}>
            <i style={{ background: item.color }} />
            {item.name}
          </span>
        ))}
        <button className="small-button" onClick={save}>
          <Download size={12} />
          SVG
        </button>
      </div>
      <svg
        ref={svg}
        xmlns="http://www.w3.org/2000/svg"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`${yLabel} by ${xLabel}`}
        onMouseLeave={() => setHover(null)}
        onMouseMove={(event) => {
          const rect = event.currentTarget.getBoundingClientRect();
          setHover(
            minX +
              Math.max(
                0,
                Math.min(
                  1,
                  (((event.clientX - rect.left) * width) / rect.width - pad.left) /
                    (width - pad.left - pad.right),
                ),
              ) *
                (maxX - minX),
          );
        }}
      >
        <rect width={width} height={height} fill="#FFFFFF" />
        {Array.from({ length: 5 }, (_, i) => {
          const value = minY + ((maxY - minY) * i) / 4;
          return (
            <g key={i}>
              <line
                x1={pad.left}
                x2={width - pad.right}
                y1={sy(value)}
                y2={sy(value)}
                stroke="#E2E2DC"
                strokeDasharray="3 5"
              />
              <text
                x={pad.left - 12}
                y={sy(value) + 3}
                textAnchor="end"
                fill="#334155"
                fontSize="12"
                fontFamily="JetBrains Mono, ui-monospace, monospace"
              >
                {value.toFixed(value > 100 ? 0 : 2)}
              </text>
            </g>
          );
        })}
        {Array.from({ length: 6 }, (_, i) => {
          const value = minX + ((maxX - minX) * i) / 5;
          return (
            <text
              key={i}
              x={sx(value)}
              y={height - 25}
              textAnchor="middle"
              fill="#334155"
              fontSize="12"
              fontFamily="JetBrains Mono, ui-monospace, monospace"
            >
              {value.toFixed(maxX > 20 ? 0 : 1)}
            </text>
          );
        })}
        <text
          x={pad.left}
          y="15"
          fill="#334155"
          fontSize="12"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          {yLabel}
        </text>
        <text
          x={width - pad.right}
          y={height - 5}
          textAnchor="end"
          fill="#334155"
          fontSize="12"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          {xLabel}
        </text>
        {lines.map((line) => (
          <path
            key={line.name}
            d={line.points
              .map((point, i) => `${i === 0 ? 'M' : 'L'}${sx(point.x)},${sy(point.y)}`)
              .join(' ')}
            fill="none"
            stroke={line.color}
            strokeWidth="2"
            vectorEffect="non-scaling-stroke"
          />
        ))}
        {hover !== null && (
          <line
            x1={sx(hover)}
            x2={sx(hover)}
            y1={pad.top}
            y2={height - pad.bottom}
            stroke="#CECEC6"
          />
        )}
      </svg>
      {hover !== null && (
        <div className="chart-readout">
          {lines.map((line) => {
            const point = line.points.reduce((closest, item) =>
              Math.abs(item.x - hover) < Math.abs(closest.x - hover) ? item : closest,
            );
            return (
              <span key={line.name} style={{ color: line.color }}>
                {line.name}: {point.y.toFixed(3)} <small>@ {point.x.toFixed(1)}</small>
              </span>
            );
          })}
        </div>
      )}
    </div>
  );
}
export function DistributionChart({
  rows,
  metric = 'race_time_s',
}: {
  rows: JsonRecord[];
  metric?: string;
}) {
  const grouped = useMemo(() => distributionGroups(rows, metric), [rows, metric]);
  const unit = metricUnit(metric);
  if (!grouped.length)
    return (
      <Empty title="No completed measurements">
        Failed, cancelled and invalid cases are retained in the table, but are not plotted as times.
      </Empty>
    );
  const all = grouped.flatMap(([, values]) => values),
    min = Math.min(...all),
    max = Math.max(...all);
  const scale = (value: number) => 280 + ((value - min) / (max - min || 1)) * 400;
  return (
    <div className="chart distribution-chart">
      <svg
        viewBox={`0 0 760 ${65 + grouped.length * 52}`}
        role="img"
        aria-label={`Distribution of completed ${metric.replaceAll('_', ' ')} by complete treatment`}
      >
        <rect width="760" height={65 + grouped.length * 52} fill="#FFFFFF" />
        {Array.from({ length: 5 }, (_, index) => {
          const value = min + ((max - min) * index) / 4;
          return (
            <g key={index}>
              <line
                x1={scale(value)}
                x2={scale(value)}
                y1="15"
                y2={grouped.length * 52 + 20}
                stroke="#E2E2DC"
                strokeDasharray="3 5"
              />
              <text
                x={scale(value)}
                y={grouped.length * 52 + 45}
                fill="#334155"
                textAnchor="middle"
                fontSize="12"
                fontFamily="JetBrains Mono, ui-monospace, monospace"
              >
                {value.toFixed(metric === 'evaluation_count' ? 0 : 1)} {unit}
              </text>
            </g>
          );
        })}
        {grouped.map(([name, values], index) => {
          const y = 35 + index * 52,
            sorted = [...values].sort((a, b) => a - b);
          return (
            <g key={name}>
              <text
                x="10"
                y={y + 4}
                fill="#141413"
                fontSize="12"
                fontFamily="JetBrains Mono, ui-monospace, monospace"
              >
                <title>{name}</title>
                {name.length > 36 ? `${name.slice(0, 34)}…` : name}
              </text>
              <line
                x1={scale(sorted[0])}
                x2={scale(sorted.at(-1)!)}
                y1={y}
                y2={y}
                stroke={palette[index % palette.length]}
                strokeWidth="2"
              />
              {values.map((value, i) => (
                <circle
                  key={i}
                  cx={scale(value)}
                  cy={y + ((i % 3) - 1) * 5}
                  r="4"
                  fill={palette[index % palette.length]}
                  opacity=".85"
                >
                  <title>
                    {name}: {value.toFixed(4)} {unit}
                  </title>
                </circle>
              ))}
              <text
                x="700"
                y={y + 4}
                fill="#334155"
                fontSize="12"
                fontFamily="JetBrains Mono, ui-monospace, monospace"
              >
                n={values.length}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
export function historySeries(history: JsonRecord): Series[] {
  return ['best_so_far', 'best_time', 'avg_time', 'diversity', 'pc', 'pm']
    .filter((key) => Array.isArray(history[key]))
    .map((name, index) => ({
      name: name.replaceAll('_', ' '),
      color: palette[index % palette.length],
      points: (history[name] as unknown[]).flatMap((value, i) =>
        finite(value) ? [{ x: i, y: value }] : [],
      ),
    }));
}
export { palette };

type ChartScale = (value: number) => number;

type LegendItem = { color?: string; text: string };

function MonteCarloCanvas({
  points,
  xLabel,
  yLabel,
  fileName,
  legend,
  cumulative = false,
  children,
}: {
  points: SamplePoint[];
  xLabel: string;
  yLabel: string;
  fileName: string;
  legend: LegendItem[];
  cumulative?: boolean;
  children: (sx: ChartScale, sy: ChartScale, minX: number, maxX: number) => ReactNode;
}) {
  const svg = useRef<SVGSVGElement>(null);
  if (!points.length) {
    return (
      <Empty title="No recorded series">
        No completed runs with finite measurements in this cohort.
      </Empty>
    );
  }
  const width = 760;
  const height = 300;
  const pad = { left: 72, right: 25, top: 30, bottom: 48 };
  const bounds = points.reduce(
    (result, point) => ({
      minX: Math.min(result.minX, point.x),
      maxX: Math.max(result.maxX, point.x),
      minY: Math.min(result.minY, point.y),
      maxY: Math.max(result.maxY, point.y),
    }),
    { minX: Infinity, maxX: -Infinity, minY: Infinity, maxY: -Infinity },
  );
  const xMargin = cumulative ? Math.max(0.01, (bounds.maxX - bounds.minX) * 0.04) : 0;
  const minX = bounds.minX - xMargin;
  const maxX = bounds.maxX + xMargin;
  const yMargin = Math.max(0.01, (bounds.maxY - bounds.minY) * 0.1);
  const minY = cumulative ? 0 : bounds.minY - yMargin;
  const maxY = cumulative ? 1 : bounds.maxY + yMargin;
  const yPrecision = cumulative
    ? 2
    : Math.min(8, Math.max(1, Math.ceil(-Math.log10((maxY - minY) / 4))));
  const xPrecision = cumulative
    ? Math.min(8, Math.max(2, Math.ceil(-Math.log10((maxX - minX) / 5))))
    : 0;
  const xTicks = minX === maxX
    ? [minX]
    : Array.from({ length: 6 }, (_, index) => minX + (maxX - minX) * index / 5);
  const sx = (value: number) =>
    pad.left + (value - minX) / (maxX - minX || 1) * (width - pad.left - pad.right);
  const sy = (value: number) =>
    height - pad.bottom - (value - minY) / (maxY - minY) * (height - pad.top - pad.bottom);

  function save() {
    if (!svg.current) return;
    const exported = svg.current.cloneNode(true) as SVGSVGElement;
    const wrapped: Array<{ color?: string; text: string }> = [];
    for (const item of legend) {
      const lines = item.text.match(/.{1,84}(?:\s|$)|.{1,84}/g) ?? [item.text];
      lines.forEach((line, lineIdx) => {
        wrapped.push({ color: lineIdx === 0 ? item.color : undefined, text: line });
      });
    }
    const exportHeight = height + 20 + wrapped.length * 18;
    exported.setAttribute('viewBox', `0 0 ${width} ${exportHeight}`);
    const background = exported.querySelector('rect');
    background?.setAttribute('height', String(exportHeight));
    wrapped.forEach((item, index) => {
      const y = height + 12 + index * 18;
      if (item.color) {
        const swatch = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
        swatch.setAttribute('x', String(pad.left));
        swatch.setAttribute('y', String(y - 9));
        swatch.setAttribute('width', '12');
        swatch.setAttribute('height', '10');
        swatch.setAttribute('rx', '2');
        swatch.setAttribute('fill', item.color);
        exported.append(swatch);
      }
      const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
      text.setAttribute('x', String(item.color ? pad.left + 18 : pad.left));
      text.setAttribute('y', String(y));
      text.setAttribute('fill', '#334155');
      text.setAttribute('font-size', '12');
      text.setAttribute('font-family', 'ui-monospace, monospace');
      text.textContent = item.text;
      exported.append(text);
    });
    const payload = new XMLSerializer().serializeToString(exported);
    const url = URL.createObjectURL(new Blob([payload], { type: 'image/svg+xml' }));
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `${fileName}.svg`;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <div>
      <div className="chart-legend">
        <button className="small-button" onClick={save} aria-label={`Export ${fileName} SVG`}>
          <Download size={12} /> SVG
        </button>
      </div>
      <svg
        ref={svg}
        xmlns="http://www.w3.org/2000/svg"
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={`${yLabel} by ${xLabel}`}
      >
        <rect width={width} height={height} fill="#FFFFFF" />
        <g fill="#334155" fontSize="12" fontFamily="ui-monospace, monospace">
          {Array.from({ length: 5 }, (_, index) => {
            const value = minY + (maxY - minY) * index / 4;
            return (
              <g key={index}>
                <line
                  x1={pad.left}
                  x2={width - pad.right}
                  y1={sy(value)}
                  y2={sy(value)}
                  stroke="#E2E2DC"
                />
                <text x={pad.left - 10} y={sy(value) + 4} textAnchor="end">
                  {value.toFixed(yPrecision)}
                </text>
              </g>
            );
          })}
          {xTicks.map((value, index) => {
            return (
              <text key={index} x={sx(value)} y={height - 28} textAnchor="middle">
                {value.toFixed(xPrecision)}
              </text>
            );
          })}
          <text x={pad.left} y="16">{yLabel}</text>
          <text x={width - pad.right} y={height - 7} textAnchor="end">
            {xLabel}
          </text>
        </g>
        {children(sx, sy, minX, maxX)}
      </svg>
    </div>
  );
}

function pointPath(points: SamplePoint[], sx: ChartScale, sy: ChartScale): string {
  return points.map((point, index) => `${index === 0 ? 'M' : 'L'}${sx(point.x)},${sy(point.y)}`).join(' ');
}

function compactGroupLabels(groups: MonteCarloGroup[]): string[] {
  const solvers = groups.map((group) => group.label.split(' / ')[0].toUpperCase());
  const defaultTokens = new Set(['balanced', 'center', 'baseline', 'fixed']);
  const bases = groups.map((group, index) => {
    const sameSolver = solvers.filter((s) => s === solvers[index]).length;
    if (sameSolver <= 1) return solvers[index];
    const parts = group.label.split(' / ').slice(1).filter((part) => !defaultTokens.has(part));
    return parts.length ? `${solvers[index]} (${parts.join(', ')})` : solvers[index];
  });
  return groups.map((group, index) => {
    const matchingKeys = groups
      .filter((_, otherIndex) => bases[otherIndex] === bases[index])
      .map((item) => item.key)
      .sort();
    return matchingKeys.length > 1
      ? `${bases[index]} [${matchingKeys.indexOf(group.key) + 1}]`
      : bases[index];
  });
}

export function MonteCarloFanChart({
  groups,
  xLabel,
  yLabel,
  source,
}: {
  groups: MonteCarloGroup[];
  xLabel: string;
  yLabel: string;
  source: string;
}) {
  const [showRuns, setShowRuns] = useState(true);
  const labels = compactGroupLabels(groups);
  const points = useMemo(
    () => groups.flatMap((group) => group.runs.flatMap((run) => run.points)),
    [groups],
  );
  return (
    <div className="chart">
      <div className="chart-legend" style={{ fontSize: 14, lineHeight: 1.6, color: '#334155' }}>
        <label>
          <input
            type="checkbox"
            checked={showRuns}
            onChange={(event) => setShowRuns(event.target.checked)}
          />
          Individual runs
        </label>
        <span>Median - IQR p25–p75 - p5–p95</span>
        {groups.map((group, index) => (
          <span key={group.key} title={group.label}>
            <i style={{ background: palette[index % palette.length] }} />
            {labels[index]} (n={group.runs.length}/{group.requested})
          </span>
        ))}
      </div>
      <MonteCarloCanvas
        points={points}
        xLabel={xLabel}
        yLabel={yLabel}
        fileName={`monte-carlo-fan-${source}`}
        legend={[
          { text: 'Median; IQR p25–p75; p5–p95. Available samples at each recorded index.' },
          ...groups.map((group, index) => ({
            color: palette[index % palette.length],
            text: `${labels[index]} (n=${group.runs.length}/${group.requested})`,
          })),
        ]}
      >
        {(sx, sy) => groups.map((group, index) => {
          const color = palette[index % palette.length];
          const band = (lower: 'p5' | 'p25', upper: 'p75' | 'p95') => {
            const top = group.summary.map((point) => ({ x: point.x, y: point[upper] }));
            const bottom = [...group.summary]
              .reverse()
              .map((point) => ({ x: point.x, y: point[lower] }));
            return pointPath([...top, ...bottom], sx, sy) + ' Z';
          };
          return (
            <g key={group.key}>
              <path d={band('p5', 'p95')} fill={color} fillOpacity="0.10" />
              <path d={band('p25', 'p75')} fill={color} fillOpacity="0.20" />
              {showRuns && group.runs.map((run) => (
                <g key={run.id}>
                  <path
                    d={pointPath(run.points, sx, sy)}
                    fill="none"
                    stroke={color}
                    strokeOpacity="0.18"
                    strokeWidth="0.8"
                  >
                    <title>{run.id}</title>
                  </path>
                  {run.points.length === 1 && (
                    <circle cx={sx(run.points[0].x)} cy={sy(run.points[0].y)} r="2" fill={color} />
                  )}
                </g>
              ))}
              <path
                d={pointPath(group.summary.map((point) => ({ x: point.x, y: point.p50 })), sx, sy)}
                fill="none"
                stroke={color}
                strokeWidth="2"
              />
              {group.summary.map((point) => (
                <circle key={point.x} cx={sx(point.x)} cy={sy(point.p50)} r="2" fill={color}>
                  <title>
                    {`${group.label} @ ${point.x}: n=${point.count}, `}
                    {`p5=${point.p5.toFixed(3)}, p25=${point.p25.toFixed(3)}, `}
                    {`median=${point.p50.toFixed(3)}, p75=${point.p75.toFixed(3)}, `}
                    {`p95=${point.p95.toFixed(3)}`}
                  </title>
                </circle>
              ))}
            </g>
          );
        })}
      </MonteCarloCanvas>
    </div>
  );
}

export function EcdfChart({ groups, xLabel, source }: {
  groups: MonteCarloGroup[];
  xLabel: string;
  source: string;
}) {
  const labels = compactGroupLabels(groups);
  const distributions = groups.map((group) => ({ group, points: empiricalCdf(group.outcomes) }));
  const ecdfDashes = ['', '6 4', '2 3', '8 3 2 3', '4 2', '10 3'];
  return (
    <div className="chart">
      <div className="chart-legend" style={{ fontSize: 14, lineHeight: 1.6, color: '#334155' }}>
        {groups.map((group, index) => {
          const percentiles = [0.05, 0.5, 0.95]
            .map((value) => quantile(group.outcomes, value)?.toFixed(3))
            .join(' / ');
          return (
            <span
              key={group.key}
              title={`${group.label} - p5/p50/p95: ${percentiles}`}
            >
              <i style={{ background: palette[index % palette.length] }} />
              {labels[index]} (n={group.outcomes.length}/{group.requested})
            </span>
          );
        })}
      </div>
      <MonteCarloCanvas
        points={distributions.flatMap((item) => item.points)}
        xLabel={xLabel}
        yLabel="Cumulative probability"
        fileName={`ecdf-${source}`}
        legend={groups.map((group, index) => {
          const percentiles = [0.05, 0.5, 0.95]
            .map((value) => quantile(group.outcomes, value)?.toFixed(3) ?? 'unavailable')
            .join(' / ');
          return {
            color: palette[index % palette.length],
            text: `${labels[index]} (n=${group.outcomes.length}/${group.requested}) - p5/p50/p95: ${percentiles}`,
          };
        })}
        cumulative
      >
        {(sx, sy, minX, maxX) => distributions.map(({ group, points }, index) => {
          if (!points.length) return null;
          const color = palette[index % palette.length];
          const steps = points.map((point) => `H${sx(point.x)} V${sy(point.y)}`).join(' ');
          const path = `M${sx(minX)},${sy(0)} ${steps} H${sx(maxX)}`;
          const dash = ecdfDashes[index % ecdfDashes.length];
          return (
            <g key={group.key}>
              <path
                d={path}
                fill="none"
                stroke={color}
                strokeWidth={index === 0 ? '2.4' : '1.9'}
                strokeDasharray={dash || undefined}
                strokeOpacity="0.92"
              />
              {[0.05, 0.5, 0.95].map((probability) => {
                const value = quantile(group.outcomes, probability)!;
                return (
                  <line
                    key={probability}
                    x1={sx(value)}
                    x2={sx(value)}
                    y1={sy(0)}
                    y2={sy(1)}
                    stroke={color}
                    strokeDasharray="3 5"
                    strokeOpacity="0.4"
                  >
                    <title>{`${group.label} p${probability * 100}: ${value.toFixed(3)}`}</title>
                  </line>
                );
              })}
            </g>
          );
        })}
      </MonteCarloCanvas>
    </div>
  );
}

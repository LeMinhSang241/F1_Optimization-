import { useMemo, useRef, useState } from 'react';
import { Download } from 'lucide-react';
import { Empty } from './ui';
import { finite, type JsonRecord } from '../types';
import { distributionGroups, metricUnit } from '../lib/results';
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
                fill="#686862"
                fontSize="11"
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
              fill="#686862"
              fontSize="11"
              fontFamily="JetBrains Mono, ui-monospace, monospace"
            >
              {value.toFixed(maxX > 20 ? 0 : 1)}
            </text>
          );
        })}
        <text
          x={pad.left}
          y="15"
          fill="#686862"
          fontSize="11"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          {yLabel}
        </text>
        <text
          x={width - pad.right}
          y={height - 5}
          textAnchor="end"
          fill="#686862"
          fontSize="11"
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
                fill="#686862"
                textAnchor="middle"
                fontSize="11"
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
                fontSize="11"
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
                fill="#686862"
                fontSize="11"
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

import type { CarState, ReplayFrame, TrackGeometry } from '../types';
import { drawVehicleBody, vehicleRotation } from './vehicle';
export interface Camera {
  zoom: number;
  panX: number;
  panY: number;
  followId: string | null;
}
export interface RenderOptions {
  camera: Camera;
  selectedId: string | null;
  labels: boolean;
  trails: boolean;
  ghosts: boolean;
  telemetry: boolean;
  minimap: boolean;
}
export const DEFAULT_CAMERA: Camera = { zoom: 1, panX: 0, panY: 0, followId: null };
export function boundsOf(track: TrackGeometry) {
  const xs = track.points.map((point) => point[0]),
    ys = track.points.map((point) => point[1]);
  const minX = Math.min(...xs),
    maxX = Math.max(...xs),
    minY = Math.min(...ys),
    maxY = Math.max(...ys);
  return {
    minX,
    maxX,
    minY,
    maxY,
    width: Math.max(1, maxX - minX),
    height: Math.max(1, maxY - minY),
    cx: (minX + maxX) / 2,
    cy: (minY + maxY) / 2,
  };
}
export function scaleFor(track: TrackGeometry, width: number, height: number) {
  const bounds = boundsOf(track);
  return Math.min((width - 90) / bounds.width, (height - 100) / bounds.height);
}
export function renderTrack(
  ctx: CanvasRenderingContext2D,
  track: TrackGeometry | null,
  frame: ReplayFrame | null,
  options: RenderOptions,
  history: ReplayFrame[] = [],
  dpr = 1,
) {
  const width = ctx.canvas.width / dpr,
    height = ctx.canvas.height / dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = '#16181C';
  ctx.fillRect(0, 0, width, height);
  ctx.strokeStyle = '#23262C';
  ctx.lineWidth = 0.6;
  ctx.beginPath();
  for (let x = 0; x < width; x += 32) {
    ctx.moveTo(x, 0);
    ctx.lineTo(x, height);
  }
  for (let y = 0; y < height; y += 32) {
    ctx.moveTo(0, y);
    ctx.lineTo(width, y);
  }
  ctx.stroke();
  if (!track?.points?.length) {
    ctx.fillStyle = '#9CA3AF';
    ctx.textAlign = 'center';
    ctx.font = '12px monospace';
    ctx.fillText('Connect to the local API to load a circuit', width / 2, height / 2);
    return;
  }
  const bounds = boundsOf(track);
  const followed = frame?.cars.find((car) => car.id === options.camera.followId);
  const scale = followed
    ? Math.max(1.5, Math.min(width, height) / 150) * (options.camera.zoom / 3)
    : Math.max(0.001, scaleFor(track, width, height)) *
      (options.camera.followId ? 1 : options.camera.zoom);
  const centerX = followed?.x_m ?? bounds.cx,
    centerY = followed?.y_m ?? bounds.cy;
  const sx = (x: number) => width / 2 + (x - centerX) * scale + options.camera.panX,
    sy = (y: number) => height / 2 - (y - centerY) * scale + options.camera.panY;
  const path = (points: [number, number][], close = false) => {
    ctx.beginPath();
    points.forEach(([x, y], index) => {
      if (index === 0) ctx.moveTo(sx(x), sy(y));
      else ctx.lineTo(sx(x), sy(y));
    });
    if (close) ctx.closePath();
  };
  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';
  const roadWidth = Math.max(9, (track.width_m ?? 12) * scale);
  path(track.points, true);
  ctx.strokeStyle = '#0E1013';
  ctx.lineWidth = roadWidth + 12;
  ctx.stroke();
  ctx.strokeStyle = '#4B5563';
  ctx.lineWidth = roadWidth + 3;
  ctx.stroke();
  ctx.strokeStyle = '#262A32';
  ctx.lineWidth = roadWidth;
  ctx.stroke();
  path(track.points, true);
  ctx.setLineDash([4, 9]);
  ctx.strokeStyle = '#6B7280';
  ctx.lineWidth = 0.7;
  ctx.stroke();
  ctx.setLineDash([]);
  const pit = Array.isArray(track.pit_path)
    ? track.pit_path
    : Array.isArray((track.pit_path as Record<string, unknown> | undefined)?.points)
      ? (track.pit_path as { points: [number, number][] }).points
      : null;
  if (pit?.length) {
    path(pit);
    ctx.strokeStyle = '#374151';
    ctx.lineWidth = Math.max(3, roadWidth * 0.38);
    ctx.stroke();
    ctx.setLineDash([3, 4]);
    ctx.strokeStyle = '#9CA3AF';
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.setLineDash([]);
  }
  const start = track.points[0],
    next = track.points[1] ?? start,
    heading = Math.atan2(next[1] - start[1], next[0] - start[0]);
  ctx.save();
  ctx.translate(sx(start[0]), sy(start[1]));
  ctx.rotate(-heading);
  for (let i = 0; i < 6; i++) {
    ctx.fillStyle = i % 2 === 0 ? '#F6F6F3' : '#262A32';
    ctx.fillRect(-2, -roadWidth / 2 + (i * roadWidth) / 6, 4, roadWidth / 6);
  }
  ctx.restore();
  if (options.trails && history.length) {
    const cars = frame?.cars ?? [];
    for (const car of cars) {
      if (!options.ghosts && car.id !== options.selectedId) continue;
      ctx.beginPath();
      let started = false;
      for (const previous of history) {
        const state = previous.cars.find((item) => item.id === car.id);
        if (!state) continue;
        if (!started) {
          ctx.moveTo(sx(state.x_m), sy(state.y_m));
          started = true;
        } else ctx.lineTo(sx(state.x_m), sy(state.y_m));
      }
      ctx.strokeStyle = `${car.color ?? '#1D4ED8'}88`;
      ctx.lineWidth = 2;
      ctx.stroke();
    }
  }
  const cars = [...(frame?.cars ?? [])].sort(
    (left, right) =>
      Number(left.id === options.selectedId) - Number(right.id === options.selectedId),
  );
  for (const car of cars) {
    if (!options.ghosts && car.id !== options.selectedId) continue;
    const x = sx(car.x_m),
      y = sy(car.y_m);
    if (x < -30 || y < -30 || x > width + 30 || y > height + 30) continue;
    const selected = car.id === options.selectedId;
    const bodyLength = Math.max(12, Math.min(72, 5.2 * scale)),
      bodyWidth = bodyLength * 0.43;
    const size = bodyLength / 2;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(vehicleRotation(car.heading_rad));
    ctx.globalAlpha = car.status === 'dnf' ? 0.4 : car.id === options.selectedId ? 1 : 0.88;
    if (selected) {
      ctx.beginPath();
      ctx.arc(0, 0, size + 5, 0, Math.PI * 2);
      ctx.strokeStyle = '#F6F6F3AA';
      ctx.lineWidth = 1.5;
      ctx.stroke();
    }
    drawVehicleBody(ctx, car.color ?? '#1D4ED8', bodyLength, bodyWidth);
    ctx.restore();
    if (options.labels) {
      ctx.font = '11px "JetBrains Mono", ui-monospace, monospace';
      ctx.textAlign = 'center';
      ctx.fillStyle = '#F6F6F3';
      ctx.fillText(`P${car.rank ?? '•'} ${car.name ?? car.id}`, x, y - size - 12);
      if (options.telemetry) {
        ctx.fillStyle = '#9CA3AF';
        ctx.font = '10px "JetBrains Mono", ui-monospace, monospace';
        ctx.fillText(
          `${Math.round(car.speed_mps * 3.6)} km/h · ${car.compound?.[0] ?? '—'} · L${car.lap}`,
          x,
          y + size + 16,
        );
      }
    }
  }
  ctx.textAlign = 'left';
  ctx.font = '10px "JetBrains Mono", ui-monospace, monospace';
  ctx.fillStyle = '#9CA3AF';
  ctx.fillText(
    `${track.name.toUpperCase()} · ${(track.length_m / 1000).toFixed(3)} KM`,
    18,
    height - 58,
  );
  if (!frame) {
    ctx.fillStyle = '#1E2127';
    ctx.fillRect(16, 48, Math.min(265, width - 32), 50);
    ctx.strokeStyle = '#2E333D';
    ctx.lineWidth = 1;
    ctx.strokeRect(16, 48, Math.min(265, width - 32), 50);
    ctx.fillStyle = '#F6F6F3';
    ctx.font = '11px "JetBrains Mono", ui-monospace, monospace';
    ctx.fillText('CIRCUIT PREVIEW', 28, 67);
    ctx.fillStyle = '#9CA3AF';
    ctx.font = '12px Inter, ui-sans-serif, sans-serif';
    ctx.fillText('Configure Setup → press Run simulation.', 28, 86);
  }
  if (options.minimap)
    drawMinimap(
      ctx,
      track,
      cars,
      width,
      height,
      { scale, centerX, centerY, panX: options.camera.panX, panY: options.camera.panY },
      dpr,
    );
}
function drawMinimap(
  ctx: CanvasRenderingContext2D,
  track: TrackGeometry,
  cars: CarState[],
  width: number,
  height: number,
  camera: { scale: number; centerX: number; centerY: number; panX: number; panY: number },
  dpr: number,
) {
  const bounds = boundsOf(track),
    boxW = 120,
    boxH = 95,
    pad = 12,
    x0 = width - boxW - 16,
    y0 = height - boxH - 16,
    scale = Math.min((boxW - pad * 2) / bounds.width, (boxH - pad * 2) / bounds.height);
  const sx = (x: number) => x0 + boxW / 2 + (x - bounds.cx) * scale,
    sy = (y: number) => y0 + boxH / 2 - (y - bounds.cy) * scale;
  ctx.save();
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.fillStyle = '#16181C';
  ctx.strokeStyle = '#23262C';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.roundRect(x0, y0, boxW, boxH, 4);
  ctx.fill();
  ctx.stroke();
  ctx.beginPath();
  track.points.forEach(([x, y], i) =>
    i === 0 ? ctx.moveTo(sx(x), sy(y)) : ctx.lineTo(sx(x), sy(y)),
  );
  ctx.closePath();
  ctx.strokeStyle = '#6B7280';
  ctx.lineWidth = 1.8;
  ctx.stroke();
  for (const car of cars) {
    ctx.fillStyle = car.color ?? '#1D4ED8';
    ctx.beginPath();
    ctx.arc(sx(car.x_m), sy(car.y_m), 2.5, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.save();
  ctx.beginPath();
  ctx.rect(x0 + 1, y0 + 1, boxW - 2, boxH - 2);
  ctx.clip();
  ctx.strokeStyle = '#D63A24';
  ctx.lineWidth = 1;
  const left = camera.centerX + (-width / 2 - camera.panX) / camera.scale,
    top = camera.centerY + (height / 2 + camera.panY) / camera.scale;
  ctx.strokeRect(
    sx(left),
    sy(top),
    (width / camera.scale) * scale,
    (height / camera.scale) * scale,
  );
  ctx.restore();
  ctx.restore();
}

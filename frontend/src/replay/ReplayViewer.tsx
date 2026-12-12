import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { api } from '../api';
import {
  ChevronLeft,
  ChevronRight,
  Expand,
  Flag,
  Focus,
  Maximize2,
  Pause,
  Play,
  RotateCcw,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import type { CarConfig, CarState, RaceResult, ReplayFrame, TrackGeometry } from '../types';
import { finite, formatTime, isRecord } from '../types';
import { Empty, ErrorNotice, Toggle } from '../components/ui';
import { CarInspector } from '../components/CarInspector';
import { advancePlayback, replayTrail, sampleReplayAtTime } from './playback';
import {
  DEFAULT_CAMERA,
  renderTrack,
  type Camera as CameraState,
  type RenderOptions,
} from './renderer';
interface ViewProps {
  track: TrackGeometry | null;
  frame: ReplayFrame | null;
  frames: ReplayFrame[];
  time: number;
  selectedId: string | null;
  followId: string | null;
  options: Omit<RenderOptions, 'camera' | 'selectedId'>;
  index: number;
}
function CameraView({
  track,
  frame,
  frames,
  time,
  selectedId,
  followId,
  options,
  index,
}: ViewProps) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [cam, setCam] = useState<CameraState>({
    ...DEFAULT_CAMERA,
    zoom: followId ? 3 : 1,
    followId,
  });
  const [dimensions, setDimensions] = useState({ width: 1, height: 1 });
  const drag = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);
  useEffect(() => {
    setCam({ ...DEFAULT_CAMERA, zoom: followId ? 3 : 1, followId });
  }, [track?.id, followId]);
  useEffect(() => {
    const element = canvas.current;
    if (!element) return;
    const update = () => {
      const rect = element.getBoundingClientRect();
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      element.width = Math.max(1, Math.round(rect.width * dpr));
      element.height = Math.max(1, Math.round(rect.height * dpr));
      setDimensions({ width: element.width, height: element.height });
    };
    const observer = new ResizeObserver(update);
    observer.observe(element);
    update();
    return () => observer.disconnect();
  }, []);
  const history = useMemo(
    () => (options.trails ? replayTrail(frames, time) : []),
    [frames, time, options.trails],
  );
  useEffect(() => {
    const context = canvas.current?.getContext('2d');
    if (context)
      renderTrack(
        context,
        track,
        frame,
        { ...options, camera: cam, selectedId },
        history,
        Math.min(2, window.devicePixelRatio || 1),
      );
  }, [track, frame, options, cam, selectedId, history, dimensions]);
  const zoom = (factor: number) =>
    setCam((previous) => ({
      ...previous,
      zoom: Math.min(24, Math.max(0.6, previous.zoom * factor)),
    }));
  return (
    <div className="camera-view">
      <div className="camera-badge">
        {cam.followId
          ? `FOLLOW · ${frame?.cars.find((car) => car.id === cam.followId)?.name ?? cam.followId}`
          : track
            ? `CIRCUIT CAMERA · ${track.name.toUpperCase()} ${(track.length_m / 1000).toFixed(3)} KM`
            : 'CIRCUIT CAMERA'}
      </div>
      <canvas
        ref={canvas}
        aria-label={`Replay camera ${index + 1}${cam.followId ? ` following ${cam.followId}` : ''}`}
        onWheel={(event) => {
          event.preventDefault();
          zoom(event.deltaY < 0 ? 1.15 : 1 / 1.15);
        }}
        onDoubleClick={() => setCam({ ...DEFAULT_CAMERA })}
        onPointerDown={(event) => {
          drag.current = { x: event.clientX, y: event.clientY, panX: cam.panX, panY: cam.panY };
          event.currentTarget.setPointerCapture(event.pointerId);
        }}
        onPointerMove={(event) => {
          const start = drag.current;
          if (start)
            setCam((previous) => ({
              ...previous,
              followId: null,
              panX: start.panX + event.clientX - start.x,
              panY: start.panY + event.clientY - start.y,
            }));
        }}
        onPointerUp={(event) => {
          drag.current = null;
          if (event.currentTarget.hasPointerCapture(event.pointerId))
            event.currentTarget.releasePointerCapture(event.pointerId);
        }}
        onPointerCancel={() => {
          drag.current = null;
        }}
      />
      <div className="camera-controls">
        <button
          aria-label={`Zoom in camera ${index + 1}`}
          title="Zoom in"
          onClick={() => zoom(1.3)}
        >
          <ZoomIn size={15} />
        </button>
        <button
          aria-label={`Zoom out camera ${index + 1}`}
          title="Zoom out"
          onClick={() => zoom(1 / 1.3)}
        >
          <ZoomOut size={15} />
        </button>
        <button
          aria-label={`Fit camera ${index + 1}`}
          title="Whole circuit"
          onClick={() => setCam({ ...DEFAULT_CAMERA })}
        >
          <Expand size={15} />
        </button>
        {selectedId && (
          <button
            title="Follow selected car"
            aria-label={`Follow selected car in camera ${index + 1}`}
            onClick={() => setCam({ ...DEFAULT_CAMERA, zoom: 3, followId: selectedId })}
          >
            <Focus size={15} />
          </button>
        )}
      </div>
    </div>
  );
}
interface Props {
  result: RaceResult | null;
  track?: TrackGeometry | null;
  configs?: CarConfig[];
  totalLaps?: number;
  onChangeCar?: (id: string, patch: Partial<CarConfig>) => void;
  onOpenGarage?: () => void;
  viewerFirst?: boolean;
  autoPlay?: boolean;
  setupPanel?: ReactNode;
  winnerStrip?: ReactNode;
  activeInspectorTab?: 'setup' | 'telemetry';
  onInspectorTabChange?: (tab: 'setup' | 'telemetry') => void;
}
export function ReplayViewer({
  result,
  track: previewTrack,
  configs,
  totalLaps,
  onChangeCar,
  onOpenGarage,
  viewerFirst = false,
  autoPlay = false,
  setupPanel,
  winnerStrip,
  activeInspectorTab,
  onInspectorTabChange,
}: Props) {
  const [chunks, setChunks] = useState<Map<number, ReplayFrame[]>>(() => new Map());
  const [chunkError, setChunkError] = useState('');
  const [chunkLoading, setChunkLoading] = useState(false);
  const manifest = result?.replay_manifest;
  const chunked = Boolean(result?.id && manifest?.chunks?.length && !result?.frames?.length);
  const frames = useMemo(
    () =>
      chunked
        ? Array.from(chunks.values())
            .flat()
            .sort((a, b) => a.time_s - b.time_s)
        : (result?.frames ?? []),
    [chunks, chunked, result?.frames],
  );
  const track = result?.track ?? previewTrack ?? null;
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(8);
  const [views, setViews] = useState(1);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [follow, setFollow] = useState(viewerFirst);
  const [labels, setLabels] = useState(true);
  const [trails, setTrails] = useState(true);
  const [ghosts, setGhosts] = useState(true);
  const [telemetry, setTelemetry] = useState(false);
  const [eventsOpen, setEventsOpen] = useState(false);
  const [optionsOpen, setOptionsOpen] = useState(false);
  const [configMode, setConfigMode] = useState<'recorded' | 'next'>('recorded');
  const [localInspectorTab, setLocalInspectorTab] = useState<'setup' | 'telemetry'>('setup');
  const inspectorTab = activeInspectorTab ?? localInspectorTab;
  const setInspectorTab = (tab: 'setup' | 'telemetry') => {
    setLocalInspectorTab(tab);
    onInspectorTabChange?.(tab);
  };
  const root = useRef<HTMLDivElement>(null);
  const end = chunked ? (manifest?.last_time_s ?? 0) : (frames.at(-1)?.time_s ?? 0);
  const chunkIndex = chunked
    ? Math.max(
        0,
        manifest!.chunks.findIndex((entry) => entry.last_time_s >= time),
      )
    : 0;
  useEffect(() => {
    setChunks(new Map());
    setChunkError('');
    setTime(result?.frames?.[0]?.time_s ?? 0);
    setPlaying(Boolean(result && autoPlay));
    setSelectedId(
      result?.frames?.[0]?.cars[0]?.id ??
        result?.configuration?.cars?.[0]?.id ??
        configs?.[0]?.id ??
        null,
    );
    setConfigMode('recorded');
  }, [result, autoPlay]);
  useEffect(() => {
    if (!chunked || !result?.id || !manifest) return;
    const controller = new AbortController();
    let alive = true;
    const needed = manifest.chunks.filter(
      (entry) => Math.abs(entry.index - chunkIndex) <= 1 && !chunks.has(entry.index),
    );
    if (!needed.length) return;
    setChunkLoading(true);
    setChunkError('');
    void Promise.all(
      needed.map((entry) => api.labChunk(result.id!, entry.index, controller.signal)),
    )
      .then((values) => {
        if (!alive) return;
        setChunks((previous) => {
          const next = new Map(previous);
          for (const item of values) next.set(item.index, item.frames);
          for (const key of next.keys()) if (Math.abs(key - chunkIndex) > 2) next.delete(key);
          return next;
        });
      })
      .catch((issue) => {
        if (alive && issue.name !== 'AbortError') setChunkError(issue.message);
      })
      .finally(() => {
        if (alive) setChunkLoading(false);
      });
    return () => {
      alive = false;
      controller.abort();
    };
  }, [chunkIndex, chunked, result?.id, manifest, chunks]);
  const buffered = !chunked || Boolean(chunks.has(chunkIndex));
  useEffect(() => {
    if (!selectedId) {
      const first = frames[0]?.cars[0]?.id ?? configs?.[0]?.id;
      if (first) setSelectedId(first);
    }
  }, [selectedId, frames, configs]);
  useEffect(() => {
    if (!playing || !frames.length || !buffered) return;
    let previous: number | null = null;
    let raf = 0;
    const tick = (stamp: number) => {
      if (previous !== null) {
        const delta = Math.min(0.2, (stamp - previous) / 1000);
        setTime((value) => {
          const next = advancePlayback(value, delta, speed, end);
          if (next.ended) setPlaying(false);
          return next.time_s;
        });
      }
      previous = stamp;
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, speed, end, frames.length, buffered]);
  const frame = useMemo(
    () => (buffered ? sampleReplayAtTime(frames, time) : null),
    [frames, time, buffered],
  );
  const cars = frame?.cars ?? [];
  const selected = cars.find((car) => car.id === selectedId);
  const displayedConfigs = configs ?? result?.configuration?.cars ?? [];
  const recordedConfigs = result?.configuration?.cars ?? [];
  const useRecorded = Boolean(result) && configMode === 'recorded';
  const selectedConfig =
    (useRecorded ? recordedConfigs : displayedConfigs).find((car) => car.id === selectedId) ?? null;
  const options = useMemo(
    () => ({ labels, trails, ghosts, telemetry, minimap: views === 1 }),
    [labels, trails, ghosts, telemetry, views],
  );
  const seek = (value: number) => {
    setTime(Math.min(end, Math.max(0, value)));
    setPlaying(false);
  };
  const ordered = [...cars].sort((a, b) => (a.rank ?? 999) - (b.rank ?? 999));
  const hasSidebar = viewerFirst || Boolean(result) || Boolean(setupPanel);
  const showSetupTab = Boolean(setupPanel) && inspectorTab === 'setup';
  return (
    <div ref={root} className={`replay-viewer ${viewerFirst ? 'viewer-first-replay' : ''}`}>
      {!viewerFirst && (
        <div className="replay-heading">
          <h2>
            {track?.name ?? 'Race Viewer'}
            <span className="subtle">{result?.race_mode ?? 'Circuit preview'}</span>
          </h2>
          <div className="row">
            <button
              className={`small-button ${follow ? 'active' : ''}`}
              onClick={() => setFollow(!follow)}
            >
              <Focus size={13} />
              {follow ? 'Following car' : 'Whole circuit'}
            </button>
            <button className="small-button" onClick={() => setOptionsOpen(!optionsOpen)}>
              Display
            </button>
            <button
              className="icon-button"
              title="Fullscreen replay"
              aria-label="Fullscreen replay"
              onClick={() => void root.current?.requestFullscreen?.()}
            >
              <Maximize2 size={14} />
            </button>
          </div>
        </div>
      )}
      <div className={`replay-body ${hasSidebar ? 'has-result' : ''}`}>
        <div className="view-stage">
          <div className={`camera-grid cameras-${views}`}>
            {Array.from({ length: views }, (_, index) => (
              <CameraView
                key={index}
                track={track}
                frame={frame}
                frames={frames}
                time={time}
                selectedId={selectedId}
                followId={
                  index === 0
                    ? follow
                      ? selectedId
                      : null
                    : (cars[
                        (cars.findIndex((car) => car.id === selectedId) + index - 1 + cars.length) %
                          cars.length
                      ]?.id ?? null)
                }
                options={options}
                index={index}
              />
            ))}
          </div>
          {winnerStrip}
          <div className="replay-playback">
            <button
              className="play-button"
              aria-label={playing ? 'Pause replay' : 'Play replay'}
              disabled={!frames.length}
              onClick={() => {
                if (time >= end) setTime(0);
                setPlaying(!playing);
              }}
            >
              {playing ? <Pause size={15} /> : <Play size={15} />}
            </button>
            <button
              className="icon-button"
              aria-label="Restart replay"
              disabled={!frames.length}
              onClick={() => seek(0)}
            >
              <RotateCcw size={14} />
            </button>
            <button
              className="icon-button step-control"
              aria-label="Step back"
              disabled={!frames.length}
              onClick={() => seek(time - 1)}
            >
              <ChevronLeft size={14} />
            </button>
            <input
              aria-label="Replay position"
              type="range"
              min="0"
              max={end || 1}
              step="0.05"
              value={time}
              disabled={!frames.length && !chunked}
              onChange={(event) => seek(Number(event.target.value))}
            />
            <button
              className="icon-button step-control"
              aria-label="Step forward"
              disabled={!frames.length}
              onClick={() => seek(time + 1)}
            >
              <ChevronRight size={14} />
            </button>
            <span className="playback-time">
              {formatTime(time, 1)} <small>/ {formatTime(end, 1)}</small>
            </span>
            <span className="playback-divider" aria-hidden="true" />
            <select
              aria-label="Playback speed"
              value={speed}
              onChange={(event) => setSpeed(Number(event.target.value))}
            >
              {[0.5, 1, 2, 4, 8, 16, 32, 64].map((value) => (
                <option key={value} value={value}>
                  {value}×
                </option>
              ))}
            </select>
            {viewerFirst && (
              <>
                <span className="camera-count-label">
                  {views} cam{views > 1 ? 's' : ''}
                </span>
                <button
                  type="button"
                  className={`small-button ${follow ? 'active' : ''}`}
                  onClick={() => setFollow(!follow)}
                >
                  {follow ? 'Follow' : 'Circuit'}
                </button>
                <button
                  type="button"
                  className={`small-button ${optionsOpen ? 'active' : ''}`}
                  onClick={() => setOptionsOpen(!optionsOpen)}
                >
                  Display
                </button>
                <button
                  type="button"
                  className="icon-button"
                  title="Fullscreen replay"
                  aria-label="Fullscreen replay"
                  onClick={() => void root.current?.requestFullscreen?.()}
                >
                  <Maximize2 size={14} />
                </button>
              </>
            )}
          </div>
          {optionsOpen && (
            <div className="replay-options">
              <Toggle label="Labels" checked={labels} onChange={setLabels} />
              <Toggle label="Trails" checked={trails} onChange={setTrails} />
              <Toggle label="Ghosts" checked={ghosts} onChange={setGhosts} />
              <Toggle label="Telemetry" checked={telemetry} onChange={setTelemetry} />
              <select
                aria-label="Number of synchronized cameras"
                value={views}
                onChange={(event) => setViews(Number(event.target.value))}
              >
                {[1, 2, 3, 4].map((value) => (
                  <option key={value} value={value}>
                    {value} camera{value > 1 ? 's' : ''}
                  </option>
                ))}
              </select>
              {result && (
                <button className="small-button" onClick={() => setEventsOpen(!eventsOpen)}>
                  Events ({result.events?.length ?? 0})
                </button>
              )}
              <span className="muted">Drag to pan · scroll to zoom</span>
            </div>
          )}
        </div>
        {hasSidebar && (
          <aside className="live-leaderboard" aria-label="Setup and telemetry inspector">
            {setupPanel && (
              <div className="inspector-switcher" role="tablist" aria-label="Inspector views">
                <button
                  type="button"
                  role="tab"
                  aria-selected={inspectorTab === 'setup'}
                  className={inspectorTab === 'setup' ? 'active' : ''}
                  onClick={() => setInspectorTab('setup')}
                >
                  Setup
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={inspectorTab === 'telemetry'}
                  className={inspectorTab === 'telemetry' ? 'active' : ''}
                  onClick={() => setInspectorTab('telemetry')}
                >
                  Timing &amp; Telemetry
                </button>
              </div>
            )}
            {showSetupTab ? (
              <div className="inspector-scroll">{setupPanel}</div>
            ) : (
              <div className="inspector-scroll">
                <div className="leaderboard-title">
                  <Flag size={13} />
                  ORDER &amp; TIMING<span>{cars.length || displayedConfigs.length} CARS</span>
                </div>
                <div className="timing-order">
                  {ordered.length ? (
                    ordered.map((car, index) => (
                      <button
                        key={car.id}
                        className={`leader-row ${selectedId === car.id ? 'active' : ''}`}
                        onClick={() => setSelectedId(car.id)}
                        style={{ '--car-color': car.color ?? '#1D4ED8' } as React.CSSProperties}
                      >
                        <span className="leader-rank">
                          {String(car.rank ?? index + 1).padStart(2, '0')}
                        </span>
                        <span className={`tyre-dot tyre-${car.compound ?? 'Medium'}`} />
                        <div>
                          <strong>{car.name ?? car.id}</strong>
                          <small>
                            {car.status === 'finished'
                              ? 'FINISHED'
                              : `L${car.lap} · ${Math.round(car.speed_mps * 3.6)} km/h`}
                            <span className="tyre-code">{car.compound?.[0] ?? '—'}</span>
                          </small>
                        </div>
                        <span
                          className="leader-gap"
                          title={
                            finite(car.checkpoint_gap_s)
                              ? `Same checkpoint delta vs ${String(car.checkpoint_reference_id ?? 'reference')}`
                              : 'Distance / speed live estimate'
                          }
                        >
                          {car.status === 'dnf'
                            ? 'DNF'
                            : finite(car.checkpoint_gap_s)
                              ? `CP ${car.checkpoint_gap_s >= 0 ? '+' : ''}${car.checkpoint_gap_s.toFixed(2)}`
                              : car.gap_s == null
                                ? '—'
                                : car.gap_s === 0
                                  ? 'LEADER'
                                  : `≈+${car.gap_s.toFixed(2)}s`}
                        </span>
                      </button>
                    ))
                  ) : displayedConfigs.length ? (
                    displayedConfigs.map((car, index) => (
                      <button
                        key={car.id}
                        className={`leader-row ${selectedId === car.id ? 'active' : ''}`}
                        onClick={() => setSelectedId(car.id)}
                        style={{ '--car-color': car.color } as React.CSSProperties}
                      >
                        <span className="leader-rank">{String(index + 1).padStart(2, '0')}</span>
                        <div>
                          <strong>{car.name}</strong>
                          <small>
                            {car.pace} · {car.solver ?? 'manual'}
                          </small>
                        </div>
                        <span className="pending-timing">—</span>
                      </button>
                    ))
                  ) : (
                    <Empty title="No candidates">Open Setup to add a car.</Empty>
                  )}
                </div>
                {selected && (
                  <div className="selected-telemetry">
                    <div className="telemetry-speed">
                      {Math.round(selected.speed_mps * 3.6)}
                      <small>km/h</small>
                      <span>LAP {selected.lap}</span>
                    </div>
                    <div className="telemetry-grid">
                      <Telemetry
                        label="Tyre age"
                        value={`${Number(selected.tyre_age_laps ?? 0).toFixed(1)} laps`}
                      />
                      <Telemetry
                        label="Wear"
                        value={finite(selected.wear) ? `${(selected.wear * 100).toFixed(1)}%` : '—'}
                      />
                      <Telemetry
                        label="Grip"
                        value={finite(selected.grip) ? selected.grip.toFixed(3) : '—'}
                      />
                      <Telemetry label="Pit state" value={selected.pit_state ?? '—'} />
                    </div>
                  </div>
                )}
                {result && result.leaderboard?.some((e) => Array.isArray(e.strategy)) && (
                  <div className="stint-breakdown-section">
                    <span className="stint-breakdown-title">Stint breakdown</span>
                    {result.leaderboard.map((entry) => {
                      const strat = Array.isArray(entry.strategy)
                        ? (entry.strategy as [string, number][])
                        : null;
                      if (!strat?.length) return null;
                      const sum = strat.reduce((acc, [, l]) => acc + l, 0) || 1;
                      return (
                        <div className="stint-breakdown-item" key={entry.id}>
                          <div>
                            <span>{entry.name ?? entry.id}</span>
                            <span className="monospace">
                              {strat.map(([c, l]) => `${c[0]} ${l}L`).join(' | ')}
                            </span>
                          </div>
                          <div className="proportional-stint-bar">
                            {strat.map(([c, l], i) => (
                              <span
                                key={i}
                                className={`tyre-bar-${c}`}
                                style={{ width: `${(l / sum) * 100}%` }}
                              />
                            ))}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
                {result && configs && (
                  <div className="inspector-mode segmented">
                    <button
                      className={configMode === 'recorded' ? 'active' : ''}
                      onClick={() => setConfigMode('recorded')}
                    >
                      Recorded setup
                    </button>
                    <button
                      className={configMode === 'next' ? 'active' : ''}
                      onClick={() => setConfigMode('next')}
                    >
                      Next run
                    </button>
                  </div>
                )}
                <CarInspector
                  car={selectedConfig}
                  generatedSolver={
                    useRecorded && selectedConfig && isRecord(result?.optimization?.[selectedConfig.id])
                      ? selectedConfig.solver
                      : undefined
                  }
                  totalLaps={
                    useRecorded
                      ? (result?.configuration?.scenario?.total_laps ?? 5)
                      : (totalLaps ?? result?.configuration?.scenario?.total_laps ?? 5)
                  }
                  onChange={
                    !useRecorded && onChangeCar && selectedConfig
                      ? (patch) => onChangeCar(selectedConfig.id, patch)
                      : undefined
                  }
                  onOpenGarage={onOpenGarage}
                />
                <div className="viewer-science-note">
                  Estimated dynamics. Circuit start/direction unverified. CP = same-checkpoint
                  delta; ≈ = live estimate.
                </div>
              </div>
            )}
          </aside>
        )}
      </div>
      {chunked && chunkLoading && (
        <div className="chunk-status" aria-live="polite">
          Loading recorded replay window…
        </div>
      )}
      <ErrorNotice message={chunkError} />
      {eventsOpen && (
        <div className="replay-events">
          {result?.events?.length ? (
            result.events.map((event, index) => (
              <button key={index} onClick={() => seek(Number(event.time_s ?? event.start_s ?? 0))}>
                <span>{formatTime(event.time_s ?? event.start_s, 1)}</span>
                <b>{event.kind.replaceAll('_', ' ')}</b>
                <small>
                  {event.car_id ?? ''} {event.message ?? ''}
                </small>
              </button>
            ))
          ) : (
            <p className="muted">No recorded events.</p>
          )}
        </div>
      )}
    </div>
  );
}
function Telemetry({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <span>{label}</span>
      <b>{value}</b>
    </div>
  );
}
export function buildTelemetrySeries(frames: ReplayFrame[], id: string, key: keyof CarState) {
  return frames
    .map((frame) => ({
      x: frame.time_s,
      y: Number(frame.cars.find((car) => car.id === id)?.[key]),
    }))
    .filter((point) => Number.isFinite(point.y));
}

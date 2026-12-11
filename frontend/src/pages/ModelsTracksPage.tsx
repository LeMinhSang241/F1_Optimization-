import { useEffect, useState } from 'react';
import {
  ArrowDownToLine,
  ArrowUpFromLine,
  Check,
  ChevronRight,
  MapPinned,
  Search,
  ShieldCheck,
  SlidersHorizontal,
} from 'lucide-react';
import { api, downloadJson, importJson } from '../api';
import { usePersisted } from '../hooks';
import {
  DEFAULT_CARS,
  DEFAULT_OPTIMIZER,
  DEFAULT_SCENARIO,
  errorText,
  finite,
  isRecord,
  type Catalog,
  type JsonRecord,
  type ModelProfile,
  type Setup,
  type TrackGeometry,
} from '../types';
import { ErrorNotice, Field, JsonDetails, Panel, Provenance } from '../components/ui';
import { ReplayViewer } from '../replay/ReplayViewer';
export function ModelsTracksPage({
  catalog,
  onUseSetup,
}: {
  catalog: Catalog | null;
  onUseSetup: (setup: Setup) => void;
}) {
  const [tab, setTab] = useState('tracks');
  const [query, setQuery] = useState('');
  const [selectedTrack, setSelectedTrack] = useState('monza');
  const [track, setTrack] = useState<TrackGeometry | null>(null);
  const [selectedModel, setSelectedModel] = useState('legacy_monza');
  const [override, setOverride] = useState<JsonRecord>({});
  const [error, setError] = useState('');
  const [custom, setCustom] = useState<TrackGeometry | null>(null);
  const [presets, setPresets] = usePersisted<
    { name: string; profile: string; overrides: JsonRecord }[]
  >('apex:model-presets', []);
  const [presetName, setPresetName] = useState('');
  const [importing, setImporting] = useState(false);
  const model = catalog?.models.find((entry) => entry.id === selectedModel) ?? catalog?.models[0];
  useEffect(() => {
    const controller = new AbortController();
    api
      .track(selectedTrack, controller.signal)
      .then(setTrack)
      .catch((issue) => {
        if (issue.name !== 'AbortError') setError(errorText(issue));
      });
    return () => controller.abort();
  }, [selectedTrack]);

  async function importTrack(file: File) {
    setImporting(true);
    setError('');
    try {
      const imported = await importJson(file);
      const response = await api.validateTrack(imported);
      const geometry = (isRecord(response) && isRecord(response.track)
        ? response.track
        : response) as unknown as TrackGeometry;
      setCustom(geometry);
    } catch (issue) {
      setError(errorText(issue));
    } finally {
      setImporting(false);
    }
  }
  function useModel() {
    if (!model) return;
    onUseSetup({
      scenario: { ...DEFAULT_SCENARIO, model_profile: model.id, model_overrides: override },
      cars: structuredClone(DEFAULT_CARS),
      optimizer: { ...DEFAULT_OPTIMIZER },
    });
  }
  function updateCompound(compound: string, key: string, value: number) {
    const compounds = isRecord(override.compounds) ? override.compounds : {};
    const parameters = isRecord(compounds[compound]) ? compounds[compound] : {};
    setOverride({
      ...override,
      compounds: { ...compounds, [compound]: { ...parameters, [key]: value } },
    });
  }
  return (
    <>
      <div className="page-intro">
        <div>
          <h1>Models & tracks</h1>
        </div>
      </div>
      <ErrorNotice message={error} onClose={() => setError('')} />
      <div className="notice warning">
        <ShieldCheck size={17} />
        <span>
          Circuit outlines are sourced; centerline accuracy, start location and direction are
          unverified. Pit lanes, widths, racing lines and controllers are estimated. Shipped
          coefficients are synthetic or legacy-unverified, not calibrated F1 telemetry. Completing a
          race is not proof of physical validity.
        </span>
      </div>
      <div className="tab-bar page-tabs">
        {[
          { id: 'tracks', label: 'Circuits & geometry', icon: MapPinned },
          { id: 'models', label: 'Tyre models & coefficients', icon: SlidersHorizontal },
          { id: 'presets', label: 'Controller / vehicle presets', icon: ShieldCheck },
        ].map((item) => (
          <button
            key={item.id}
            className={tab === item.id ? 'active' : ''}
            onClick={() => setTab(item.id)}
          >
            <item.icon size={15} />
            {item.label}
          </button>
        ))}
      </div>
      {tab === 'tracks' ? (
        <div className="catalog-workspace">
          <Panel
            title="Offline circuit catalog"
            kicker={`${catalog?.tracks.length ?? 0} AVAILABLE CIRCUITS`}
          >
            <div className="panel-content search-input">
              <Search size={14} />
              <input
                aria-label="Search circuits"
                placeholder="Find a circuit…"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </div>
            <div className="circuit-list">
              {catalog?.tracks
                .filter((item) =>
                  `${item.name} ${item.id} ${item.country ?? ''}`
                    .toLowerCase()
                    .includes(query.toLowerCase()),
                )
                .map((item) => (
                  <button
                    className={selectedTrack === item.id ? 'active' : ''}
                    key={item.id}
                    onClick={() => setSelectedTrack(item.id)}
                  >
                    <span className="track-number">{item.name.slice(0, 2).toUpperCase()}</span>
                    <div>
                      <strong>{item.name}</strong>
                      <small>
                        {item.country ?? item.id}
                        {finite(item.length_m) ? ` - ${(item.length_m / 1000).toFixed(3)} km` : ''}
                      </small>
                    </div>
                    <ChevronRight size={14} />
                  </button>
                ))}
            </div>
          </Panel>
          <div className="catalog-detail">
            <ReplayViewer result={null} track={track} />
            <Panel
              title={track?.name ?? 'Circuit provenance'}
              kicker="GEOMETRY / CHECKSUM / LICENSE"
              action={
                track && (
                  <button
                    className="small-button"
                    onClick={() => downloadJson(`${track.id}-geometry.json`, track)}
                  >
                    <ArrowDownToLine size={13} />
                    Geometry JSON
                  </button>
                )
              }
            >
              <div className="panel-content">
                <div className="geometry-facts">
                  <span>
                    Length<strong>{track ? (track.length_m / 1000).toFixed(3) : '—'} km</strong>
                  </span>
                  <span>
                    Vertices<strong>{track?.points?.length ?? '—'}</strong>
                  </span>
                  <span>
                    Width<strong>{track?.width_m ?? '—'} m</strong>
                  </span>
                  <span>
                    Pit lane<strong>Estimated</strong>
                  </span>
                </div>
                <Provenance value={track?.provenance} />
                <JsonDetails
                  title="Complete track metadata"
                  value={
                    track
                      ? {
                          ...track,
                          points: `${track.points.length} centerline points; export JSON to inspect all coordinates`,
                        }
                      : null
                  }
                />
                <button
                  className="secondary-button"
                  disabled={!track}
                  onClick={() =>
                    onUseSetup({
                      scenario: { ...DEFAULT_SCENARIO, track_id: selectedTrack },
                      cars: structuredClone(DEFAULT_CARS),
                      optimizer: { ...DEFAULT_OPTIMIZER },
                    })
                  }
                >
                  Use this circuit in Lab
                  <ChevronRight size={14} />
                </button>
              </div>
            </Panel>
            <Panel title="Custom geometry sandbox" kicker="VALIDATED JSON / NO CODE EXECUTION">
              <div className="panel-content">
                <p className="muted">
                  Import a GeoJSON Feature or local-metre{' '}
                  <code>{'{name, points:[[x,y],…], width_m}'}</code>. Previewed geometry becomes an
                  explicit scenario snapshot; it never changes the catalog.
                </p>
                <label className="button secondary-button">
                  <ArrowUpFromLine size={14} />
                  {importing ? 'Validating…' : 'Import geometry JSON'}
                  <input
                    type="file"
                    hidden
                    disabled={importing}
                    accept=".json,.geojson,application/json"
                    onChange={(event) => {
                      const file = event.target.files?.[0];
                      if (file) void importTrack(file);
                      event.target.value = '';
                    }}
                  />
                </label>
                {custom && (
                  <>
                    <div className="plan-confirm">
                      <Check size={15} />
                      Validated {custom.name} - {(custom.length_m / 1000).toFixed(3)} km
                    </div>
                    <ReplayViewer result={null} track={custom} />
                    <button
                      className="primary-button"
                      onClick={() =>
                        onUseSetup({
                          scenario: {
                            ...DEFAULT_SCENARIO,
                            track_id: 'custom_preview',
                            track_geometry: custom,
                          },
                          cars: structuredClone(DEFAULT_CARS),
                          optimizer: { ...DEFAULT_OPTIMIZER },
                        })
                      }
                    >
                      Use sandbox geometry
                      <ChevronRight size={14} />
                    </button>
                  </>
                )}
              </div>
            </Panel>
          </div>
        </div>
      ) : tab === 'models' ? (
        <div className="model-workspace">
          <Panel title="Model profiles" kicker="EXPLICIT / VERSIONED SNAPSHOTS">
            <div className="model-list">
              {catalog?.models.map((item) => (
                <button
                  className={model?.id === item.id ? 'active' : ''}
                  key={item.id}
                  onClick={() => {
                    setSelectedModel(item.id);
                    setOverride({});
                  }}
                >
                  <div>
                    <strong>{item.id.replaceAll('_', ' ')}</strong>
                    <small>
                      {item.circuit ?? 'profile'} -{' '}
                      {String(
                        item.provenance?.quality ?? item.provenance?.data_quality ?? 'unverified',
                      )}
                    </small>
                  </div>
                  <ChevronRight size={14} />
                </button>
              ))}
            </div>
          </Panel>
          <div>
            <Panel
              title={model?.id.replaceAll('_', ' ') ?? 'Model coefficients'}
              kicker="DETACHED EDITOR / ORIGINAL ARTIFACT IMMUTABLE"
            >
              <div className="panel-content">
                <p className="muted">
                  Edit a local override and explicitly send it to the Lab. t_base, d1, d2, fuel and
                  track-time coefficients affect analytical evaluation, not physical μ; l_max
                  affects physical tyre life. A profile is independent from the selected map. The
                  training pipeline produces synthetic data unless a separately verified artifact
                  says otherwise.
                </p>
                {model && (
                  <>
                    <div className="coefficient-table table-scroll">
                      <table>
                        <thead>
                          <tr>
                            <th>Compound</th>
                            {['t_base', 'd1', 'd2', 'l_max'].map((key) => (
                              <th key={key}>{key}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {Object.entries(model.compounds ?? {}).map(([name, parameters]) => {
                            const overridden =
                              isRecord(override.compounds) && isRecord(override.compounds[name])
                                ? override.compounds[name]
                                : {};
                            return (
                              <tr key={name}>
                                <td>
                                  <span className={`compound compound-${name}`}>{name[0]}</span>{' '}
                                  {name}
                                </td>
                                {(['t_base', 'd1', 'd2', 'l_max'] as const).map((key) => (
                                  <td key={key}>
                                    <input
                                      aria-label={`${name} ${key}`}
                                      type="number"
                                      min={key === 't_base' ? 0.00001 : 0}
                                      step={key === 'l_max' ? 1 : 'any'}
                                      value={Number(overridden[key] ?? parameters[key])}
                                      onChange={(event) =>
                                        updateCompound(name, key, Number(event.target.value))
                                      }
                                    />
                                  </td>
                                ))}
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                    <div className="field-grid">
                      {(['alpha_fuel', 'gamma_track', 't_ref'] as const).map((key) => (
                        <Field label={key.replaceAll('_', ' ')} key={key}>
                          <input
                            type="number"
                            step="any"
                            value={
                              finite(override[key])
                                ? override[key]
                                : finite(model[key])
                                  ? model[key]
                                  : ''
                            }
                            placeholder="Profile default"
                            onChange={(event) =>
                              setOverride({ ...override, [key]: Number(event.target.value) })
                            }
                          />
                        </Field>
                      ))}
                    </div>
                    <div className="button-row">
                      <button className="primary-button" onClick={useModel}>
                        Use overrides in Lab
                        <ChevronRight size={14} />
                      </button>
                      <button className="small-button" onClick={() => setOverride({})}>
                        Reset coefficients
                      </button>
                      <button
                        className="small-button"
                        onClick={() =>
                          downloadJson(`${model.id}-override.json`, {
                            model_profile: model.id,
                            model_overrides: override,
                          })
                        }
                      >
                        <ArrowDownToLine size={12} />
                        Export overrides
                      </button>
                    </div>
                    <div className="row preset-save">
                      <input
                        aria-label="Model preset name"
                        value={presetName}
                        placeholder="Name this coefficient preset…"
                        onChange={(event) => setPresetName(event.target.value)}
                      />
                      <button
                        className="small-button"
                        disabled={!presetName.trim()}
                        onClick={() => {
                          setPresets([
                            ...presets.filter((item) => item.name !== presetName),
                            {
                              name: presetName,
                              profile: model.id,
                              overrides: structuredClone(override),
                            },
                          ]);
                          setPresetName('');
                        }}
                      >
                        Save preset
                      </button>
                    </div>
                    {presets.map((preset, index) => (
                      <button
                        className="preset-chip"
                        key={index}
                        onClick={() => {
                          setSelectedModel(preset.profile);
                          setOverride(structuredClone(preset.overrides));
                        }}
                      >
                        {preset.name}
                        <ChevronRight size={12} />
                      </button>
                    ))}
                    <h3 className="section-subheading">Source & scientific status</h3>
                    <Provenance value={model.provenance} />
                    <JsonDetails title="Original complete model snapshot" value={model} />
                    <JsonDetails title="Effective detached overrides" value={override} open />
                  </>
                )}
              </div>
            </Panel>
          </div>
        </div>
      ) : (
        <div className="preset-catalog">
          <Panel title="Pace presets" kicker="BALANCED / PUSH / SAVE">
            <div className="panel-content">
              <p className="muted">
                Controller speed/grip margins and wear multipliers are reduced-order modeling
                choices, not validated F1 driving profiles.
              </p>
              <JsonDetails
                title="Pace preset definitions & provenance"
                value={catalog?.pace_presets}
                open
              />
            </div>
          </Panel>
          <Panel title="Vehicle presets" kicker="SI UNITS / ESTIMATED PHYSICS">
            <div className="panel-content">
              <p className="muted">
                Vehicle overrides can be applied in advanced Lab setup. Unknown fields are validated
                by the server, never executed.
              </p>
              <JsonDetails
                title="Vehicle parameter definitions & provenance"
                value={catalog?.vehicle_presets ?? {}}
                open
              />
            </div>
          </Panel>
        </div>
      )}
    </>
  );
}
export function profileCoefficients(model: ModelProfile) {
  return {
    compounds: structuredClone(model.compounds),
    alpha_fuel: model.alpha_fuel,
    gamma_track: model.gamma_track,
    t_ref: model.t_ref,
  };
}

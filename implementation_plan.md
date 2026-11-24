# Implementation Plan

[Overview]

Build a reproducible, local F1 Optimization Lab with unified mathematics, batch experiments, a multi-track catalog, 2D physics, Ghost Lab/Race Arena replay, and detailed statistical reporting.

Approved scope (2026-11-22): React/TypeScript + Python, local persistence, no accounts; take only replay/dashboard/leaderboard patterns from `/home/hexx/traffic-light-control-online-judge`. Prioritize experiments over game/controller complexity. Controllers initially use balanced/push/save and speed/racing-line presets, not a Python editor. Support extensions without executing submitted code. Dry weather only initially; SC/VSC, temperature, dirty air and pit loss are experimental factors. Contact/off-track are optional in Arena and disabled in benchmarks.

Use three explicit model levels: analytical reference; track-based speed-profile evaluator; full planar vehicle simulation. Do not add analytical fuel/wear time penalties on top of physical effects already represented in dynamics. DP is an exact reference only for its declared analytical state space, never for unrestricted Arena physics.

Primary objective: fastest valid race time. Report optimizer/runtime cost, stability, DNF, violations, sample counts and confidence intervals separately. Never hide failed runs or rank survivor means as if all trials completed. Keep legacy results as historical artifacts, not new evidence.

Audit findings: fitted JSON is not loaded by the current app; Silverstone pit/fuel/track parameters differ across branches; thermal defaults/clamps differ; traffic is a fixed per-stop charge, not multi-car physics; SC replanning is disconnected from a race engine; Monte Carlo compares hard-coded plans; Standard GA has no crossover and only 1-stop chromosomes; Wilcoxon errors produce a fabricated p-value; DP excludes same-compound tyre changes that GA permits. Current nominal Monza regression is 4497.997 seconds, with multiple equal optima. Existing fitted artifacts lack verified provenance; the training pipeline generates synthetic telemetry.

[Types]

Core schemas: `/home/hexx/F1_Optimization-/f1lab/schemas.py`; web equivalents: `/home/hexx/F1_Optimization-/frontend/src/types.ts`.

- Enums: ModelMode (analytical/track_based/full_2d), RaceMode (ghost/arena), Compound (Soft/Medium/Hard), PaceMode (balanced/push/save), RunStatus (queued/running/completed/invalid/dnf/failed/cancelled/interrupted), DataQuality (legacy_unverified/synthetic/synthetic_fit/estimated/telemetry_derived/real_data_fit).
- Units: metres, seconds, m/s, radians, kg; track temperature explicitly in Celsius; race laps 1-based, simulation time 0-based.
- SourceProvenance: source URI, revision/checksum, license, quality and assumptions. Do not label existing synthetic fits as real telemetry fits.
- CompoundParameters: positive base time, finite nonnegative d1/d2, positive integer safe age, compound code and fit metrics.
- ModelProfile: version/ID, circuit, total laps, pit loss, fuel/track coefficients, positive reference temperature, compound parameters, provenance and serialized snapshot/hash.
- RuleConfig: min/max stops, minimum stint, minimum distinct compounds, same-compound change permission, hard/soft cliff policy and penalty coefficients.
- ScenarioConfig: model/map/vehicle IDs, laps, temperature, event settings, environment seed and interaction toggles.
- OptimizerConfig: solver, optimizer seed, population/generations/evaluation budget, crossover/mutation/elitism settings and ablation flags.
- TrackGeometry: local-metre polyline, direction, accumulated arc length, heading/curvature/width, checkpoints, pit path and per-component provenance.
- VehicleParameters/PacePreset: mass, wheelbase, drive/brake/drag/lateral parameters; speed/grip margins, wear multiplier and racing-line ID.
- StintPlan/StrategyPlan: compound, positive integer laps, pace ID; strategy ID/source and generation config.
- RaceSnapshot/VehicleState/TyreState: immutable completed history, current lap/progress/fuel/tyre age, position, heading, longitudinal/lateral speed, yaw, pit/finish/DNF status. Continuing a stint never resets tyre age.
- ControllerObservation/ControlAction: present state and track preview, throttle/brake/steer bounds; no access to hidden future stochastic events.
- EvaluationResult/LapRecord/StintRecord/RaceEvent: running/pit/traffic/objective components, validity/violations, runtime, evaluation count, optional reference/gap.
- ExperimentSpec/RunManifest: matrix, paired seeds, budgets, complete resolved configuration, code/dependency versions, model/map checksums, opponent/grid assignment and realized event schedule.
- ReplayManifest/ReplayFrame: schema version, timestamps, units, sampling rate/chunks and renderable car state.
- StatisticalSummary: requested/executed/successful/failed counts, mean/std/quantiles/CI, paired sample count, test method, raw/adjusted p-values and warnings.

Use dependency-light dataclasses for the analytical core; introduce Pydantic request validation with the web API, not as a mandatory numerical dependency.

[Files]

New core/package files:

- `/home/hexx/F1_Optimization-/pyproject.toml`: installable packages, optional dependencies and CLI entry.
- `/home/hexx/F1_Optimization-/f1lab/__init__.py`, `/home/hexx/F1_Optimization-/f1lab/schemas.py`, `/home/hexx/F1_Optimization-/f1lab/config.py`: schemas, profile/artifact loading and configuration validation.
- `/home/hexx/F1_Optimization-/f1lab/models/tyre.py`: shared analytical model using TV3 derivative/thermal functions.
- `/home/hexx/F1_Optimization-/f1lab/strategy/evaluators.py`, `/home/hexx/F1_Optimization-/f1lab/strategy/dp.py`, `/home/hexx/F1_Optimization-/f1lab/strategy/adapters.py`: scoring, exact analytical reference and solver adapters.
- `/home/hexx/F1_Optimization-/f1lab/tracks/catalog.py`, `/home/hexx/F1_Optimization-/f1lab/tracks/importer.py`, `/home/hexx/F1_Optimization-/f1lab/tracks/geometry.py`: pinned GeoJSON import, validation, cache, metre conversion and arc-length geometry.
- `/home/hexx/F1_Optimization-/f1lab/physics/vehicle.py`, `/home/hexx/F1_Optimization-/f1lab/physics/controllers.py`, `/home/hexx/F1_Optimization-/f1lab/physics/speed_profile.py`: reduced-order planar physics and lightweight presets.
- `/home/hexx/F1_Optimization-/f1lab/simulation/engine.py`, `/home/hexx/F1_Optimization-/f1lab/simulation/events.py`, `/home/hexx/F1_Optimization-/f1lab/simulation/interactions.py`, `/home/hexx/F1_Optimization-/f1lab/simulation/pit.py`: fixed-step engine, SC/VSC, traffic and pit state machines.
- `/home/hexx/F1_Optimization-/f1lab/experiments/runner.py`, `/home/hexx/F1_Optimization-/f1lab/experiments/statistics.py`, `/home/hexx/F1_Optimization-/f1lab/experiments/plots.py`: matrix expansion, workers, truthful inference and plots.
- `/home/hexx/F1_Optimization-/f1lab/storage.py`, `/home/hexx/F1_Optimization-/f1lab/replay.py`, `/home/hexx/F1_Optimization-/f1lab/cli.py`: SQLite/artifacts, chunked replay, CLI.
- Add package initializers for implemented subpackages, not empty placeholder modules for future phases.

New web files:

- `/home/hexx/F1_Optimization-/backend/main.py`, `/home/hexx/F1_Optimization-/backend/jobs.py`: local FastAPI jobs/progress/cancel/query/export API.
- `/home/hexx/F1_Optimization-/frontend/package.json`, `/home/hexx/F1_Optimization-/frontend/tsconfig.json`, `/home/hexx/F1_Optimization-/frontend/vite.config.ts`, `/home/hexx/F1_Optimization-/frontend/index.html`.
- `/home/hexx/F1_Optimization-/frontend/src/main.tsx`, `/home/hexx/F1_Optimization-/frontend/src/App.tsx`, `/home/hexx/F1_Optimization-/frontend/src/types.ts`, `/home/hexx/F1_Optimization-/frontend/src/api.ts`, `/home/hexx/F1_Optimization-/frontend/src/styles.css`.
- Pages: `/home/hexx/F1_Optimization-/frontend/src/pages/LabPage.tsx`, `/home/hexx/F1_Optimization-/frontend/src/pages/ExperimentsPage.tsx`, `/home/hexx/F1_Optimization-/frontend/src/pages/ResultsPage.tsx`, `/home/hexx/F1_Optimization-/frontend/src/pages/ModelsTracksPage.tsx`.
- Replay: `/home/hexx/F1_Optimization-/frontend/src/replay/ReplayViewer.tsx`, `/home/hexx/F1_Optimization-/frontend/src/replay/renderer.ts`, `/home/hexx/F1_Optimization-/frontend/src/replay/playback.ts`.
- Components: `/home/hexx/F1_Optimization-/frontend/src/components/Leaderboard.tsx`, `/home/hexx/F1_Optimization-/frontend/src/components/StrategyEditor.tsx`, `/home/hexx/F1_Optimization-/frontend/src/components/MetricsTable.tsx`.
- `/home/hexx/F1_Optimization-/scripts/run_lab.py`: single local launcher.

Configuration/documentation:

- `/home/hexx/F1_Optimization-/configs/model_profiles.json`, `/home/hexx/F1_Optimization-/configs/vehicle_presets.json`, `/home/hexx/F1_Optimization-/configs/pace_presets.json`.
- `/home/hexx/F1_Optimization-/configs/experiments/quick_compare.json`, `/home/hexx/F1_Optimization-/configs/experiments/ablation.json`, `/home/hexx/F1_Optimization-/configs/experiments/full_catalog.json`.
- `/home/hexx/F1_Optimization-/data/tracks/catalog.json`, `/home/hexx/F1_Optimization-/data/tracks/overrides.json`.
- `/home/hexx/F1_Optimization-/docs/model_audit.md`, `/home/hexx/F1_Optimization-/docs/physics_model.md`, `/home/hexx/F1_Optimization-/docs/experiment_protocol.md`, `/home/hexx/F1_Optimization-/THIRD_PARTY_NOTICES.md`.
- Runtime artifacts: `/home/hexx/F1_Optimization-/output/` (ignored).

Existing files to modify:

- `/home/hexx/F1_Optimization-/tyre/derivatives.py`: sums with nonzero initial tyre age, keeping old signatures compatible.
- `/home/hexx/F1_Optimization-/tyre/thermal.py`, `/home/hexx/F1_Optimization-/tyre/__init__.py`: shared clamps, explicit reference temperature, lazy plotting.
- `/home/hexx/F1_Optimization-/tyre/train.py`: provenance, schema version, seed and cwd-independent output root.
- `/home/hexx/F1_Optimization-/tyre/simulator.py`: later bridge old solvers/Monte Carlo to shared experiment/evaluation paths.
- `/home/hexx/F1_Optimization-/thanh_vien_1_algorithm_ga/src/tyre_model/pirelli_physics.py`: compatibility subclass of shared model.
- `/home/hexx/F1_Optimization-/thanh_vien_1_algorithm_ga/src/simulator/race_sim.py`: shared validation, rules and scoring.
- `/home/hexx/F1_Optimization-/thanh_vien_1_algorithm_ga/src/ga_strategy/operators.py`: per-run RNG, configurable repair/limits and ablation.
- `/home/hexx/F1_Optimization-/thanh_vien_1_algorithm_ga/src/ga_strategy/optimizer.py`: evaluator integration, RNG isolation, history/budgets and truthful warm-start accounting.
- `/home/hexx/F1_Optimization-/thanh_vien_1_algorithm_ga/src/benchmark/dp_solver.py`: shared rules and exact reference, including same-compound changes.
- `/home/hexx/F1_Optimization-/thanh_vien_1_algorithm_ga/src/benchmark/run_comparison.py`: real fixed-rate GA, general greedy, raw per-seed results and honest statistical outcomes.
- `/home/hexx/F1_Optimization-/thanh_vien_1_algorithm_ga/src/data/fastf1_loader.py`: optional telemetry path, cleaning and provenance in data phase.
- `/home/hexx/F1_Optimization-/thanh_vien_1_algorithm_ga/src/tyre_model/rcga_ensemble.py`: keep ensemble training optional; do not imply its hard-coded analytical prediction uses learned weights.
- Internal imports under `/home/hexx/F1_Optimization-/thanh_vien_1_algorithm_ga/src/`: package-relative; remove eager optional dependency imports.
- `/home/hexx/F1_Optimization-/thanh_vien_1_algorithm_ga/app.py`: legacy dashboard with selectable model profile, not the new UI.
- `/home/hexx/F1_Optimization-/README.md`, `/home/hexx/F1_Optimization-/DOCUMENTATION.md`, `/home/hexx/F1_Optimization-/.gitignore`: usable instructions/status and ignored generated artifacts.

No legacy source/model/benchmark deletion or relocation initially. Do not overwrite archived benchmark evidence when validating new code.

[Functions]

- `load_model_profile(profile_id, ...) -> ModelProfile` and `load_model_artifact(path, ...) -> ModelProfile` in `/home/hexx/F1_Optimization-/f1lab/config.py`: validated explicit profile selection; checksum/source metadata; no unknown-track fallback.
- `resolve_scenario(config) -> ResolvedScenario` in the same module: overrides, feasibility, immutable snapshot/hash (scenario phase).
- `validate_strategy(strategy, rules, ...)` in `/home/hexx/F1_Optimization-/f1lab/strategy/evaluators.py`: reject malformed data; distinguish hard violations and soft risk costs.
- `import_catalog(source_revision, refresh=False)` in `/home/hexx/F1_Optimization-/f1lab/tracks/importer.py`: all available valid maps, per-map failures and offline cache.
- `normalize_geojson(payload, overrides)` and `project_to_track(position, previous_s, geometry)` in `/home/hexx/F1_Optimization-/f1lab/tracks/geometry.py`: topology-preserving metre geometry, including overpasses.
- `build_speed_profile(track, vehicle, tyre, pace)` in `/home/hexx/F1_Optimization-/f1lab/physics/speed_profile.py`: lateral limit plus forward/backward acceleration/braking passes.
- `step_vehicle(state, action, environment, dt_s)` in `/home/hexx/F1_Optimization-/f1lab/physics/vehicle.py`: finite, deterministic dynamics with combined grip constraints.
- `generate_event_schedule(config, environment_seed)` in `/home/hexx/F1_Optimization-/f1lab/simulation/events.py`: common random scenarios.
- `expand_experiment(spec)`, `run_case(case)` in `/home/hexx/F1_Optimization-/f1lab/experiments/runner.py`: count/cost preview, reproducible execution and failure accounting.
- `summarize_results(...)`, `compare_paired(...)` in `/home/hexx/F1_Optimization-/f1lab/experiments/statistics.py`: CI, missing-pair diagnostics, all-zero differences, effect sizes and Holm correction; never fabricate p-values.
- `export_experiment(...)` in `/home/hexx/F1_Optimization-/f1lab/storage.py`: CSV/JSON/Parquet + complete config.
- `sampleReplayAtTime(...)` in `/home/hexx/F1_Optimization-/frontend/src/replay/playback.ts`: timestamp interpolation, lap wrapping, angle wrapping and frozen finished cars.

Modified existing functions: F1RaceSimulator.evaluate_strategy (validation/accounting parity); AdaptiveGAOptimizer.optimize (isolated RNG/config/history), warm_start_optimize (freeze history, continue tyre age, reduce only applicable pit cost); BellmanDPSolver.solve (same feasible set/config); StandardGAOptimizer.optimize (crossover, compound/structure mutation, elitism); run_greedy_heuristic (track/lap/rule aware); run_full_benchmark (raw data and non-fabricated inference); run_training_pipeline (provenance/output paths).

Removed behaviors, not abruptly removed public APIs: fabricated statistical fallback, global RNG reseeding in batch optimizers, unknown track silently mapped to Silverstone, hard-coded Monte Carlo contestants. Preserve compatibility aliases with documented semantics.

[Classes]

- AnalyticalTyreModel (`/home/hexx/F1_Optimization-/f1lab/models/tyre.py`): profile loading, prediction, closed sums/derivatives and temperature updates.
- AnalyticalEvaluator/StrategyEvaluator (`/home/hexx/F1_Optimization-/f1lab/strategy/evaluators.py`): evaluate, validation and capability declaration. TrackBasedEvaluator added with track phase.
- AnalyticalDPSolver (`/home/hexx/F1_Optimization-/f1lab/strategy/dp.py`): exact finite analytical problem with shared rules; reject infeasible problems explicitly.
- TrackCatalog (`/home/hexx/F1_Optimization-/f1lab/tracks/catalog.py`): list/get/refresh/validate.
- VehicleDynamics2D/PresetController: reset/step/act under physics paths above.
- RaceEngine/PitLaneManager: run/step/snapshot/apply_strategy_update and entry/service/exit under simulation paths above.
- ExperimentRunner/ExperimentStore/ReplayWriter/JobManager: plan/run/resume/cancel, persistence, chunks and lifecycle under paths above.
- Prefer composition and Protocol contracts over deep inheritance. Legacy PirelliPhysicsTyreModel, F1RaceSimulator, BellmanDPSolver remain compatibility adapters. RealValuedGATyreEnsemble remains optional and excluded from main claims until prediction uses trained models.

[Dependencies]

Reuse NumPy/SciPy/pandas/Matplotlib/seaborn/PyArrow and unittest. React 19/React DOM/TypeScript/Vite/lucide-react and FastAPI/Uvicorn/Pydantic are confirmed in the reference UI project. Separate core/web/data/legacy-ML/test groups. Use stdlib SQLite/multiprocessing/gzip/hashlib/urllib. No Supabase, SUMO, Torch, ONNX, 3D engine or new chart library initially. Export publication plots via Matplotlib; light interactive plots via React SVG/Canvas. Frontend utility tests can use node:test + tsx as in the reference repository.

Current environment: Python 3.14, Node 26; reference frontend declares Node 22. Validate package compatibility rather than assuming all old lower bounds work. Missing sklearn must not prevent analytical import/test; optional training should fail with an actionable message if invoked without its dependency.

[Testing]

- Preserve nominal Monza 4497.997 regression, but not as an expected value for a different fitted profile. Test multiple equal optima without unique-strategy assertions.
- New tests under `/home/hexx/F1_Optimization-/tests/`: test_config_profiles.py, test_evaluator_parity.py, test_optimizer_reproducibility.py, test_statistics.py, test_track_import.py, test_vehicle_physics.py, test_race_engine.py, test_safety_car_replanning.py, test_experiment_runner.py, test_storage_replay.py, test_api.py (create each when its feature is implemented).
- Add artifact coefficient-loading checks, cold/hot thermal parity, nonzero initial tyre age, malformed strategy rejection, repeated same-compound pit, configurable min stint/max stops/hard-soft cliff, DP vs exhaustive small cases, fast vs detailed accounting, and short/no-feasible races.
- Test isolated RNGs and sequential/parallel repeatability. Distinguish evaluation budget from elapsed runtime. Legacy operator calls may retain global RNG behavior for callers explicitly using random.seed; optimizers always pass their own RNG.
- SC tests: before/at/after planned pit, first/penultimate/finished lap, no past-state rewrite, retained tyre age, only applicable discount, traffic accounting and custom total laps.
- Stats: no invented significance, all-zero pairs, insufficient samples, non-finite inputs, missing/failed runs, ties and truthful denominators. Rank within comparable cohorts; normalize per-map ranks/gaps for cross-track summaries rather than averaging raw seconds.
- Physics: finite states, timestep-halving convergence, acceleration/braking/grip constraints, wear trade-off, no double-counted pit/fuel/degradation and evaluator residuals on held-out configurations.
- UI tests: play/pause/seek/speed/end/reset, whole-track/follow/2-4 synchronized cameras, resize/HiDPI, click leaderboard to select car, event jumps, no stale RAF/polling after unmount, offline map cache and persisted experiments.
- Arena comparison: fixed opponent roster and rotated grid; direct multi-candidate heats are roster-dependent, not independent observations. Use paired environment schedules. Separate tuning seeds/maps from evaluation seeds/maps.

[Implementation Order]

1. Save this approved plan; audit current tests and preserve legacy artifacts.
2. Phase 1: package/import cleanup, explicit profiles/provenance, shared thermal/derivative/model/evaluator/rules; synchronize DP, fix SGA/Greedy/statistics and isolate optimizer RNG; correct analytical SC accounting; add tests/CLI and document remaining limitations.
3. Phase 2: manifests, SQLite/artifacts, experiment expansion, paired seeds, two workers by default, CPU/BLAS limits, cancellation/resume, CI/export; usable from CLI before polished UI.
4. Phase 3: pin/import the MIT bacinger/f1-circuits catalog (40 entries observed during investigation), cache/validate geometry, direction/length/start/overpasses; estimated width/pit/racing lines labeled separately. Optional FastF1 traces are not exact centerlines. Synthetic profiles for uncalibrated maps must be explicit. Add configurable sandbox JSON, not a full editor.
5. Phase 4: speed envelope, planar vehicle physics, balanced/push/save controller, explicit grip/wear mapping, track-based evaluator/cache, Ghost runs and sampled telemetry. Trails/slip effects must reflect modeled states, not imply validated drift physics.
6. Phase 5: Arena, pit state machine, following/dirty air/overtaking/merge, SC/VSC and snapshot replanning; optional contact/off-track. Not a professional F1 collision/aero simulator.
7. Phase 6: local web API and React dashboard; Lab/Experiments/Models-Tracks/Results pages; Canvas replay with play/seek/speed, zoom/pan/minimap/follow/split, ghosts/trails/overlays and leaderboard. Keep MIT notices; do not copy auth/contest subsystems.
8. Phase 7: detailed experiment/run/car/lap/stint/event/generation tables, filters/sort/pagination/custom columns; convergence/distributions/deltas/wear/pit/speed/heatmaps/sensitivity/ablation/success plots and CSV/JSON/Parquet/SVG/PNG export. Replay selected/top runs on demand, not every frame of every batch.
9. Phase 8: smoke runs on Monza/Silverstone/another circuit, small default batch and explicit full-catalog cost preview, core/legacy/API/frontend tests/build, repeatability and documentation.

Completion tracking must distinguish implemented/tested features from planned ones. Do not describe the full lab as finished after only Phase 1.

## Implementation checkpoint — 2026-11-22

Implemented and validated in the first delivery:

- Installable analytical package, CLI, four explicit nominal/artifact profiles and detached configuration snapshots/hashes.
- Shared TV3 thermal/closed-sum functions, nonzero initial tyre age, strict strategy validation and independent fast/detailed accounting.
- Shared-rule exact analytical DP including same-compound new sets; legacy adapters retained.
- Fixed-rate variable-length SGA with real crossover, isolated per-optimizer RNG, evaluation budgets/history and adaptive/chaos/structural-mutation switches.
- SC immediate-box helper with immutable completed laps and one-boundary pit discount; scope limitations explicitly documented.
- Raw paired-seed benchmark, mean CI and honest Wilcoxon non-test/error/tie states; archived benchmark files untouched.
- Synthetic-training provenance and separate default artifact output; legacy Streamlit model/seed controls and AppTest smoke coverage.
- 30 new tests plus 48 legacy tests passing in this environment; wheel build and installed CLI from `/tmp` checked.

At the end of that first delivery, the remaining items were legacy migration, event/snapshot replanning, repair ablation, batch persistence, maps, physics and React UI. The following checkpoint supersedes that pending list.

## Integrated delivery checkpoint — 2026-11-23

Implemented:

- Batch Cartesian matrices, numeric scenario sweeps, independent optimizer/environment seed axes, named component ablations including genuine neutral-feasibility repair, and explicit replanning treatments. Five cost-preview presets ship for analytical comparison, ablation, all-40-map studies, fixed-field Arena and same-SC replanning.
- SQLite metadata with deterministically closed connections, single-coordinator process workers (spawn), bounded queue/work/BLAS, case-by-case statuses, cancellation/termination and resume. Numerical-source/model/map/preset/dependency fingerprints prevent mixed evidence after code changes; failed/interrupted/unexecuted samples remain visible.
- Failure-aware cohort summaries, seed-unit CI, paired deltas/effect sizes/Wilcoxon/Holm, tolerance ties and normalized cross-map ranks; no survivor-only ranking, raw cross-track time pooling or fabricated p-values. JSON/CSV/Parquet export includes full configuration/manifests; SVG/PNG publication plots use recorded measurements only.
- Pinned MIT bacinger/f1-circuits revision with raw source/license/checksums and **40 offline geometry caches**. Source-order/start/centerline accuracy remains unverified. Widths, pits and racing lines are explicitly estimated. Safe custom closed-polyline/GeoJSON sandbox JSON is accepted with forced synthetic provenance.
- Shared estimated force/grip/wear/fuel vehicle dynamics, periodic track-speed evaluator and fixed-step planar Ghost/Arena. Physical motion generates lap/finish times and telemetry; it is not lap-time animation. Dirty air/following/lateral passing, physical pit branch/service/merge, SC/VSC speed/order constraints, optional contact/off-track failures and quarter-lap checkpoint deltas are implemented at reduced-order fidelity.
- Snapshot suffix replanning retains actual current wear/age/fuel/progress and completed history, compares bounded alternatives using current observations and an explicit forecast, and never peeks at scheduled hidden flag end. It is not DAGA warm-population reuse or an exact physical reference.
- Local FastAPI job/catalog/track/experiment/replay/export/plot API with loopback/origin guards and no submitted-code execution. One launcher serves built React from the same local origin; the lab does not replace the DSH GUI.
- React dashboard: Lab, Experiments, Results, Models/Tracks; multi-car solver/manual pit plans, pace/line presets, detached math/vehicle overrides, browser presets/import/export; real Canvas replay play/pause/seek/speed, pan/zoom/minimap/follow, 1–4 synchronized cameras, checkpoint timing tower, events and bounded on-demand persisted replay chunks; detailed customizable/searchable/sortable/paginated tables and scientific plots.
- Standalone legacy simulator now delegates common scoring/DP/GA instead of maintaining divergent numerical logic; configurable paired analytical Monte Carlo is explicitly pit-cost-only. FastF1 loader is optional/lazy, mock-tested, reports filters/provenance and missing pit-loss evidence honestly.
- Installable numerical wheel includes cached tracks/presets and runs outside the source checkout. The web frontend/launcher is delivered in this source checkout; runtime dependency lock and npm lock are included. Original model and benchmark artifacts remain unchanged.

Verification checkpoints are recorded rather than assumed:

- Lead integrated Python run: **128 core/integration tests + 48 legacy tests passed**; subsequent targeted tests cover additional final UI/API refinements.
- Owned physics suite: **25 tests passed** including timestep halving, power-limited/impossible vehicle configurations, Ghost independence, mixed-line Arena SC order, physical pit accounting, snapshot immutability and tight-corner route adherence.
- Final all-map physical smoke (generic synthetic model, balanced/center, 3 laps Soft2/Medium1): **40/40 finished, zero route-excursion ticks**, maximum absolute lateral offset about **0.0591 m**. Fast-evaluator residual is **9.314% mean / 11.216% maximum absolute** in this exact small study; this is not predictive accuracy, held-out calibration or a global bound.
- Real-browser tests exercise default three-car optimization→dynamics→persistent replay, four synchronized cameras, play/pause/seek, actual matrix preview/run→results, archive chunk seeking, catalog search and mobile width without JavaScript errors. Frontend unit/type/build reports are documented in the final handoff.
- Real process runs verify sequential/parallel repeatability, prestart/inflight cancellation/resume, fixed-field Arena rotations, and SC-with/without-replan on the same schedule. A tested replan case found **no improvement** and is reported as such; deterministic small samples do not justify significance claims.

### Deliberate scientific and extension limits

The approved **local optimization lab** is implemented, not a professional racing/game simulator. It remains dry-only, reduced-order and uncalibrated; no true tyre-core thermal/CFD/contact impulse model, surveyed pits/centerlines, full Trackmania drift physics, arbitrary Python controller editor, 3D, graphical track editor or validated real-race prediction is claimed. Pace is currently per car (not an independent per-stint pace optimizer). Snapshot continuation/replanning is in-process; experiment resume restarts interrupted cases, not a mid-tick cross-process race restore. Full dynamics optimize with a surrogate and validate chosen plans afterwards, not full-engine fitness for every GA chromosome. These limits are explicit in [physics_model.md](docs/physics_model.md) and [experiment_protocol.md](docs/experiment_protocol.md), rather than hidden as finished research capabilities.

Start with `.venv/bin/python scripts/run_lab.py --build`; use `--port 8001` when 8000 is occupied. See [README.md](README.md) for reproducible commands and experiment interpretation.

## User-directed viewer and campaign revision — 2026-11-24

The user rejected the card-heavy four-page dashboard after seeing it. The revised
acceptance criteria supersede that visual design:

1. **Race Viewer:** one dominant large race canvas and a compact right-hand race
   order/selected-car configuration panel. No permanent wide navigation sidebar,
   marketing intro, left setup column or below-fold dashboard cards. Session,
   candidate, model/map and preset controls move to drawers/secondary tabs. Cars
   adapt the actual MIT TrafficJudge body/window/light renderer with correct
   forward heading; they are not the previous rectangular glyphs. Whole-track
   and close follow views remain selectable, default presentation emphasizes
   watching the cars. Recorded versus next-run configuration remains explicit.
2. **Analysis:** consolidate all numerical tables, cohort-filtered plots,
   comparisons, provenance and exports into the second main page.
3. **Full Experiments:** orchestrate a declared sequence of reference, tuning,
   ablation, sensitivity, physical validation, Arena/SC and disjoint-seed holdout
   stages, ending in stored reports. Longer studies mean more meaningful paired
   replicates/maps/budgets, not sleeps or unlimited compute. Preview exposes
   unique cases, work/car-step bounds and a hard wall-time/worker budget.
4. **Portable/Kaggle execution:** prepare deterministic paired shards,
   allowlisted source/config/map snapshots, notebook/kernel metadata and an
   idempotent fingerprint-validating collector. Preparation is not submission.
   Never store account tokens in source, notebooks, UI or logs. Credentials
   exposed in chat must be revoked/replaced outside chat; no remote submission
   is performed without working private credentials and an agreed quota/budget.
   Shards do not rotate accounts or evade platform compute limits.
5. Validate the redesigned desktop/mobile viewer with screenshots, actual car
   replay/config controls, end-to-end local campaign smoke, source bundle
   portability, missing/duplicate/mismatched shard collection, deadline/resume,
   secret/symlink exclusions, existing Python regressions and npm tests/build.

Implementation scopes: frontend teammate owns `frontend/`; experiments teammate
owns `f1lab/campaigns/`, `configs/campaigns/`, campaign tests and remote execution
documentation; Lead owns HTTP/CLI integration, browser validation, packaging,
hand-off and final review. This is an explicitly authorized implementation
revision, not a return to the old planning-only step.

### Revision verification checkpoint

- Viewer-first layout implemented with exactly three primary navigation entries,
  a 1290×773 race canvas at 1600×1000 browser viewport, right timing/config panel,
  TrafficJudge body/window/lights adaptation, drawer configuration and explicit
  recorded-versus-next-run values. Desktop/mobile and actual replay screenshots
  were inspected; no horizontal overflow at 390px.
- Frontend **43 tests, typecheck and production build passed**. Browser end-to-end
  tests exercised three-car physics/replay, play/pause/seek, custom matrix→Analysis,
  models drawer, saved replay chunks, and campaign→stage Analysis with no JS errors.
- Campaign smoke executes **14/14 valid cases across seven real stages**. Research
  preview is **612 cases / 218,210 estimated work / 4-hour aggregate wall cap**;
  extended is **3,172 cases / 886,370 work / 12-hour cap**. These larger studies
  have not been fully executed; caps are not duration predictions.
- **141 core/integration Python tests plus 48 legacy tests passed** in the final
  release run. Nine campaign tests include real spawn workers, deadline/resume,
  paired shard partitioning, fresh portable source execution and strict collection.
  Independent tests execute two actual local portable shards, partial/missing
  collection, full collection, repeat ingestion, tampered evidence rejection and
  monotonic resume without duplicate samples.
- Prepared research kit with three compute shards is generated locally under
  `output/kaggle/research-kit.zip`; no credentials are embedded and no Kaggle jobs
  were authenticated, uploaded or submitted. Credentials exposed in chat must be
  revoked/replaced privately before any future remote actions. No account quota
  circumvention is implemented or implied.

Scientific boundaries from the earlier checkpoint remain: dry reduced-order
uncalibrated dynamics, physical optimization via a distinct surrogate, estimated
map/pit/vehicle data and no general proof of DAGA superiority. Longer computation
adds declared observations rather than manufacturing significance.
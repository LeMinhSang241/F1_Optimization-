# Lab integration contract (updated 2026-11-24)

## Viewer-first revision

The user superseded the four-page dashboard layout: exactly three primary pages,
**Race Viewer**, **Analysis**, **Full Experiments**. Race Viewer is a large single
race canvas with a right-hand timing/selected-car configuration panel; setup,
garage and model/track editors live in drawers or secondary tabs, not persistent
left cards. Vehicle bodies adapt the actual MIT TrafficJudge rounded-body,
windows and light renderer with correct heading, rather than block car glyphs.
Analysis consolidates numerical tables and plots; Full Experiments orchestrates
bounded end-to-end study stages, not artificial delays or unbounded jobs.

Campaign HTTP contract (Lead owns):

- `GET /api/campaigns/presets -> {presets:[{id,spec}],remote_submission_enabled:false}`
- `POST /api/campaigns/preview {spec:{preset:"smoke"|"research"|"extended",budget?:{...}}} -> plan`
- `POST /api/campaigns {spec,workers} -> {job_id,campaign_id}`; identical deterministic ID supports resume, concurrent duplicates rejected.
- `GET /api/campaigns -> {campaigns:[...]}`; `GET /api/campaigns/{id} -> report`.
- `POST /api/campaigns/kaggle/prepare {spec,shards} -> {bundle_id,download_url,campaign_id,submitted:false}`.
- `GET /api/campaigns/kaggle/bundles/{bundle_id} -> zip`.

`plan_campaign(spec)` returns campaign/config/plan/source hashes, stages, total
runs/evaluations/car-step estimates, wall-time/work budgets and warnings.
`run_campaign(spec,root,...,campaign_id=None,workers=2)` reuses persisted experiment
runner stages with failure-aware reporting and cancellation/resume.
Kaggle bundles are allowlisted source/notebook/metadata only, no credentials,
private files, output, git history or automatic remote submission. New secrets
must be configured outside chat/source and platform quota reviewed before remote
execution. Sharding is not account rotation or quota evasion.

---

This contract coordinates the approved remaining implementation. Public data is JSON with SI units. Existing analytical APIs/regression tests remain compatible. Use snake_case at the HTTP boundary. No submitted-code execution or account system.

## Scenario and car input

`scenario`: `{model_profile: "legacy_monza", model_mode: "full_2d", race_mode: "ghost", track_id: "monza", total_laps: 5, temperature_c: 30, environment_seed: 42, pit_loss_s: null, timestep_s: 0.05, sample_interval_s: 0.5, max_time_s: null, dirty_air: true, collisions: false, off_track: false, random_sc: false, events: [], vehicle: {}, rules: {min_stops: 1, max_stops: 3, min_stint_length: 1, min_compounds: 2}}`.

Engine must validate finite/ranged input. `events` are `{kind: "sc"|"vsc"|"temperature", start_s: number, duration_s: number, temperature_c?: number}`. Completed histories and tyre age do not reset on replanning. Event schedule is independent of roster and optimizer RNG. Model parameters/time coefficients are never silently treated as physical grip parameters.

`cars`: `[{id: "daga-balanced", name: "DAGA / balanced", color: "#55dfb5", strategy: [["Soft",2],["Medium",3]], pace: "balanced"|"push"|"save", racing_line: "center"|"balanced"|"late_apex", replan: false}]`.

## Python interfaces

- `TrackCatalog(root=None).list_tracks() -> list[dict]`, `.get_track(track_id) -> TrackGeometry`; `.to_dict()` on geometry serializes id/name/length_m/points/width_m/pit_path/provenance. Track importer pins upstream revision/checksums; offline catalog works out of the box. Unsupported maps fail explicitly.
- `TrackBasedEvaluator` in `f1lab/strategy/track_evaluator.py` accepts `track`, `tyre_model`, `total_laps`, `pit_loss`, `rules`, `pace`, `vehicle`, `racing_line` with keyword arguments. Match analytical evaluator's `evaluate_strategy(strategy,detailed=False)->(score,details)`, `stint_time`, `snapshot`, `safe_limits`, `tyre_model`, `total_laps`, `rules`; `capabilities.exact_reference_available` false (unless expressly proven for its subset).
- `RaceEngine(scenario: dict, track=None).run(cars: list[dict], progress_callback=None, cancel_check=None) -> dict` in `f1lab/simulation/engine.py`.
- `expand_experiment(spec: dict) -> dict` returns `{cases: list[dict], total_runs, warnings, estimated_evaluations}`; reject excessive/unvalidated matrices before running.
- `run_case(case: dict) -> dict` in `f1lab/experiments/runner.py` does optimization/evaluation (and optional full simulation). Case input: `{id, scenario, solver: "daga"|"sga"|"greedy"|"dp", pace, racing_line, optimizer_seed, environment_seed, optimizer: {population: 20, generations: 10, evaluation_budget: null, adaptive: true, chaos: true, split_merge: true}, ablation: {}, replay: false}`. Matrix spec supports `scenarios` (list), `solvers`, `paces`, `racing_lines`, `optimizer_seeds`, `environment_seeds`, `sweep` (dot-path scenario overrides), `ablations` (named configs), `optimizer`, `replay_policy` and limits.
- `ExperimentStore(root)` storage owned by experiments implementer: `create_experiment(spec,plan)->id`, `save_run(experiment_id,result)`, `get_experiment(id)`, `list_experiments()`, `list_runs(id)`, `save_artifact(id,name,payload)`, `read_artifact(id,name)`, `export_experiment(id,format)->Path`. All writes atomic/single-coordinator where needed. Safe IDs/path traversal guards.
- `ExperimentRunner(store, workers=2).run(spec, experiment_id=None, progress_callback=None, cancel_check=None)->dict`; coordinator persists statuses/progress and supports resume. No SQLite writes from worker processes. API executes runner in a managed thread and runner uses bounded process workers. Cancellation records unstarted/interrupted cases and does not publish partial artifacts as complete.

## Run result

At minimum `{id, status: "completed"|"invalid"|"dnf"|"failed"|"cancelled"|"interrupted", solver, pace, racing_line, track_id, model_profile, model_mode, optimizer_seed, environment_seed, cohort_id, config_hash, strategy, race_time_s, objective_value, runtime_s, evaluation_count, optimality_gap_pct: null|number, reference_type, violations: [], history: {}, lap_records: [], stint_records: [], events: [], manifest: {}, error: null|string}`. Full replay optional at `replay`. Failure/timeouts must not silently disappear. Manifests include effective scenario, profiles, dependency/code revision, seeds, map/model checksums. Statistics groups only comparable cohorts and marks incomplete groups ineligible for mean-time ranking.

## Race/replay result

`{schema_version: 1, model_mode: "full_2d", race_mode, track: {id,name,length_m,points:[[x_m,y_m]],width_m,pit_path,provenance}, frames: [{time_s,cars:[{id,name?,color?,x_m,y_m,heading_rad,speed_mps,lap,progress_m,compound,tyre_age_laps,wear,grip,pit_state,status,rank,gap_s,slip_rad}]}], leaderboard:[{id,name,color,status,race_time_s,completed_laps,stops,compound,violations:[]}], lap_records: [], stint_records: [], events:[{time_s,kind,car_id?,lap?,message?,...}], diagnostics: {}, configuration: {scenario,cars}, summary: {}}`.

Replay uses timestamp interpolation (heading shortest angle). Real simulation time and optimization time are separate. A finished car freezes. Renderer never calculates race results. Pit path geometry can be estimated but is labelled. Ghost is independent of other cars and order; Arena is roster/grid dependent.

## HTTP API (Lead owns)

All under `/api`:

- `GET /health -> {status,version}`
- `GET /catalog -> {tracks,models,pace_presets,racing_lines,defaults,capabilities}`; model snapshots include provenance and editable compound parameters.
- `GET /tracks/{id} -> track geometry`
- `POST /lab/run {scenario,cars,optimizer?} -> {job_id}`; optional cars with `solver` and no strategy are resolved by Lead before engine; explicit strategies validated.
- `POST /experiments/preview {spec} -> plan without full cases (count/warnings/preview first cases)`
- `POST /experiments {spec,workers?:2} -> {job_id,experiment_id}`
- `GET /jobs -> {jobs:[...]}`; `GET /jobs/{id} -> {id,kind,status,progress,created_at,error,result?,experiment_id?}`
- `POST /jobs/{id}/cancel -> job status`
- `GET /experiments -> {experiments:[...]}`
- `GET /experiments/{id} -> {experiment,runs,summary,comparisons}`
- `POST /experiments/{id}/resume -> {job_id,experiment_id}`
- `GET /experiments/{id}/export?format=csv|json|parquet -> download`
- `GET /experiments/{id}/plot?kind=...&format=svg|png -> image`
- `GET /experiments/{id}/runs/{run_id} -> run result (optional replay data)`
- `GET /lab/runs -> {runs:[{id,created_at,track_id,race_mode,total_laps,...}]}`
- `GET /lab/runs/{id} -> complete replay result`; `?frames=false` reads header/manifest only (`frames: []`) for on-demand chunk loading.
- `GET /lab/runs/{id}/chunks/{index} -> {schema_version,index,frames}` from atomic, checksummed gzip persistence.
- `GET /lab/runs/{id}/export -> complete replay JSON download`
- `POST /tracks/validate -> validated synthetic geometry` from a GeoJSON Feature or `{name,points,width_m}`; return stored in scenario.track_geometry for custom sandbox runs.

Physical pit semantics: `pit_service_s` is stationary service hold (default 2.5s); `pit_loss_s` is accepted as its legacy alias in full_2d only, NOT additional total lap loss. Analytical/track_based `pit_loss_s` is scalar incremental loss. Full physical solver surrogate estimates branch traversal + stop/start + service minus bypass time. Expose this distinction in UI and manifests. `physics_repair=false` removes gradient-based allocation and guided initialization but retains neutral legal-feasibility repair.

Serve built React assets from same local backend. Default lab URL http://127.0.0.1:8000 (do not replace DSH GUI at :3080). No auth; loopback-only guard, trusted-local-only and no permissive wildcard CORS. Useful validation errors include field context. Default frontend polls jobs with cleanup and shows progress/cancel/errors. Persistent history via output/lab.

## Ownership

Physics teammate: `f1lab/tracks/`, `f1lab/physics/`, `f1lab/simulation/`, `f1lab/strategy/track_evaluator.py`, `data/tracks/`, `configs/vehicle_presets.json`, `configs/pace_presets.json`, physics/map tests, `docs/physics_model.md`, third-party map notice draft.

Experiments teammate: `f1lab/storage.py`, `f1lab/replay.py`, `f1lab/experiments/{runner,statistics,plots}.py`, experiment/store tests, `configs/experiments/`, `docs/experiment_protocol.md`.

Frontend teammate: `frontend/` only. Read reference source/license directly first.

Lead: backend, launcher, package/CLI/integration adapters, docs/README/plan, existing numerical code if needed, final integration/test/build/review. Do not edit another scope without messaging and coordinating first.

When contract changes, report exact changes to Lead promptly. Prefer implemented tested core functionality to placeholder breadth; explicitly document scientific limits.

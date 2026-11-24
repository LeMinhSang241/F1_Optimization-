# Reproducible experiment protocol

## Callable interfaces

All public payloads are finite JSON using SI units. Existing phase-1 numerical APIs are preserved.

```python
expand_experiment(spec: dict) -> dict
run_case(case: dict) -> dict
ExperimentRunner(store, workers=2).run(
    spec, experiment_id=None, progress_callback=None, cancel_check=None
) -> dict
ExperimentStore(root).create_experiment(spec, plan) -> str
store.save_run(experiment_id, result)
store.get_experiment(experiment_id) -> dict
store.list_experiments() -> list[dict]
store.list_runs(experiment_id) -> list[dict]
store.get_run(experiment_id, run_id) -> dict
store.update_experiment(experiment_id, *, status=None, progress=None, error=None)
store.save_artifact(experiment_id, name, payload) -> Path
store.read_artifact(experiment_id, name) -> dict | list | str | bytes
store.export_experiment(experiment_id, format="json") -> Path
summarize_samples(values, confidence=.95) -> dict
compare_paired(left, right, *, alternative="two-sided", tolerance=1e-9) -> dict
summarize_results(results, *, cases=None, confidence=.95, tolerance=1e-9) -> dict
compare_runs(results, *, cases=None, confidence=.95, tolerance=1e-9,
             alternative="two-sided") -> list[dict]
holm_adjust(p_values) -> list[float | None]
render_plot(results, kind="distribution", format="svg", *, cases=None) -> bytes
plot_experiment(store, experiment_id, kind="distribution", format="svg") -> Path
ReplayWriter(root, chunk_size=500).write(replay) -> dict
ReplayReader(root).manifest() -> dict
ReplayReader(root).read_chunk(index) -> dict
ReplayReader(root).read() -> dict
sample_replay_at_time(replay, time_s) -> dict
```

The store has no mandatory web dependency. Workers import physics/solver adapters only at execution; planning resolves models and map provenance and validates engine resource bounds before launch. Process execution from a script requires the normal `if __name__ == "__main__":` guard because workers use **spawn**, not unsafe fork from a web thread. Notebook/interactive launch should use the CLI or API instead.

## Matrix and budgets

`scenarios`, `solvers`, `paces`, `racing_lines`, `optimizer_seeds`, `environment_seeds`, `replanning`, named `ablations`, and `sweep` choices are crossed. A sweep maps dot-path scenario fields to lists, for example `{"temperature_c":[25,35], "model_overrides.compounds.Soft.d1":[.02,.04]}`. An optional `scenario.` prefix is accepted. Sweeps never execute code. Unknown optimizer/top-level keys, duplicates, malformed rules, non-finite values, unknown maps, invalid physical resource bounds, infeasible races and excessive matrices fail before worker launch.

An ablation is `{"name":"no_chaos","optimizer":{"chaos":false}}`; flat optimizer switches are also accepted. `physics_repair:false` genuinely disables guided initialization and inner guided repair in crossover/mutation as well as the final gradient-guided repair; neutral feasibility repair is still necessary and disclosed. `{"name":"with_replanning","replan":true}` changes policy without changing the environment cohort. SGA has fixed settings and ignores DAGA-specific switches by design; meaningful component ablations should select DAGA only.

Default limits are **500 runs / 2,000,000 estimated work units**; absolute caps are 10,000 / 100,000,000. GA cost counts strategy evaluations (whole populations within budget), plus final detailed evaluation; DP contributes a conservative `24*laps²*(max_stops+1)` work bound, **not equivalent GA evaluations**. Full-engine car steps and runtime are separate from optimizer evaluations; resource validation bounds each race but does not predict wall time. The default worker count is two, at most min(32, CPUs); scheduling has no more than `workers` futures outstanding. BLAS/OpenMP threads are limited to one in workers, including loaded pools when optional threadpoolctl is present.

Planning returns full deterministic cases, count, warnings, estimated work, model snapshots/map provenance and an execution fingerprint. API previews can omit the full cases. Run IDs derive from resolved case configuration; repeatability assertions compare strategies, scores and history, **not runtime**. All presets are cost-preview-first:

- `configs/experiments/quick_compare.json`: analytical DAGA/SGA/greedy/exact-DP paired reference.
- `configs/experiments/ablation.json`: paired five-component DAGA study.
- `configs/experiments/full_catalog.json`: all 40 pinned offline maps, 360 track-surrogate cases, explicit synthetic generic model.
- `configs/experiments/arena_paired.json`: five-lap candidate versus fixed two-car field, all three grid rotations.
- `configs/experiments/replanning.json`: same explicit SC schedule with/without snapshot suffix optimization.

The analytical model only represents balanced pace/center line and static conditions; unsupported events/physical controls fail explicitly. DP outside analytical returns an **invalid** run, never an exact physical reference. Track-based scheduled events are rejected; full-2D optimizes a static speed-envelope surrogate then runs the physical engine. `optimizer_objective_value`, `optimizer_runtime_s`, `simulation_runtime_s`, actual `race_time_s`/`objective_value`, and `surrogate_residual_s` remain separate. A full-2D `pit_service_s` (or legacy `pit_loss_s`) is stationary service hold plus physically integrated lane transit; analytical/track-based fixed `pit_loss_s` is a total scalar loss. These semantics are recorded, not conflated.

## Paired experimental design

A cohort fixes the entire scenario, model/map, rules, vehicle, physical settings, event protocol and opponent roster, excluding optimizer/environment seeds and the explicit replanning treatment. Treatments distinguish solver, pace, line, full optimizer config, ablation and policy. Do not average raw seconds across maps/scenario sweeps. Cross-cohort summaries contain normalized within-cohort ranks/relative time gaps only, with common coverage required.

Arena requires explicit `scenario.reference_field` of fixed valid strategy cars and `grid_rotation` boolean. Every candidate is run **separately** against this field with engine ID `candidate`, independent of solver labels. Grid offset is `environment_seed % (field_size+1)`, rotating the complete roster identically for paired candidates. Original field, realized order, complete leaderboard and schedule are retained. Candidate outcome is scored, not opponent outcome. Outcomes remain roster-dependent; this is not a direct multi-candidate heat. Arena without the fixed-field protocol is rejected rather than silently treated as Ghost. Use a balanced count of all grid positions; a seed label that repeats a rotation is not a new independent grid observation.

Keep tuning seeds/maps separate from evaluation seeds/maps. Explicit deterministic schedules and optimizer seeds are not evidence that real environments were sampled. Generic physical mappings/map widths/racing lines/pits are estimated, not professional F1 calibration. Analytical `t_base/d1/d2` are never used directly as physical grip or added time penalties; physical model provenance states the mapping.

## Persistence, cancellation and recovery

One coordinator writes SQLite; children never open the store. Every write is a transaction; connections are closed deterministically. Artifacts are fsynced to content-addressed files then registered by checksum, so interrupted publication cannot damage a previously complete version. IDs reject path traversal, and resolved paths cannot escape the store through symlinks. A POSIX flock prevents two coordinators resuming the same experiment concurrently and is released on crash.

`progress_callback` gets `{experiment_id,total,finished,completed,failed,invalid,dnf,cancelled,interrupted,running,pending}` (final update also status). Cancellation is polled while awaiting workers. Unstarted cases become cancelled and executing cases interrupted; worker processes are terminated/joined before returning. Neither an interrupted replay nor a partial output is labelled completed. Every case remains in the denominator. Resume skips completed/invalid/DNF/failed cases, retries only unstarted/cancelled/interrupted cases and retains successful measurements exactly. Persisted spec/case plan and numerical-source/model/map/Python/dependency fingerprints must match; changed code or coefficients require a new experiment instead of mixed evidence. The fingerprint includes vehicle/pace preset JSON and actual map geometry/width/pit snapshots, not just git revision/provenance. Each worker captures its numerical-source hash before/after its trial. Mid-run source mutation or a final source/plan mismatch persistently excludes measured runs, marks the experiment failed, and suppresses rankings/inference even when API/export recompute summaries later.

Unexpected exceptions are failed trials with type/message/traceback; validation is invalid. Non-finite/unserializable backend output becomes a serializable failed record. A candidate `model_route_excursion` event marks a completed physical trial invalid with `physical_route_excursion`, even when off-track DNF is disabled; raw finish time/diagnostics are retained. Opponent-only excursion diagnostics do not falsely mark the candidate. Checkpoint crossing records are retained per candidate. A computed analytical objective beating its declared exact DP reference beyond1e-8 seconds is an explicit invalid reference violation, with signed raw gap preserved rather than clipped. No fake race time or fabricated p-value is used to conceal failures. An experiment may finish execution with failed cases; its `status=completed` does **not** mean all cases succeeded (`summary.complete` distinguishes this).

## Denominators and uncertainty

Always pass `cases=experiment["plan"]["cases"]` when summarizing. Without cases the requested count can only be inferred from observed rows and the output warns explicitly. Requested, executed, successful, failed, not-executed, cancelled, interrupted, invalid, DNF, missing and pending counts are separate. A nominally completed row with non-finite time or violations is not successful. `failed_count` includes failed/invalid/DNF/interrupted, whereas `unsuccessful_count` also includes requested-but-unexecuted work. Do not interpret survivor means as overall performance: any incomplete treatment makes the entire cohort ineligible for mean-time ranking.

Successful-only mean/std/median/p5/p95/best are descriptive. Confidence intervals use Student-t sampling-unit means, not every repeated seed label:

- Deterministic analytical/static Ghost: average repeated environment labels for each optimizer seed; a deterministic DP/greedy baseline has effective n=1 and no CI.
- Stochastic physical environment protocol: average optimizer replicates within each environment and use environment blocks.
- Fixed deterministic Arena rotation: unique positions are a finite design, not IID environments; show descriptive deltas, **no inferential CI/p-value**.
- Incomplete groups: successful-only descriptive values remain visible, but no CI/rank is published.

`sample_count` is the recorded successful count, `independent_sample_count` and `sampling_unit` state the inference unit. Singleton CI is null. Success-rate Wilson intervals are explicitly descriptive and depend on a binomial assumption, not validated model uncertainty.

Paired comparisons match both optimizer and environment seeds. Missing/failed pair details remain in output; no p-value is computed for an incomplete design. Wilcoxon two-sided is default; all-zero/tolerance-equal differences and insufficient samples are auditable non-test states with `p_value:null`. Positive delta means left slower. Mean/median differences, paired CI, win/tie counts and signed-rank biserial effect are retained. Test calculation errors/warnings are recorded, never converted into significance. Holm correction covers only actually tested comparisons in the returned experiment family. Ties within 1e-9 seconds share mean rank; the tolerance is explicit. Sampling CIs and p-values do **not** quantify model discrepancy, map uncertainty, external physical validity or generalization.

## Replays, export and figures

Replay writes validate finite payload/timestamps, gzip chunks at up to10,000 frames per chunk and publish the complete manifest last. Each chunk has checksum/frame-count/time range. Readers verify checksums; interrupted generations are not discoverable as complete manifests. Timestamp interpolation uses shortest-angle heading and frozen finished cars; results/leaderboards are never calculated by the renderer.

`replay_policy` supports `none`, `all`, `selected` (`run_ids`), and `top` (`count` per cohort). Normal batches disable frame retention in the engine. Top policy performs a deterministic extra pass for selected successful physical winners; it does not replace the measured optimization run and reports rerun runtime/error if the measured time is not reproduced. Replays are not optimizer samples. Frame retention/work remain bounded by engine limits. For broad studies choose none, then rerun selected cases.

JSON export includes complete experiment/spec/plan/runs/summary/comparisons. CSV and optional PyArrow Parquet include nested fields as canonical JSON per run and write a full `.manifest.json` sidecar. Export names include a content snapshot hash so data and sidecar generations cannot be mismatched by a concurrent resume; heterogeneous Parquet columns use the union of all run fields, including error/replay/checkpoint fields appearing only in later rows. Missing PyArrow/Matplotlib raises an actionable error instead of an empty success. Plots return SVG/PNG and support distribution, convergence, paired_delta, success, runtime, wear, pit, speed, lap_time, cumulative_delta, heatmap, sensitivity and ablation. They separate cohorts, show completion denominators, use actual stored telemetry and leave missing measurements blank. Sensitivity uses actual numeric sweep values and holds other varying fields fixed; heatmaps retain solver/pace/line/ablation/budget/policy facets. At most40 cohort panels/10,000 input runs are accepted per figure. Optional telemetry not retained is explicitly unavailable, never synthesized.

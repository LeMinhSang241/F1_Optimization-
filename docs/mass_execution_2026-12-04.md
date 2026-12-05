# Mass simulation local — predeclared execution log, 2026-12-04

## Scope and locked source

Requested actual local experiments, not Kaggle preparation. Numerical checkout:
branch `feat/hoan-thien-simu`, starting revision
`8825737` (full commit retained in every run manifest). Numerical/campaign source
fingerprint at launch:
`47fc93604531202d91205d3b723be59078c1399e5e56bed1817cb241fced685d`.
No model/solver/engine/preset source changes while these campaigns execute.
Analysis and predeclaration scripts under `scripts/`, docs, tests and input JSON
under ignored `output/` do not alter this frozen scientific source.

Machine at launch:16 logical CPUs,15.7GB RAM (~10GB available),~828GB free disk.
CPU processes are `nice -n10`, one OpenBLAS/OMP/MKL thread per worker. Main study
uses6workers, supplement2workers: total8 bounded workers, not unrestricted CPU
fanout. Both have finite12-hour active-wall caps; these are maximum budgets,
not execution-time predictions. Parent planning/coordinator overhead is recorded
separately from actual per-trial optimizer/simulation runtime.

## Declared campaigns actually launched

| Study | Campaign ID | Planned unique cases | Work estimate | Full-2D step bound |
|---|---|---:|---:|---:|
| Existing extended breadth | campaign-3ae9c08dd48a536ffdedf3fb |3172|886370|33856000|
| Full-distance relevance supplement | campaign-940778c81bae4f7dc552df0f |5976|7053990|198720000|

**9148 cases are planned, not automatically completed or valid.** Authoritative
progress/failure accounting is persisted in the campaign stores, not this log.
Source/plan manifests and independent requested denominators remain intact.

Outputs and input spec:

- `output/mass_simulation/2026-12-04/campaigns/<campaign_id>/`
- `output/mass_simulation/2026-12-04/full_distance_study.json`
- `output/mass_simulation/2026-12-04/full_distance_plan.json`
- Final result JSON names: `extended-result.json`, `full-distance-result.json`.

Full-distance supplement is prepared reproducibly by
`scripts/prepare_mass_study.py` before launch. Do not regenerate/rewrite it while
it executes. One-shot status: `python scripts/check_mass_progress.py`.

## Why a supplement rather than merely more short runs

Five-lap default races have only480 legal plans under default min-stint1/stop1..3
rules and cannot reach nominal tyre-life cliffs. Greedy repeats under different
seed/budget labels are deterministic controls, not extra independent evidence.
The extended study is useful breadth/robustness evidence, not sufficient alone
for claims about long race pit optimization. Detailed independent read-only
review: [design audit](mass_study_design_review.md).

The supplement predeclares:

- 52/53-lap analytical problems across2profiles ×3temperatures ×3pit losses;
  exact DP/greedy references and matched DAGA/SGA budgets100/400/1200 with20seeds.
- 30-seed component ablation on two full-distance nominal analytical problems.
-30-lap track study on4maps ×3temperatures ×2pit losses ×3paces ×3solvers ×10seeds.
-30-lap force-integrated study on4maps ×2temperatures ×2service holds ×3paces
  ×3solvers ×6optimizer seeds, never treating deterministic seed labels as IID
  physical environments.
- Paired SC decisions at600/1500s; extra late SC/VSC at2600s with20/60s duration.
  These are explicit timing stress tests, not randomly sampled real incidents.
- Fixed-field30-lap Arena with balanced3grid positions.
- Disjoint-map/disjoint-seed physical holdout on Spa/Suzuka/RedBullRing. Its
  built-in random events are early-clock events, **not race-wide incident models**.

Hard-cliff rules are explicit in the supplement so headline fastest-valid timing
is not silently conflated with a configurable soft risk penalty. `pit_service_s`
2.5/12 is stationary hold, not incremental full pit-loss measurement;12s is a
stress condition. Real physical μ/life/aero remain estimated, not calibrated.

## Analysis protocol

Report by stage/comparable cohort, not one pooled winner. Preserve actual counts
completed/invalid/DNF/failed/cancelled/missing. Keep objective/race time, solver
runtime, simulator runtime and coordinator overhead distinct. DP is an exact
analytical reference only for identical model/scenario/rules; join that reference
by effective configuration, not unmatched seed labels or track name alone.

Paired comparisons use same optimizer/environment schedule. Average optimizer
replicates within independent stochastic environment blocks; deterministic grid
rotations and repeated greedy seeds are descriptive designs, not additional IID
samples. Report effect size, uncertainty, ties, multiple comparisons and budget
saturation even if DAGA does not win. SGA effective fixed settings are disclosed
rather than inferring them from ignored requested adaptive flags.

Full-physics conclusions need residuals against the surrogate and a same-plan
`.05` versus `.025` timestep audit for representative long/worn/hot cells.
`scripts/check_mass_numerics.py` prepares this post-study check without new
optimization. Differences near observed numerical sensitivity are unresolved,
not definitive solver superiority. No real-world generalization claim follows
from more synthetic simulations.

## Current execution, not final results

Both campaigns were started as managed background jobs. Final conclusions and
plots must be generated from completed persisted evidence. A planning preview,
allocated wall cap, process exit0 or UI success is not a substitute for checking
`summary.complete`, raw statuses, stage membership, source identity and validity.
No remote authentication, Kaggle job, quota usage or supplied secret was used.

## Post-completion addendum — 2026-12-05

Both studies are terminal. Extended: 3.172/3.172. Full-distance: 5.976/5.976.
Failed/invalid/DNF/missing are 0 in both. Full-distance active wall time is
14,133.3 s (about 3 h 56 min); extended active wall time is 1,993.9 s (about
33 min). Calendar elapsed for full-distance is about 22.3 h because the
machine/process was interrupted and resumed at checkpoints 5,303, 5,466 and
5,612 completed cases. Resume used
the existing SQLite store and campaign ID; completed cases were preserved. The
campaign manifest therefore lists several documentation/tooling revisions, while
source fingerprint `47fc9360...` and numerical implementation fingerprint
`a48604d5...` remained unchanged. See
[run completion log](run_completion_2026-12-05.md) and
[final results](report_final_results_2026-12-05.md).

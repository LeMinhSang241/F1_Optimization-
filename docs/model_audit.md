# Model integration audit

The analytical foundation below is preserved. The checkout now also implements
multi-track physical dynamics, Ghost/Arena, local batch persistence/API and React
replay/results. Those are explicitly estimated separate models, **not** evidence
that every analytical time coefficient has a physically calibrated equivalent.
See [physics model](physics_model.md), [experiment protocol](experiment_protocol.md)
and [implementation checkpoints](../implementation_plan.md). Phase-1 verification
numbers below are historical checkpoints, not the final integrated test count.

## Single numerical path

| Responsibility | Implementation | Validation |
| --- | --- | --- |
| Explicit profiles/artifacts | `/home/hexx/F1_Optimization-/f1lab/config.py` | actual fitted coefficient loading, file checksum, global parameters |
| Profile/rule validation | `/home/hexx/F1_Optimization-/f1lab/schemas.py` | finite numbers, positive integer laps, invalid inputs |
| Tyre prediction and sums | `/home/hexx/F1_Optimization-/f1lab/models/tyre.py` + `/home/hexx/F1_Optimization-/tyre/derivatives.py` | independent lap loop vs closed sum, nonzero initial tyre age |
| Thermal coefficients | `/home/hexx/F1_Optimization-/tyre/thermal.py` | nominal/hot/cold parity across model paths |
| Validation and objective | `/home/hexx/F1_Optimization-/f1lab/strategy/evaluators.py` | fast/detailed total, lap/pit/traffic accounting |
| Exact analytical reference | `/home/hexx/F1_Optimization-/f1lab/strategy/dp.py` | exhaustive small cases, hard/soft cliff, same-compound changes |
| GA randomness/budget | `/home/hexx/F1_Optimization-/thanh_vien_1_algorithm_ga/src/ga_strategy/optimizer.py` | global RNG unchanged, threaded vs serial equivalence, evaluation counts |
| Statistical inference | `/home/hexx/F1_Optimization-/f1lab/experiments/statistics.py` | ties, singleton, failed test, nonfinite/missing pairs |

## Profiles are deliberately not silently merged

- `legacy_monza`: nominal coefficients, 53 laps, pit 23.2s, fuel 0.058,
  track 0.022, reference temperature 30°C. Preserves 4497.997s regression.
- `legacy_silverstone`: nominal TV1 coefficients, 52 laps, pit 21.5s,
  fuel 0.062, track 0.025, reference 28°C.
- `artifact_monza` and `artifact_silverstone`: load parameters from
  `/home/hexx/F1_Optimization-/tyre/models/tyre_params_monza.json` and
  `/home/hexx/F1_Optimization-/tyre/models/tyre_params_silverstone.json`.
  Silverstone artifact keeps pit 25s/fuel 0.060/track 0.024.
  Existing artifacts remain `legacy_unverified`: a good fit metric does not
  prove a real-world data source.
- New outputs of `/home/hexx/F1_Optimization-/tyre/train.py` are labeled
  `synthetic_fit` and record generator seed/configuration and fitter settings.
  Training defaults to `/home/hexx/F1_Optimization-/output/training/`, never
  overwrites archived model evidence by default.

The low-level TV3 thermal helper retains its historical 42°C default for API
compatibility. All new profile-driven paths pass the profile reference
temperature explicitly (Monza 30°C, Silverstone 28°C), never rely on that
low-level default. Cold coefficient floors are now shared between paths.

Packaged nominal catalog is
`/home/hexx/F1_Optimization-/f1lab/data/model_profiles.json`, not a cwd-relative
config file, so editable/wheel installation works outside the repository.

## Exactness and objective semantics

The analytical evaluator sums base + quadratic degradation + fuel - track
evolution, then adds pit and fixed per-stop traffic. The latter is **not**
dirty-air physics. `running_time` excludes pit/traffic; `race_time` includes
them; `objective_value` includes rule/cliff costs. Historical `pure_race_time`
retains its old meaning (race time before objective penalties).

`lap_times` contains running times only. `lap_records` explicitly assigns pit
and traffic to the outgoing stint's final lap; cumulative time reconciles with
race time. Detailed scoring independently loops over predictions rather than
reusing the closed-form score, so parity tests can actually catch discrepancies.

Minimum stint, stop range, minimum distinct compounds, adjacent same-compound
new-set changes, cliff mode and penalty coefficients are explicit RuleConfig.
Malformed lengths/compounds raise errors; structurally valid infeasible plans
receive violation labels and penalties. Soft-cliff excess is a disclosed risk
cost, not a legal violation. Hard cliff excludes excess from the DP domain.

DP enumerates legal stint transitions and returns the optimal **feasible
analytical** objective. It is not the minimum over arbitrarily invalid plans
with configurable finite penalties, and it is not a reference for Arena or a
future physical model. Several compound/stint orderings can tie. Linear fuel
and track terms summed over all race laps do not depend on stint ordering;
the analytical model therefore cannot demonstrate genuine undercut/traffic
effects by itself.

## Baselines and ablation

StandardGAOptimizer now uses fixed rates (Pc=0.8/Pm=0.15), variable 1/2/3-stop
initialization, crossover, mutation and elitism. It shares operators and
physics-aware repair with DAGA; this is disclosed, **not** presented as an
independent textbook GA with all heuristics removed. DAGA adds weighted
initialization, adaptive rates and diversity-triggered mutation boosts.

Ablation switches now include adaptive cooling, chaos, structural mutation and
`physics_repair`. Disabling repair guidance bypasses inner crossover/mutation
heuristics, uses uniform initialization and neutral random legal lap allocation;
required feasibility repair remains. The manifest labels `neutral_feasibility`
versus `gradient_guided`. Batch matrices cross these treatments with seed,
pace/line and explicit snapshot replanning while preserving cohort identities.
Both solvers report actual fitness evaluation counts; raw results contain
strategy, score, validity, history, runtime and paired seed. No outcome is
declared statistically significant merely because a test ran successfully.

## SC helper: corrected accounting, limited scope

`warm_start_optimize` freezes the compound and tyre age of every completed
lap. At a scheduled pit boundary, service has not yet happened, so the current
pit opportunity can be discounted. Only the applicable boundary receives the
discount; prior/future stops and traffic retain their actual costs.

It compares sampled immediate-box suffixes against the existing stay-out
plan with the shared evaluator. It does **not** claim full warm-population
reuse, globally optimal stay-out replanning, actual race snapshots, SC speed
limits, field bunching or a persistent event schedule. Those require the
planned race engine. Its scope is serialized as
`immediate_box_vs_existing_stay_plan`.

## Legacy compatibility and data bridge

[Standalone simulator](../tyre/simulator.py) now delegates model/rules/evaluation,
DP and GA to the shared numerical core, preserving legacy return facades.
Monte Carlo accepts configurable contestants and common pre-generated lap-window
schedules. Its limited analytical SC pit-cost-only assumption is labelled;
it is not physical field dynamics. Full physical paired experiments use the
new runner and engine instead. The optional FastF1 loader cleans pit/flag/outlier
rows with an explicit report and records insufficient pit-loss evidence rather
than silently returning 22 seconds; [data-source notes](data_sources.md) describe
mock-tested versus actual-data capabilities.

WLS fitting still uses clipped unconstrained normal-equation coefficients,
not an exact constrained least-squares solver. Physical interpretation and
real-data calibration of coefficients remain future validation work. The
legacy ensemble predictor is analytical and does not use learned weights;
sklearn is loaded only if training models are requested.

## Verification checkpoint

- 30 new analytical/configuration/CLI/statistics/reproducibility/training/UI
  tests and 48 existing tests passed in the current environment.
- Optional Streamlit was installed locally and AppTest exercised both nominal
  Monza and fitted-artifact Silverstone selection and optimization.
- Editable install and wheel build succeeded. Installed CLI was executed from
  `/tmp`, including loading a newly generated synthetic-fit artifact.
- Archived files under `/home/hexx/F1_Optimization-/models/`,
  `/home/hexx/F1_Optimization-/tyre/models/` and
  `/home/hexx/F1_Optimization-/thanh_vien_1_algorithm_ga/data/` were not changed.
- The historical test suite contains hardware-sensitive timing assertions;
  passing here is not a portable real-time performance guarantee.

### Fresh paired benchmark smoke results

Ten seeds per GA, population 60, generations 50 (3,000 fitness evaluations per
run), default shared rules, static dry analytical conditions:

| Profile | Exact analytical reference | SGA mean | DAGA mean | Invalid runs |
| --- | ---: | ---: | ---: | ---: |
| legacy_monza | 4497.997s | 4497.997s | 4497.997s | 0 / 20 |
| artifact_silverstone | 4827.5185775s | 4827.5185775s | 4827.5185775s | 0 / 20 |

Both comparisons have differences within numerical tie tolerance; Wilcoxon is
reported as `not_tested`, `p_value=null`, not as evidence that DAGA outperforms
the corrected SGA. This small static objective is easy for both solvers at
this budget. Meaningful differentiation needs the planned budget sweeps,
ablations, broader profiles and validated dynamic conditions, not a deliberately
restricted baseline.

Raw outputs (generated locally, ignored by git):
`/home/hexx/F1_Optimization-/output/phase1/monza_10seeds.json` and
`/home/hexx/F1_Optimization-/output/phase1/silverstone_10seeds.json`.
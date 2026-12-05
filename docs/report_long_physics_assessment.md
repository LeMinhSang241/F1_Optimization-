# Thirty-lap physical validation: completed-stage assessment

> **Historical snapshot (2026-12-05).** Stage này nay đã nằm trong campaign
> terminal 5.976/5.976. Số liệu cuối ở
> [`report_final_results_2026-12-05.md`](report_final_results_2026-12-05.md).

Assessment date:2026-12-05. This document inspects the terminal `long_physics_validation` stage only. The parent campaign was still running at the snapshot. No solver, simulation, model/preset edit or historical output replacement was performed. The earlier4,656-case completed analytical/surrogate snapshot remains unchanged.

Machine-readable evidence: [physical_assessment.json](../output/report_review/2026-12-04/physical_assessment.json). Parent study: `campaign-940778c81bae4f7dc552df0f`; terminal stage experiment: `exp-a3f852acf68b498f9074f98c3fca6173`.

## Decision for the report

This stage materially strengthens **model-internal strategy relevance** compared with five-lap testing: tyre wear, stop count, temperature, pace and pit-service costs now interact over30laps. It also supplies a more important negative conclusion: **neither DAGA nor SGA dominates reliably across physical conditions, and their small timing margins are often numerically unresolved**. It still supplies no telemetry calibration or proof of a best real-world F1 strategy.

For a30-page report, use this stage for3–4substantive results/discussion pages: complete validation/coverage, stop/pace/service trade-offs, surrogate-to-engine rank reversals and timestep-resolution limitations. Do not inflate it into864independent physical environments or add dozens of nearly identical screenshots.

## Complete denominator and provenance

| Item | Verified value |
|---|---:|
| Requested / observed / unique rows |864/864/864 |
| Completed rule-valid rows |864 |
| Failed / invalid / DNF / missing |0/0/0/0 |
| Candidate route-excursion events |0 |
| Nonzero objective penalties |0 |
| Numerical before/after hash mismatches |0 |
| Declared case/config hash mismatches |0 |
| Maps |Monza, Silverstone, Bahrain, Barcelona |
| Temperatures |30C,50C |
| Stationary pit-service hold |2.5s,12s |
| Paces |balanced, push, save |
| Solvers |DAGA, SGA, fixed medium/hard repaired baseline |
| Optimizer seed labels |6per solver/condition |
| Environment seed labels |1static environment |
| Base scenario cohorts |16map×temperature×service combinations |
| Same-pace comparison cells |48 |

Each cell contains3solvers×6optimizer seeds=18trials. The fixed baseline ignores optimizer seed, so its6rows are repeated controls rather than independent stochastic replications. Cell mean-rank counts are finite-design summaries, not48randomly sampled circuits or inferential tests.

Campaign source fingerprint is `47fc93604531202d91205d3b723be59078c1399e5e56bed1817cb241fced685d`; all864rows use numerical implementation `a48604d57fc02cc42d5af5e186588599a030d4162528553087a94e9aa50018d8`. The stage uses hard cliffs, minimum three-lap stints, at most three stops,30laps, dt0.05s, population20and400initial optimizer evaluations. Since all penalties arezero, raw finish-time and objective rankings coincide here.

## DAGA versus SGA: condition-dependent, not a universal winner

Comparing engine mean race time at the **same map, temperature, service hold and pace** gives:

| Map | DAGA faster cells | SGA faster cells | Tied cells | Range of DAGA−SGA cell mean delta |
|---|---:|---:|---:|---:|
| Bahrain |4|8|0|−0.7512to+1.9936s |
| Barcelona |5|7|0|−1.3716to+3.1074s |
| Monza |5|6|1|−1.0025to+3.3162s |
| Silverstone |7|5|0|−1.6774to+3.3814s |
| **Declared design total** |**21**|**26**|**1**|Not a pooled race-time ranking |

Positive delta means DAGA is slower. There are13/48cells with absolute mean gap below0.1s, and32/48below1s. These descriptive counts must not be interpreted as a binomial significance test over IIDmaps. BothGAs beat the fixed baseline mean in all48same-pace cells; that baseline is the predefined medium/hard repaired plan, not an optimal deterministic racing policy.

A raw `min()` tie-breaker would label the tied cell as one solver's “win,” producing a misleading22-versus26count. The actual tolerance-aware result is21DAGA wins,26SGA wins and1tie. Read the stored paired comparisons/seed effects before making any inferential claim. This assessment computes no new p-values and does not declare the unfinished full campaign's final multiplicity family.

## Surrogate-to-engine rankings reverse in six cells

The optimizer chooses strategies using the independent periodic speed-envelope surrogate; the final physical engine includes standing start, force-limited control, wear/fuel evolution and explicit pit-state transit. Sixof48cells reverse the DAGA-versus-SGA ordering when switching from surrogate mean to actual engine mean:

| Map | C | Service hold | Pace | Surrogate DAGA−SGA | Engine DAGA−SGA |
|---|---:|---:|---|---:|---:|
| Bahrain |30|12s|balanced |−0.07542s |+0.00863s |
| Bahrain |30|12s|push |−0.00263s |+0.03148s |
| Bahrain |50|12s|balanced |+0.07841s |−0.12677s |
| Barcelona |30|12s|push |−0.16584s |+0.07310s |
| Silverstone |30|2.5s|push |+0.00734s |−0.10001s |
| Silverstone |30|12s|balanced |+0.01367s |−0.03333s |

Allsixengine reversal margins are at most0.1268s. These are useful evidence that surrogate ranking is not guaranteed to transfer, but **not numerically robust evidence favoring the new winner**. Show them in a paired surrogate-delta versus engine-delta scatter with a zero line, explicit cell labels and a caution about timestep sensitivity. Do not present them as exact physical optimization gaps.

## Approximation discrepancy is substantial

Ranges below are over the declared solver/temperature/service/pace cells **within each map**, not pooled cross-map average race times. Percent denominator is the surrogate time.

| Map | Mean engine-minus-surrogate discrepancy by cell | Relative discrepancy |
|---|---:|---:|
| Bahrain |337.87–374.63s |8.99–12.09% |
| Barcelona |252.27–276.03s |7.47–9.81% |
| Monza |288.50–317.57s |8.91–11.47% |
| Silverstone |308.67–330.63s |7.71–9.45% |

The discrepancy is hundreds of seconds over30laps, while most solver-to-solver margins are sub-second. This is not a statistical inconsistency: comparison inside one deterministic engine can still be reproducible even when the surrogate is biased. It is an applicability limitation. Neither discrepancy nor excellent route tracking measures agreement with actual F1 telemetry.

## The longer race activates meaningful modeled trade-offs

Use paired factor changes only at matched remaining settings/solver/seed; the figures below describe the declared finite design and are not globally pooled causal estimates for real circuits. The optimizer is rerun for each factor level, so the change includes strategy response, not solely the mechanical direct effect.

- **Temperature30→50C:** all432matched factor pairs become slower, by122.59–265.22s.127/432change stop count; most changed plans add stops, with one3→2case. This is a genuine modeled wear/grip/strategy response absent from many five-lap tests.
- **Stationary service2.5→12s:** all432matched pairs become slower, by9.25–39.95s;118/432reduce stop count. The specified value is service hold, not a scalar total pit loss. Transit and acceleration remain physically integrated.
- **Balanced→push:** all288matched pairs become faster, by50.24–115.05s;56/288add stops. Do not recommend push unconditionally: the current dry estimated model, allowed rules, reliability assumptions and limited race horizon create that outcome.
- **Balanced→save:** all288matched pairs become slower, by208.84–360.89s;57/288reduce stops and2/288increase stops. Saving tyres is modeled, but not enough here to offset its lower pace.

Across all288rows per solver: DAGA uses1/2/3stops in32/138/118trials; SGA20/129/139; the fixed baseline remains1stop in288/288. Mean final tyre wear per cell ranges approximately0.137–0.682across the declared configurations. Unlike the five-lapdomain,30laps now exposes a substantive tyre/pace/stop allocation tension. Final wear is just the final stint's state; do not infer maximum whole-race wear from it.

## Timestep audit limits the precision of physical ranking

The independently generated [timestep audit](../output/report_review/2026-12-04/timestep-audit.json) reruns12recordedfixed strategies atdt0.025sagainst theirdt0.05soutputs. It is **not another12solverreplicates**, not a physical calibration dataset and not an errorbound for every map/plan/event condition. Maximum observed absolute finish-time change is4.3743s, approximately0.124%in its largest example.

Elevenof the12corresponding same-condition DAGA−SGA mean gaps are no larger than twice that condition's observed fixed-strategy timestep change. This is a descriptive resolution warning, not a certified uncertainty interval; both candidate strategies would need the finer-step comparison to establish ranking stability. The onegap above that heuristic threshold is not automatically “validated.” No extrapolation to unsampled service12s,savepace,SC orArena conditions is justified.

Therefore avoid claiming a robust≤3.38sDAGA/SGAphysical advantage from these dt0.05sruns alone. Stronger findings are the larger designed-factor responses, successful route/rule completion, lack of universal solver dominance and the need to verify surrogate ranking transfer.

## Recommended four primary report items

1. **Coverage and validity table:**864planned/observed/valid,16scenario cohorts,48same-pace cells,6optimizer seeds,1environment,0route failures. Keep repeated baseline controls explicit.
2. **Within-map factor/strategy figure:**stop-count distribution versus temperature and service, faceted bypace; no pooling rawseconds across circuits. Pair this with cellwise finish-time responses.
3. **Surrogate–engine ranking-transfer plot:**eachsame-conditionDAGA−SGAdelta plotted on the twoaxes; highlight sixnear-zero reversals with numerical-resolution caution. Separate a residual-by-map/pace panel from optimizer gaps.
4. **Timestep-versus-solver-margin table:**12fixed-planchecks, observed changes, comparison margins and explicit “not a universal error bound.” This prevents a falseprecision narrative.

Supplement these with the already completed52/53-lap analytical matchedDPgap and budget/ablation figures. The analytical and surrogate results answer optimization questions; physical results answer model-internal transfer/control questions. Keep the finalSC/Arena/holdout stages pending until their terminal reports exist. A credible30-page conclusion is conditional methodological success plus quantified limitations—not DAGA winning every race and not realF1strategy validation.

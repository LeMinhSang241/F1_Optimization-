# Assessment: report sufficiency and completed experimental evidence

> **Historical snapshot (2026-12-04).** Tài liệu này chỉ đánh giá extended
> campaign. Full-distance nay đã terminal 5.976/5.976; kết quả hợp nhất ở
> [`report_final_results_2026-12-05.md`](report_final_results_2026-12-05.md).

Date: 2026-12-04. Scope: the supplied original LaTeX report and **completed extended campaign only**. The larger long-distance supplemental campaign was still running when this snapshot was written; it is now terminal. No interim supplemental observations are counted as final evidence. No optimizer, physics simulation, source or preset was changed or rerun for this assessment. The frozen analysis helper was executed once on the final extended result.

## Executive decision

**Enough material for a rigorous30-page course/research-methods report: yes, after restructuring and correcting claim scope. Enough evidence for a calibrated real-F1 strategy recommendation or a universal DAGA-superiority claim: no.**

The defensible contribution is a transparent model, exact reference for a declared analytical subset, fair stochastic solver comparisons, robust reproducibility/persistence and a multi-map surrogate/full-2D experimental system. Negative findings—small-domain saturation, unchanged ablations, rare SC policy updates, baseline wins in Arena and model discrepancy—are substantive results, not filler. More thousands of repeated short-race rows do not solve the real-data calibration limitation.

The original report's conclusion already correctly says that a fair baseline can match DAGA and that nominal-model evidence does not establish real racing optimality. Keep that epistemic restraint. The new completed campaign does not overturn it: it evaluates a materially different5-lap, population20, budgeted, generic-physics protocol, not the original53/52-lap population60 nominal analytical protocol.

## Inputs actually inspected

- Original report [main.tex](../output/report_review/2026-12-04/report_original/main.tex): abstract, formulation, methodology, experiments, limitations, conclusion and appendices, including [conclusion](../output/report_review/2026-12-04/report_original/main.tex#L365-L394).
- Original [restricted benchmark table](../output/report_review/2026-12-04/report_original/tables/tab_bench_old.tex), [corrected benchmark table](../output/report_review/2026-12-04/report_original/tables/tab_bench_new.tex), [runtime table](../output/report_review/2026-12-04/report_original/tables/tab_runtime.tex), [SC table](../output/report_review/2026-12-04/report_original/tables/tab_sc.tex), [temperature table](../output/report_review/2026-12-04/report_original/tables/tab_temp.tex), [fidelity table](../output/report_review/2026-12-04/report_original/tables/tab_fidelity.tex) and [real-data refit table](../output/report_review/2026-12-04/report_original/tables/tab_refit.tex).
- Completed [extended-result.json](../output/mass_simulation/2026-12-04/extended-result.json), including persisted full plan, cases, measured rows and final summaries.
- Frozen [analysis helper](../scripts/analyze_mass_results.py), run with this final result only; outputs are in [extended analysis](../output/report_review/2026-12-04/extended_analysis/analysis.md).
- Independent integrity/design checks are recorded in [verified assessment facts](../output/report_review/2026-12-04/extended_analysis/verified_assessment_facts.json).

The supplied extracted original report contains21files: LaTeX/classes/bibliography,14tables and twofigures. The reproducibility section references a table-generation script and underlying data package, but neither a `reproduce/` directory nor those raw/clean telemetry inputs are present in this extracted report. Its real-lap numbers are therefore **reported historical evidence requiring provenance verification**, not measurements independently revalidated by this assessment. Another reviewer can verify those data separately; new synthetic campaign runs do not validate the old telemetry claims.

## Completed extended campaign: integrity and denominators

| Check | Verified result |
|---|---|
| Campaign | `campaign-3ae9c08dd48a536ffdedf3fb` |
| Status | completed; all3,172requested rows present and successful |
| Unique runIDs |3,172; no duplicate, missing or foreign IDs |
| Model modes |4analytical;2,144track-surrogate;1,024full-2D |
| Cohorts |34distinct comparable scenarios |
| Failed/invalid/DNF/missing |0/0/0/0 |
| Candidate route-excursion events |0 |
| Full-2D checkpoint records missing |0 |
| Recorded code revision |`88257372e059370a6eaaf4dab83dac6056a55817` for all3,172rows |
| Numerical implementation |Onehash; before/after mismatch0 |
| Declared case/config hash mismatch |0 |
| Evaluator snapshot/hash mismatch |0 |
| Holdout overlap with all other development stages |No optimizer-seed, environment-seed or map overlap |
| Pipeline active wall elapsed |1,993.943seconds, about33.23minutes; not CPUtime |

Dependencies recorded consistently: project0.2.0, NumPy2.5.5, SciPy1.18.1, Matplotlib3.11.2. Git dirty state changed during execution:133rowsfalse,3,039rowstrue. This is explainable by separate audit/analysis files outside the numerical source snapshot; the actual numerical fingerprints and cases remained identical. Do not equate any dirty flag with altered model coefficients, and do not omit the flag in provenance.

### Metadata caveat in this analysis invocation

The final `run_campaign` result has its campaign source fingerprint at `plan.source_fingerprint`, not at the result's top level. The frozen helper currently reads the top-level field for CSV source labels. Therefore [campaigns.csv](../output/report_review/2026-12-04/extended_analysis/campaigns.csv) has an empty source-fingerprint cell, even though the full plan contains the valid source hash `47fc93604531202d91205d3b723be59078c1399e5e56bed1817cb241fced685d`. Its input-file SHA256 is present. This is an analysis-header fallback limitation, **not missing underlying source evidence**. The independent facts JSON records the correct plan source. Prefer the sibling campaign `report.json`, which includes the top-level fingerprint, for future cross-campaign joins; a separately tested helper fallback may read the plan field. Do not silently rewrite the existing exported CSV or infer an unverified run from that empty display cell.

## What the actual completed results support

### 1. Complete run accounting, not3,172independent observations

All eight stages completed: reference4, tuning960, ablation800, sensitivity384, physical validation120, Arena72, replanning256, holdout576. This is strong software execution evidence. It is not3,172independent physical environments. Greedy contributes578rows but44unique effective deterministic problems;534rows repeat unused optimizer/budget labels. Keep trial counts and report unique inference units separately.

Within stochastic SC groups, the statistical helper averages optimizer repetitions within environments. Replanning uses32environment units, not128independent units per policy. Holdout uses eightenvironment units per map, not64. Static Arena rotations use threefinite designed positions and do not get IID p-values. All global cross-cohort rank fields are null because no single treatment covers every analytical/surrogate/physical/event cohort. Do not replace these nulls by zeros or claim an overall champion.

### 2. Short-race optimizer-budget saturation is a genuine result

The ten-map tuning stage completed960/960valid rows. Each GA has160matched map/seed pairs per budget. Increasing budget200to600produced **identical final strategy and time in all160pairs for DAGA and all160pairs for SGA**. DAGA reached its final best in generation1for130/160and by generation2for all160; SGA did so in generation1for110/160and by generation3for all160.

The five-lap domain has only480legal strategies under these rules, and a longest legal stint of fourlaps versus generic life scales22/35/48. This shows early saturation of this declared task, not global optimality and not irrelevance of search on full-distance problems. Budget600is not another independent replication of the exactsame outcome. Final DAGA/SGA comparisons can be descriptive: per-map DAGA minus SGA mean−0.4962to−0.99575seconds, roughly−0.1043%to−0.1929%; no new universal statistical claim is warranted.

### 3. Ablation supports a negative adaptivity finding on this short task

Across tenmaps, baseline versus no_adaptive, no_chaos and no_split_merge gives exactties for all16seed pairs per map. Observed rate histories confirm the adaptive switch and chaos switch actually changed their intended mechanisms; the lack of endpoint change is not simply an unexecuted flag. Removing guided initialization/repair changes results slightly—the largest per-cohort mean difference is about0.764seconds—but no corresponding contrast survives the helper's declared campaign-wide Holm family.

This supports: “Adaptive/chaotic/structural-mutation switches did not improve the final objective on these small five-lap tasks.” It does not support: “Adaptivity never helps,” or “each component has been independently proven necessary.” Neutral-guidance ablation changes both initialization and inner/final repair; SGA shares guided repair with DAGA. Requested SGA adaptive/chaos metadata is not effective configuration; use observed histories and the fixed implementation configuration in methods.

### 4. No matched GA exact-reference evidence yet in extended

The exact-reference table contains onlyfourmatched analytical rows: twoDP and twofixed baseline rows. Monza20lap DP1679.745seconds versus fixed baseline1688.805seconds; Silverstone20lap DP1834.5843seconds versus1841.572seconds. There is no DAGA/SGA exact-reference row in this campaign. Do not assign their five-lap physical/surrogate output a gap against these twenty-lap analytical values.

The long-distance supplemental study is intended to address this, but is stillrunning. Do not count it as complete, quote its aggregate winner or treat partially executed rows as the final denominator. When completed, join DP by exact effective evaluator snapshot and source identity, not merely track name; deterministic DP need not share every stochastic optimizer-seed label. Preserve signed negative-reference violations and do not invent a paired significance test against a replicated constant.

### 5. Corrected significance is not evidence that DAGA beats SGA

For each quantity separately, the helper's deduplicated family contains592distinct cohort/treatment/evidence contrasts,417with numeric p-values. It adjusts campaign-wide familywise error after removing repeated stage/campaign views of the same evidence. There are120Holm-adjustedsignificant contrasts per quantity, **all DAGA versus the fixed greedy control**. They are not120independent algorithm discoveries: repeated budget/ablation configurations create related contrasts.

DAGA versus SGA has **zero Holm-significant contrasts** in tuning, sensitivity, physical validation and holdout under this declared family. Raw p-values can be smaller; they cannot be selectively substituted for the corrected family to improve the narrative. The reported95%difference CIs are pointwise sampling intervals, not simultaneous familywise intervals; a CI excluding zero alongside a nonsignificant Holm test is not a contradiction. State the correction family and primary endpoint before interpreting results.

Physical static validation DAGA minus SGA descriptive means range−0.4740to−0.9740seconds per map over eightoptimizer seeds. Holdout results use eightSC environment units per map:

| Held-out map | DAGA minus SGA mean delta | Environment units | Holm conclusion |
|---|---:|---:|---|
| Spa |−1.03553s |8|No adjusted significance |
| Suzuka |−0.12126s |8|No adjusted significance |
| Red Bull Ring |−0.43709s |8|No adjusted significance |

These are useful model-conditioned effects, not proof of equivalence or real-world improvement. “No significant difference” does not establish the algorithms equivalent; a genuine equivalence claim needs predeclared practical margins and an appropriate design/test.

### 6. SC policy benefit is rare and uncertain here

The128replan-enabled trials generated128decisions but onlyfouractual strategy updates, with12,576additional suffix evaluations.124trials did not update. The fourbeneficial rawpairs all belong to **oneof32environment blocks**;31blocks tie. Mean replan minus committed finish-time delta is−0.23890seconds,95%CI[−0.72614,+0.24834], campaign-family Holm p1.0. No worse rawpair was observed in this particular panel.

Use this as a rare-opportunity/negative result: “The bounded observed-state suffix policy usually retained the baseline plan and did not demonstrate robust average improvement on the declared early stochastic-flag schedules.” Do not label it GA warm-start, claim universal milliseconds response from old analytical timings, or hide the additional policy evaluations. The bounded suffix planner and the original analytical helper are different algorithms.

### 7. Arena reverses the simple baseline ranking

Across the threefixed grid positions with a fixed reference field, greedy's mean finish time is about1.6223seconds faster than DAGA's; DAGA is about3.3382seconds faster than SGA. These are descriptive finite-design contrasts without inferential p-values/CIs. This directly cautions against selling speed-envelope surrogate quality as a universal physical/Arena ranking. Show the fixed roster, grid, actual finish results and number of successful cars—not only a favorable Ghost result.

### 8. Surrogate versus engine discrepancy is much larger than small optimizer deltas

In five-lap static physical validation, engine minus surrogate group-mean residuals are roughly47.36–64.24seconds for DAGA/SGA, approximately9.59–12.08%of surrogate time. In held-out flagged races DAGA group means are approximately60.92–74.63seconds,12.09–15.64%. These comparisons mix expected missing standing-start/SC/interaction/pit-state effects with approximation error; they are **not residuals against real telemetry**.

This does not invalidate within-engine paired timing, but warns against claiming real physical precision from0.1%optimizer differences. Fixed-timestep numerical convergence on the same long-race plan is still needed before treating sub-second full-2D deltas as robust. Small earlier smoke-convergence checks do not automatically bound long-distance/controller/event error. Current successful route tracking is verification, not calibration.

## What to retain, rewrite, quarantine or remove from the original report

| Material | Decision | Reason/action |
|---|---|---|
| Closed-form model and mathematical derivation |Keep, tighten |Transparent analytical benchmark; specify which terms are assumptions, not fitted physics |
| ExactDP benchmark |Keep for declared subset |Match rules/same-compound feasibility/temperature/profile/stop bounds; avoid a unique ordered optimum claim |
| Original restricted-SGA benchmark and its tiny p-value |Quarantine as historical fairness counterexample |It compares unequal feasible spaces; not primary evidence of adaptivity superiority |
| Fair corrected benchmark and all-ties result |Keep prominently |Scientifically valuable negative result; retain exact protocol and evidence provenance |
| New completed3172-case study |Add as a separate protocol |New model modes/maps/budgets/distances, not a direct rerun of the old benchmark |
| Old fixedSGA configuration row |Rewrite |Old “no crossover”restrictedbaseline differs from current fixed-rate, variable-length SGA with real crossover |
| GA warm-start SC narrative |Rewrite/split |Current engine policy is bounded suffix search; old analytical immediate-box helper and its frozen-state semantics must be described separately |
| Old runtime milliseconds |Keep only with archived command/machine/source/protocol, otherwise remove precision |They cannot be compared directly to multi-worker pipeline walltime or new policy cost |
| “Fitted from official FastF1”headline |Rewrite |Nominal/synthetic-fit optimization coefficients are not verified real calibration; actual cleaning/fitting provenance must accompany any telemetry claim |
| Real-lap bias/RMSE/refit table |Conditional retain as fidelity check |Require original data, cleaning funnel, command and source provenance; label in-sample refit and observed-data gaps |
| Synthetic-fit highR² |Retain as parameter-recovery unit experiment only |Not evidence of prediction on real data |
| Qualitative replay screenshots |Small supporting role |They explain the interface/model, not constitute numerical validation or fill results pages |
| New engine residual/invalid/holdout tables |Add |Exposes applicability limits and proper independent units |
| Long-distance supplemental results |Pending |Incorporate only after terminal report, full requested denominator and matched reference joins exist |

### Specific consistency fixes needed before submission

1. Abstract says data were used to construct the model, while the data section admits shipped coefficients were fit on simulated laps and nominal values drive optimization. State the precise role of observed data in one consistent sentence.
2. The formulation calls beyond-life stints both infeasible and penalized; choose explicit hardversussoft semantics and makeDP/GA domains identical.
3. OriginalDP recursion forbids same-compound tyre changes and describes max2stops, while corrected/current protocols may permit them and max3stops. Present each protocol accurately; do not call mismatched domains exact comparisons.
4. The table of current package/configuration objects mixes historical and current implementations. Separate archivedP1/P2analytical code from current physical/campaign system, with immutable revision IDs and effective configuration.
5. The report's SC method claims a short genetic warm-start; current suffix policy uses deterministic candidate search, while the analytical helper has a narrower immediate-box-versus-existing-plan scope. Update text, pseudocode and diagram labels consistently.
6. Corrected benchmark all-ties, new short-race small deltas, and unfinished long-race results must not be collapsed into one statement about alladaptiveGAs. Each belongs to a distinct declared endpoint/protocol.
7. Clear data provenance is required for the real-lap table, especially absentMonzaSoft laps,51observed versus53modeled laps, changing pit-loss definitions, and in-sample versus held-out calibration. The extended synthetic campaigns do not repair those gaps.
8. Reproducibility appendix references absent extracted files/branch-based code. Package the actual scripts/row-level results/manifests needed for the final paper; branch names alone are not immutable provenance.

## A substantive30-page structure without padding

Suggested body allocation; adapt to the university's actual page/layout rules. Bibliography and large raw tables should not be used to fake required substantive pages.

| Section | Pages | Content earned by evidence |
|---|---:|---|
| Introduction and explicit research questions |2|Exactness, fairness, mechanisms, policy and fidelity questions—not an unsupported performance promise |
| Related work and problem scope |2|Distinguish optimization, strategy simulation and calibration; compare substantive prior assumptions |
| Data/provenance/model assumptions |3|Observed/synthetic/estimated separation, cleaning coverage, life/temperature/pit definitions |
| Mathematical formulation/exact subset |4|Closed-form objective, constraints, state-space proof, equaloptima, feasibility and correctness checks |
| Algorithms and fair comparator |4|EffectiveDAGA/SGAoperators, neutral-guidance ablation, budgets, policy separation, no submitted-code complexity |
| Reproducible experiment design/system |3|Paired seeds/cohorts, missing-data policy, source manifests, finite budgets, batch persistence and numerical verification |
| Results: completed analytical/surrogate/physical studies |7|Budget saturation, fair baselines, ablations, sensitivity, actual physics/Arena, SCnull result, matchedDPonlywhenavailable |
| Discussion and validity threats |3|Model discrepancy, smalltaskdomain, numerical versusphysical uncertainty, external validity, limitations of significance |
| Conclusion and reproducibility capsule |2|Boundedclaims, concretefuturework, archivedartifactmanifest/reproductioninstructions |
| **Total** | **30** |A technical narrative, not onepage per dashboard panel or seed |

Suggested main tables/figures: protocol matrix and denominators; exact analytical matched gap table; same-cohort convergence/budget plot; component ablation effect/null plot; temperature/pit sensitivity with actual numeric axes; full-2Dactual-versus-surrogate discrepancy bymap; fixed-field/gridArena outcomes; SCupdates/cost/pairedCI; holdoutcoverage/effect table. Put full thousands-of-row data, all592comparisons and code listings into the artifact appendix. The automatically generated paired plot is only a fixed-size overview of the first30contrasts, has opaque cohort IDs/repeated solver labels and is not paper-ready; relabel maps/budgets/policies and choose predeclared primary contrasts rather than selecting byp-value.

## Submission readiness checklist

- [x] Completed extended study has complete row-level denominators and consistent numerical fingerprints.
- [x] Explicit model-conditioned negative/conditional conclusions can be written now.
- [x] Original report contains useful mathematics, fair-baseline correction and honest external-validity discussion.
- [ ] Real-data fidelity/calibration files independently traceable from supplied original package.
- [ ] Original analytical and current physical/SCalgorithm descriptions fully reconciled.
- [ ] Terminal full-distance supplemental report, if used, analyzed without survivor selection.
- [ ] Long-race timestep/route/controller validation appropriate to any sub-second physical claim.
- [ ] Paper-ready compact primary tables/plots with clear denominators, effective config and multiplicity family.
- [ ] Final claim-to-artifact mapping and a runnable archived reproduction capsule with immutable revisions.

Bottom line: **write30pages about verified optimization methodology and experimental validity, not30pages asserting real-F1 superiority.** A carefully scoped negative-result report is stronger than inflating3,172small repeated trials into unsupported real-world certainty.

# Read-only audit of local mass-study design

Audit checkpoint: 2026-12-04. Frozen source commit: `88257372e059370a6eaaf4dab83dac6056a55817`. Working tree was clean at initial inspection. This audit reads source, computes design arithmetic and inspects already measured persisted results; it launches no simulation and changes no scientific source/preset. Extended campaign should remain unchanged while running. Findings below constrain interpretation, not invalidate honestly recorded numerical observations.

## Decision

Run the existing extended campaign as a **breadth, reproducibility and short-race solver/policy study**, not as decisive evidence about full-distance tyre strategy, real F1 performance, optimality in full physics, or overall superiority of one solver. Preserve its requested denominator of3,172cases. Add a separately declared long-race/exact-reference supplemental study; do not silently alter the existing study or combine incompatible raw seconds into a single winner.

## Design arithmetic

| Stage | Requested cases | What it actually varies |
|---|---:|---|
| Reference | 4 | Two20-lap analytical profiles × DP/greedy |
| Tuning | 960 | Ten5-lap track-surrogate maps × DAGA/SGA/greedy ×16optimizer labels ×200/600evaluation budget labels |
| Ablation | 800 | Ten5-lap track-surrogate maps × five DAGA mechanism settings ×16optimizer seeds |
| Sensitivity | 384 | Two5-lap surrogate maps × three temperatures × two scalar pit losses × DAGA/SGA ×16optimizer seeds |
| Physical validation | 120 | Five5-lap full-2D maps × DAGA/SGA/greedy × eightoptimizer seeds |
| Arena | 72 | One5-lap map × three solvers × eightoptimizer labels × three fixed-field grid rotations |
| Replanning | 256 | One5-lap full-2D map × committed/replan policies × fouroptimizer seeds ×32SC environments |
| Holdout | 576 | Three5-lap unseen full-2D maps × three solvers × eightoptimizer seeds × eightSC environments |
| **Total** | **3,172** | Requested executed design, not3,172independent environmental observations |

Greedy appears578times but there are44distinct effective greedy problems: reference2, tuning10, physical validation5, Arena3, holdout24. The remaining534rows repeat optimizer/budget labels that greedy does not use. These are legitimate paired controls but redundant compute and **not extra independent evidence**. Keep stored run counts unchanged; distinguish requested trials, unique strategies, unique effective deterministic problems, optimizer seeds and environment blocks in analysis.

Default5-lap rules admit only480well-formed legal plans with at least two compounds, one to three stops, same-compound changes permitted, minimum one-lap stints:

`sum(comb(4,k-1) * (3**k - 3) for k in (2,3,4)) = 480`.

Two compounds require at least two stints, so the longest possible stint is fourlaps. Generic life scales are Soft22, Medium35 and Hard48laps. At30C balanced pace, a four-lap Soft stint accumulates approximately0.118–0.182physical wear fraction from the implemented distance/load formula; the surrogate midpoint for its fourth lap is approximately0.130. These are model arithmetic, not fitted real wear. Soft/hard cliff differences cannot activate under these5-lap legal stint lengths. Budgets200/400/600may evaluate repeated plans rather than explore a large domain; equal evaluation counts do not imply equal unique-plan coverage.

## Important interpretation constraints

### 1. No GA exact-reference evidence in the existing reference stage

The reference stage executes only DP and the fixed medium/hard repaired baseline on20-lap analytical problems. DAGA/SGA execute track-surrogate/full-2D problems, not those same analytical scenarios. A DP time from another model mode, distance, profile, rule set or temperature is **not** their ground truth. Existing physical `reference_type` correctly declares no exact reference. Keep `optimality_gap_pct:null` outside a truly matched analytical subset.

For supplemental53/52-lap analytical trials, DP can be measured once per exact evaluator snapshot and joined to all GA seeds as a deterministic constant. Match the complete resolved evaluator snapshot/hash, not track name alone. Do not invent extra DP repetitions or use unmatched seed rows as a paired Wilcoxon sample. Gap is against the declared penalized objective, not automatically against physical race time. Preserve negative raw reference violations rather than clipping them.

### 2. Submitted optimizer metadata is not always effective solver configuration

`strategy/adapters.py` passes population/generations/evaluation_budget to both GAs. SGA intentionally ignores adaptive/chaos/split_merge/physics_repair and custom rate settings; `StandardGAOptimizer` fixes crossover0.80, mutation0.15, adaptivefalse, chaosfalse, shared guided feasibility repairtrue and variable-length structure. Runner treatment metadata currently retains merged requested defaults that can show adaptivetrue/chaostrue for an SGA row. Report **effective SGA behavior from its implementation**, not those requested switches as if they were active. Do not fix metadata/source mid-campaign; annotate the report.

SGA shares operators and guided repair with DAGA. Comparing them is a fixed-rate/uniform-initialization versus adaptive/chaos/heuristic-initialization package comparison, not a fully unassisted GA versus physics-aware GA. DAGA `physics_repair:false` also neutralizes guided initialization and inner guided crossover/mutation repair; its effect is a component bundle, not an isolated last repair function. `split_merge:false` rejects mutation proposals changing length but crossover/feasibility can still alter structure, so label it mutation structural-switch ablation, not an absolute fixed-number-of-stints proof.

The `greedy` baseline is a deterministic approximately49%Medium/remainderHard plan passed through rule-aware repair. It is not a general marginal-cost greedy search and not an optimal deterministic reference.

### 3. Objective/ranking distinction becomes material on longer races

Optimizers minimize `objective_value = race_time + declared constraint/cliff costs`; summaries rank successful `race_time_s`. With soft cliffs, an over-life stint may remain rule-valid but receive a large objective penalty. Therefore a raw-time ranking need not agree with the optimizer's target. The current short-distance study avoids most of this conflict because no default life cliff is approached. Use explicit `cliff_mode:"hard"` in the supplemental study when fastest valid time is the primary endpoint; otherwise publish both raw time and penalized objective and state the endpoint before examining results.

### 4. No overall winner from mixed campaign cohorts

Within-cohort comparisons preserve scenario/model/rules/map and paired seeds. Cross-cohort aggregation requires every treatment to cover every cohort. Extended combines analytical references, different budgets/ablations, event protocols and held-out maps; most or all global `cross_cohort.mean_rank` fields will be null because common coverage does not exist. This is correct restraint, not a missing performance result.

Use stage-specific or deliberately filtered common-coverage cohorts. Do not pool raw seconds across maps, analytical/surrogate/full-2D modes, distances, temperatures or event schedules. For common map sets, report mean within-map ranks/relative gaps with an explicit equal-map weighting and uncertainty conditioned on that map sample. Do not infer cross-map generalization from pooling many seeds of the same few maps.

The campaign merges cases sharing a cohort even if they occur in different stages. A single failure can make that entire merged cohort ineligible for a mean-time rank, including otherwise complete budget/ablation groups. Retain the conservative campaign summary; inspect stage summaries as separately declared subsets and show all failures rather than silently selecting the best-looking subset.

### 5. Sampling units and multiplicity

Static analytical/track/ghost environments collapse repeated environment labels and use optimizer seed units. Static deterministic baselines have effective n1and no timing CI. Stochastic SC comparisons average optimizer repetitions within environments. Replanning therefore has32environment units, not128independent seed pairs per policy. Holdout has eightenvironment units per map, not64independent physical environments. The same optimizer seeds recur across environments; inference is conditional on this finite optimizer-seed panel, not a full two-factor uncertainty decomposition.

Finite fixed Arena rotations are a design over three positions, not IID environmental samples. Existing comparisons correctly withhold p-values/CIs for that deterministic grid design. Success Wilson intervals and runtime/evaluation intervals are descriptive assumptions, not physical-validation uncertainty; repeated deterministic controls must not be used to claim a narrow reliability bound.

Wilcoxon uses absolute tie tolerance1e-9seconds: this handles numerical ties, not engineering relevance. Predeclare practical thresholds, e.g.0.1%or0.1second under the model, before seeing outcomes. Report effect size, paired deltas, CI and exact counts of ties/failed pairs, not p-values alone. Holm correction applies to each returned comparison family; campaign-wide and per-stage families differ. Choose primary comparisons before inspecting results. Do not select whichever family gives significance.

### 6. Replanning is a bounded observed-state suffix planner, not warm-start DAGA

`SnapshotSuffixPlanner` is deterministic, at most240scored legal candidates per invocation, forecasts the observed flag for an assumed20seconds, and preserves completed history/current tyre state. The mass-study replanning treatment compares this policy with staying committed to the initial DAGA strategy. It is not evidence that a warm-start genetic algorithm improved.

The top-level `evaluation_count` is initial optimizer evaluations only. Replan events record additional `evaluations`; sum those per candidate and report separately. Total/simulation runtime includes policy work, while initial `optimizer_runtime_s` does not. Record number of replan decisions, actual strategy updates, rejected updates, predicted gain and realized paired race-time delta. A decision without an update or a no-gain outcome is still truthful useful evidence, not a policy success.

Random SC schedules are exogenous, roster-independent wall-time events beginning45–160seconds with20–50second duration for the first event. This supports paired comparisons but does not sample the full range of late-race/pit-boundary situations on a30–53lap race. A supplement should explicitly vary early/mid/late SC/VSC schedules and describe deterministic schedules as designed factors, not new random environment observations.

### 7. Physical validation evaluates a surrogate-chosen plan, not physical global optimality

Full-2D runs optimize an independent periodic-lap speed-envelope evaluator and then simulate the selected strategy with force integration. The surrogate excludes standing start, scheduled flags, other cars and exact pit-state interactions. Generic coefficients/maps/pit paths/racing lines are estimated. Actual minus surrogate residual is model discrepancy under those conditions, not optimization gap or telemetry calibration error.

Report actual race time/objective, surrogate time/objective, absolute and percentage residuals separately by map, race mode, distance, pace, stop count and event protocol. Candidate route excursions mark invalid even if off-track DNF is disabled. Preserve per-candidate max lateral diagnostics, DNF/invalid counts and raw observed time; opponent-only diagnostics do not automatically invalidate the candidate.

### 8. Provenance/freeze and operational denominator safeguards

The current runner captures git revision/dirty state, numerical implementation hashes before/after, resolved model/scenario/map snapshots, dependency versions, both seed types, fixed Arena roster/grid and realized event schedules. Campaign source allowlist hashing also covers named presets/modules/notices. Keep these files frozen for the whole mass run. Adding this audit document is outside the source snapshot; it changes git dirty status but not scientific source fingerprints. Retain it as an explained audit change.

Source fingerprints and self-checksums establish consistency, not independent proof of computation. Cross-platform Python/BLAS differences remain possible. Runtime is measured under concurrent worker load and includes validation/hash/git subprocess work; avoid claiming calibrated CPU speedups from coarse `runtime_s`. Initial solver runtime is narrower, while physical/replan cost is a different quantity.

Campaign `status:"completed"` means the execution schedule reached its end; it does not mean every requested trial succeeded. Always check summary.successful_count/failed_count/missing_count and summary.complete. The12hourbudget is cumulative wall execution allowance; a budget stop is incomplete evidence, never completion. In a long run, progress repeatedly reads stored stage rows (including manifests) and rewrites campaign state. It may add overhead, but does not justify dropping rows or using a survivor mean. No source-level optimization should be made during this frozen campaign.

## Supplemental study recommendation

Preserve a separately hashed/spec'd campaign and a predeclared analysis plan. Recommended order:

1. **Matched analytical long-distance reference:** nominalMonza53andSilverstone52laps; explicit hard cliffs; DP per evaluator snapshot plus DAGA/SGA/greedy under identical rules/temperature/pit losses. Use20optimizer seeds and budgets200/600/2000, common population20, three temperatures and two pit losses only if resource budget permits. Report exact objective gaps for every stochastic seed, hit-rate within tolerance, runtime and marginal benefit per added evaluation. Repeating DP/greedy across seed labels is unnecessary for reference truth; join deterministic reference constants and preserve the original stochastic seed pairing for DAGA versus SGA.
2. **Long track-surrogate stress:**20/40or30/53laps over a declared four-map set, temperatures20/30/40C, scalar pit losses15/25seconds, hard cliffs, at least20optimizer seeds and matched evaluation budgets. This activates meaningful tyre-life/stop-allocation tension without paying full force integration for every search candidate. Keep full configuration factors separate cohorts.
3. **Independent long physical confirmation:** freeze candidate algorithms/budgets selected without holdout outcomes, then30laps initially on four maps and a small set of seeds. Set `max_time_s` high enough for actual long races and validate each3000000car-step bound. If capacity permits, add53lap stress separately. Use the same hard rules/seed panel for all algorithms, and report DNF/route-excursion/timeout rather than broadening bounds after seeing failures.
4. **SC relevance and stability:** pair replanfalse/true on the same initial optimizer seed and exogenous schedule; designed early/mid/late SC and VSC schedules, plus a disjoint stochastic environment panel. Keep checkpoint/pit/history/replan event evidence. Summarize actual updates and policy evaluation cost, not just flags generated. Multiple event timings are distinct designed cohorts, not repeated seed-label samples.
5. **Unseen-map/seed holdout:** after all declarations are fixed, run new maps and separately disjoint optimizer/environment seed sets. Report held-out performance without choosing a new best configuration based on it. If post-hoc changes become necessary, declare a new development study and reserve another untouched holdout.

No new source dependency or numerical change is required for these designs: current validated schemas express laps, rules, profile overrides, budgets, maps and event schedules. Lead owns execution; this reviewer does not launch duplicate jobs.

## Measured interim checkpoint — completed tuning stage only

Snapshot2026-12-04T04:09:29.816840Z: campaign stillrunning,1,447/3,172completed with no failed/invalid/DNF recorded in that snapshot. Reference4/4and tuning960/960were complete; ablation was still partial. These are interim descriptive observations, not a campaign conclusion, repeated stopping test or physical validation.

The completed tuning stage had one numerical implementation hash matching its prepared plan for all960rows. For each of the160matched map/optimizer-seed pairs per GA, increasing budget200to600produced **identical final strategies and times**. No pair improved. DAGA reached its final best in generation1for130/160runs and by generation2for all160; SGA did so in generation1for110/160and by generation3for all160. Histories and evaluation counts still show the declared10/30generations and200/600evaluations. This supports the concern that this five-lap task saturates early; it is not evidence that extra optimization never helps harder long-race problems.

Per-map mean paired DAGA minus SGA delta at200evaluations was−0.4962seconds(Monza) to−0.99575seconds(Silverstone), approximately−0.1043%to−0.1929%. Each map had16optimizer-seed pairs. Across the ten equally represented maps, the descriptive average was−0.7943seconds/−0.16185%; counts were100DAGA-faster,44numerical ties and16SGA-faster. The600budget yields the exact same observations and **is not another independent replication**. No pooled cross-map p-value or universal-winner claim is made. Common final outputs were Soft4/Medium1, Soft3/Medium2 and their reverse orders; the fixed greedy control was Medium2/Hard3.

Recorded per-trial wall runtime medians under concurrent workload were approximately0.5587seconds(DAGA),0.6501seconds(SGA) and0.1496seconds(greedy). These include pipeline overhead and are not isolated CPU benchmarks. The separate20-lap analytical reference times were1679.745seconds(MonzaDP) versus1688.805seconds(fixed baseline), and1834.5843seconds(SilverstoneDP) versus1841.572seconds(fixed baseline). They cannot be applied as reference times to the five-lap surrogate cases.

### Measured coordinator overhead, not extra physics

A read-only size snapshot2026-12-04T04:10:47.187795Z found campaign.json4,279,582bytes, of which4,278,610bytes were the full immutable plan. The800-rowablation stage had approximately7.75MBof stored run payloads and its planapproximately0.48MB; completed tuning had approximately9.06MBof payloads and a0.60MBplan.

Source inspection establishes that ExperimentRunner publishes before its≤0.1second wait and again after completed futures. The campaign callback then reads and decodes **all stored stage run rows**, rewrites the full campaign state/plan and fsyncs it. Store update/save/list operations also fetch/reparse the complete experiment plan. Repeating this over growing stages creates approximatelyquadratic accumulated serialization/metadata work and can bottleneck short optimizer jobs. A long wall runtime therefore includes orchestration/persistence overhead; it is not evidence of deeper physical simulation or useful solver work.

Keep this frozen run unchanged. After completion, a separately reviewed minimal optimization could cache immutable plan/membership, consume incremental completion rows, keep the full plan in a separate immutable file and throttle durable progress snapshots without weakening atomicity or cancellation. Any such change needs its own source fingerprint and benchmark; do not rewrite historical timing results.

## Required final results table

Per stage/cohort/treatment: requested/executed/valid/DNF/invalid/failed/missing counts; unique optimizer/environment/grid units; unique final strategies; actual and objective timing distribution; independent-unit CI or explicit null reason; within-cohort rank/relative gap only when eligible; meaningful paired deltas/ties/Holm family; total/initial solver/physical costs; initial and policy evaluation counts; stop/compound/stint lengths; source/model/map hashes. Add exactDPgap only to matched analytical subsets. Show at least one failure-aware table and one discrepancy table alongside any best result. Do not headline a universal winner unless common endpoint/cohort coverage actually supports one.

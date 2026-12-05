# Completed long-distance analytical and surrogate stages: interim assessment

> **Historical snapshot (2026-12-04/05).** Bốn stage này nay đã nằm trong
> campaign terminal 5.976/5.976. Số liệu cuối và diễn giải hợp nhất ở
> [`report_final_results_2026-12-05.md`](report_final_results_2026-12-05.md).
> Tài liệu này giữ lại để đối chiếu quá trình, không dùng làm kết luận cuối.

Scope: four fully terminal declared stages from parent campaign `campaign-940778c81bae4f7dc552df0f`. This is a **completed-stage snapshot**, not the final fullcampaign report. No live physical/SC/Arena/holdout rows were used. No solver/simulation/source/preset changes occurred during analysis.

Evidence: [scoped snapshot](../output/report_review/2026-12-04/full_distance_completed_stages/completed_stage_snapshot.json), [analyzed CSV/tables](../output/report_review/2026-12-04/full_distance_completed_stages/analysis.md), [exact-reference joins](../output/report_review/2026-12-04/full_distance_completed_stages/exact_reference_join.csv) and [primary descriptive figures](../output/report_review/2026-12-04/full_distance_completed_stages/primary_figures/figure_manifest.json).

## Denominator and applicability

All4,656requested/observedunique rows are completed and rulevalid:36exact-reference/fixed-baseline,2,160budgetedanalyticalGA,300analyticalablations and2,160track-surrogatepace/sensitivity. Numerical implementation hash is identical for allrows; no changed-source mixture. Hardcliff rules mean allthesecompletedobjectivevalues equalrace_time (zero penalty), avoiding the earlier raw-time-versus-risk-objective ambiguity.

Analytical cases are Monza53laps andSilverstone52laps, three temperatures24/42/55C and threepitlosses12/23/35seconds:18evaluatorconfigurations. Budgetstage has20optimizer seeds per solver/configuration/budget, DAGA/SGA, population20, budgets100/400/1200. This is a larger strategy-allocation stress than the five-lap task. The speed-envelope stage is30laps, fourmaps×three temperatures×two scalar pitlosses×threepaces×threesolvers×tenseedlabels. It is not force-integrated physical or real-telemetry evidence.

## ExactDP joins: no unmatched GA and no reference violation

Eighteen measuredDPobjectiveconstants match the complete effective evaluator snapshots of all2,160budgetGArows and300ablationrows. There are0unmatched and0negative-reference violations. DPisnot replicated to manufacture paired samples; it is an exact constant for the declaredanalyticalsubset, not fortrack/physics.

The following aggregate is an **equal-design descriptive summary over18different declaredevaluatorconditions×20seeds**, not pooled rawraceperformance or an inferential cross-circuit claim. Exact-hit tolerance is1e-8seconds.

| Solver | Evaluations | Exacthits /360 | Mean objectivegap | Median gap | Maximum gap |
|---|---:|---:|---:|---:|---:|
| DAGA |100|69|3.1212s|1.1387s|23.1396s |
| DAGA |400|204|0.6249s|0s|12.1524s |
| DAGA |1200|280|0.1772s|0s|4.9553s |
| SGA |100|87|1.0308s|0.3470s|12.1524s |
| SGA |400|243|0.3676s|0s|11.8373s |
| SGA |1200|276|0.2303s|0s|5.5482s |

Use the per-profile/temperature/pit panels for primary interpretation. At1200evaluations,280versus276exacthits do not demonstrate superiority; both have residual failures to reachDPand mostmatchedpairs tie. This is not the originalpaperprotocol(population60,3000evaluations), so do not claim these counts directly reproduce or refute that historicaltable.

## Budget now matters, but DAGA trajectories are not nested

For eachsolver, comparisons keep scenario/optimizer/environmentseeds fixed. Counts below are descriptive over360declaredscenario/seedpairs pertransition:

| Solver | Budgetchange | Better / tied / worse |
|---|---|---:|
| DAGA |100→400|249/107/4 |
| DAGA |400→1200|97/253/10 |
| DAGA |100→1200|256/104/0 |
| SGA |100→400|233/127/0 |
| SGA |400→1200|42/318/0 |
| SGA |100→1200|239/121/0 |

This differs fromthefive-lapstudy, inwhich200→600improved0of160pairs for eachGA. It demonstrates worthwhile computation onharderconditions, not universalmonotonicimprovementofalladaptiveconfigurations.

DAGA computesratecoolingfromgeneration/(totalgenerations−1). Changingbudgetalsochangestotalgenerationsandthereforetheentireadaptive/randomevolutiontrajectory. Consequentlythe4and10worsepairs arenot violations ofwithin-runbest-so-far; theyaredifferentrunswithdifferentcoolingschedulesdespitesameseed. Do not describe thelongerDAGArun as simplycontinuingthefirst100/400evaluations. SGAfixedratesgiveprefix-compatibletrajectorieshereand0worsepairs.

## The short-race solver ordering does not generalize automatically

At eachbudget, the360scenario/seedpairdescriptivecounts forDAGAversusSGAare:

| Budget | DAGA faster / tied / SGA faster | Equal-design mean DAGA−SGA gap |
|---:|---:|---:|
|100|78/57/225|+2.0904s |
|400|54/198/108|+0.2573s |
|1200|44/273/43|−0.0531s |

These are finite-design summaries, not a pooledcrossmapwinnerstatistic. AtlowbudgetSGAisoftenbetter; highbudget largelyties. The originalexpectationthatDAGAshouldalwayswin isunsupported.

The helper'sHolmfamilyinthissnapshotcoversonlythesecompletedstagecontrasts, **not allfuturephysical/policystages**. Equal-budgetDAGA–SGAcomparisons number18cohortsperbudget; rawp<.05countsare9/4/3for100/400/1200, whileprovisionalselected-familyadjustedcountsare1/0/0. Thesingle100budgetcohortfavoringSGAisSilverstone52laps,55C,pit12s: DAGA−SGAmean+3.5323s,pointwise95%CI[2.2802,4.7844],selected-familyHolmp≈0.03816. Addingtheremainingdeclaredfamilymaychangethisadjustment; **do notpresentitasfinalcampaignsignificance**. Primaryplotsneednolaterp-valuepatchbecause theydisplaymeasuredgapdistributionsratherthannewinference.

## Component ablation: modest mixed effects, not necessity proofs

Thestagehas30pairedseedsperprofileat42C,pit23s,400evaluations. DPexacthitsoutof60profile/seedrowsarebaseline40,no_adaptive41,no_chaos36,no_split_merge38,neutral_repair49. Neutralrepairhasmoreexacthitsbutalsoafewlargeroutliers; exact-hitcountaloneisnotanadequatequalitysummary.

Ablation-minus-baselinepairoutcomesover60declaredpairs:

| Variant | Better / tied / worse | Descriptive mean delta | Largest loss |
|---|---:|---:|---:|
| Neutral guidance |15/37/8|+0.0829s|3.8361s |
| No adaptive rates |8/44/8|+0.0100s|1.5937s |
| No chaos |4/47/9|+0.0532s|2.0309s |
| No split/merge mutation |7/44/9|+0.1541s|6.1720s |

All20within-cohortablationcontrastsinthisstage have0provisionalselected-familyHolmsignificance; allbaselinecontrastpointwiseCIsincludezero. A removaloccasionallyhelpsaswellashurts. Describeeachswitchhonestly: neutralguidancealsoneutralizesinitialization/innerrepair; nosplit_mergeconstrainsmutationproposalsnotallpossiblecrossover/repairstructurechanges. Thisdoesnotestablisheverymechanismindependentlynecessary oradaptiveGAuniversallybetter.

## Thirty-lap surrogate sensitivity activates stop-allocation differences

The2,160surrogaterowscoverMonza/Silverstone/Bahrain/Barcelona,24/42/55C,pit10/25s,balanced/push/save,400evaluationsandtenoptimizerseedlabels. Eachpacehas240matchedDAGA–SGAscenario/seedpairs. Outcomes:

| Pace | DAGA faster / tied / SGA faster | Interpretation |
|---|---:|---|
| Balanced |100/38/102|Mixedperformanceacrossdeclaredcells |
| Push |96/23/121|NotuniversalDAGAadvantage |
| Save |121/28/91|MoreDAGA-fasterpairsbutoutliersandconditioneffectsremain |

Usecellwisefigures,nottheaggregatecountasaIIDmaptest. Thereare72same-paceDAGA–SGAcohortcontrasts;8rawp<.05and0provisionalselected-familyadjusted. Broadercrosspacecomparisonsaredifferenttreatments,notunbiasedsolveralgorithmcomparisons.

Stopcountshiftdemonstratesmodel-internalrelevance. Across240rowsperpace/solver: balancedDAGA1/2/3stops=11/72/157,SGA12/46/182;pushDAGA0/32/208,SGA0/21/219;saveDAGA25/121/94,SGA17/96/127. Fixedbaselineis1stopthroughoutall720rows. Thesearesyntheticmodelstrategyresponses,notactualF1recommendations. Thefullphysicalstagehasdifferentpitsemanticsandmustbeanalyzedseparately.

## Report integration

Thecompletedlongstagesalreadyearnsubstantiveresultpages: exactDPgap/hitratebybudgetandcondition,budgetmarginalbenefit/non-nestedDAGAcooling,pairedcomponentablationdeltasand30lapsensitivity/stopchoices. Theyanswerthesmalltask-saturationconcernwithactualmeasurements. Keeptheremainingphysical/SC/Arena/holdoutconclusionspendinguntilterminalreportsandappropriatenumericalchecks; donotrelabelthis4,656-rowsnapshotasfull5,976casesuccess.

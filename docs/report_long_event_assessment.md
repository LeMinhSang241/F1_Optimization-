# Thirty-lap designed SC/VSC policy assessment

> **Historical snapshot (2026-12-05).** Hai stage này nay đã nằm trong campaign
> terminal 5.976/5.976. Số liệu cuối ở
> [`report_final_results_2026-12-05.md`](report_final_results_2026-12-05.md).
> Không dùng câu “parent campaign was still running” như trạng thái hiện tại.

Scope: terminal `long_observed_sc_policy` and `late_sc_vsc_stress` stages of campaign `campaign-940778c81bae4f7dc552df0f`. The parent campaign was still running when inspected. This document excludes live Arena/holdout rows and does not declare the full5,976-case campaign complete. No new solver, physical simulation, statistical test or source/preset change was performed.

Machine-readable pairs, actual schedules, decisions, updates and retained states: [long_event_assessment.json](../output/report_review/2026-12-04/long_event_assessment.json).

## Primary conclusion

The observed-state suffix planner preserves valid completed history and usually retains the committed plan. **Neither designed event stage demonstrates a robust race-time benefit.** Early/midSC produced two tiny favorable outcomes and one unfavorable outcome; lateSC/VSC produced no favorable outcome and four small unfavorable outcomes. These differences are numerically small, not validated real-world effects. The fixed event design does not support IIDenvironment significance or a claim that the policy is universally beneficial/useless.

The result is useful negative evidence for the report. It must not be rewritten into an expected“SCpitdiscounthelps”story: no recorded decision in these two stages identified a discounted reachable pit boundary.

## Complete denominator, design and integrity

| Stage | Requested / completedvalid | On/offpairs | Decisions | Actualupdates | Additionalsuffixevaluations |
|---|---:|---:|---:|---:|---:|
| Earlier/midSC |32/32|16|16|3|3,525 |
| LateSC/VSC |64/64|32|32|4|512 |

Both stages use30laps, Monza/Silverstone, the declared hardcliff rules and fourinitial optimizerseedlabels percondition. Each pair keeps optimizer/environmentseed, initialstrategy, scenario and exogenous realizedevent schedule fixed; only replanfalseversustruechanges. All96rows arecompletedvalid, with0failures/DNF/invalid/routeexcursions/nonzeropenalties. Case/configmismatches and numericalbefore/afterhashmismatches are0. All rows use the frozen numerical implementation `a48604d57fc02cc42d5af5e186588599a030d4162528553087a94e9aa50018d8` and the prepared campaign source fingerprint recorded in the JSON.

Every replan-enabled run receives one decision. None of the recorded updates is rejected. All event histories report preservedcompletedhistory; updates retain positivecurrenttyreage/wear, rather than resetting a continuing stint. These are provenance/behaviorchecks, not a mathematicalproof that allpossiblehistorycases arecorrect.

The environmental schedule is **deterministically designed**, not sampled: allconditions carry the sameenvironmentseedlabel1001while explicitkind/start/durationdiffer. The fouroptimizerseeds are conditionalreplicates on a givenschedule. Do not treat16/32pairsas16/32IIDflagdraws, or multiplyrepeatedseed/scenariolabels into independentphysicalevidence. No p-values orCIs arecomputedhere.

## Earlier/midSC: usually no update, mixed realized effects

SC starts at600or1500simulationseconds, duration45seconds. The fourconditions each havefourpairedinitialoptimizerseeds.

Delta is **replanned minus committed actual finish time**; negative is faster.

| Map | SCstart | Updatedpairs /4 | Faster / tied / slower | Delta range | Conditionmean, descriptive |
|---|---:|---:|---:|---:|---:|
| Monza |600s|1|1/3/0|−0.4500to0s|−0.1125s |
| Monza |1500s|0|0/4/0|0s|0s |
| Silverstone |600s|0|0/4/0|0s|0s |
| Silverstone |1500s|2|1/2/1|−0.2500to+0.58498s|+0.08374s |

Over the finite16pairdesign there are2faster,13ties and1slower; median0s. The descriptiveequal-designmean is−0.00719s, effectivelynearzero at the model's present numericalresolution. This is not a pooledcrossmapinferentialestimate.

Actualchanges illustrate predictiontransferlimits:

- Monzaseed403at600s: initialSoft9/Medium11/Soft10becomesSoft10/Medium10/Soft10. Theplannerpredicts≈0.56384sremainingobjectivegain; actualfinishimproves≈0.4500s. Retainedcurrenttyreage≈5.75370laps,wear≈0.23533.
- Silverstoneseed404at1500s: Soft7/Soft9/Medium6/Soft8becomesSoft7/Soft8/Medium7/Soft8. Predictedgain≈0.06148s; actualfinishimproves≈0.2500s. Retainedage≈4.85258laps,wear≈0.20547.
- Silverstoneseed403at1500s: Soft8/Medium6/Soft8/Soft8becomesSoft8/Medium7/Soft8/Soft7. Predictedgain≈0.01664s; actualfinishis≈0.58498sslower. Retainedage≈3.74384laps,wear≈0.09958.

A positivepredictedgain is not a guarantee of enginegain. Theplanneruses a bounded surrogate remaining-cost search, not an exactfull-physicsoptimizer.

## LateSC/VSC: repeated one-seed small loss, not four independent failures

Alllateflagsstartat2600seconds. KindSC/VSC andduration20/60secondsarecrossedontwomaps; eachconditionhasfourpairedoptimizerseeds.

| Map | Kind | Duration | Updatedpairs /4 | Faster / tied / slower | Delta range |
|---|---|---:|---:|---:|---:|
| Monza |SC|20s|0|0/4/0|0s |
| Monza |SC|60s|0|0/4/0|0s |
| Monza |VSC|20s|0|0/4/0|0s |
| Monza |VSC|60s|0|0/4/0|0s |
| Silverstone |SC|20s|1|0/3/1|0to+0.58498s |
| Silverstone |SC|60s|1|0/3/1|0to+0.58498s |
| Silverstone |VSC|20s|1|0/3/1|0to+0.63498s |
| Silverstone |VSC|60s|1|0/3/1|0to+0.58498s |

Over32designedpairs:0faster,28ties,4slower; median0s; descriptiveequal-designmean+0.07468s. Allfourupdates occur for the **sameSilverstoneseed404andinitialplan**, repeated overfourflagconditions. They are not fourindependentdiscoveries of failure. Each changesSoft7/Soft9/Medium6/Soft8toSoft7/Soft9/Medium7/Soft7, predicts≈0.006999sremaininggain and produces≈0.585–0.635sextraactualtime. Currentage≈4.44181lapsandwear≈0.11804arepreserved atlap21.

Predictedactiondoesnotdistinguish20versus60secondhiddenflagdurationhere: thedeclaredpolicyforecasts theobservedflagforafixed20seconds. That is a deliberatelimitedinformationassumption, not a claim thatit knows actualfutureeventduration.

## What mechanism was exercised—and what was not

`SnapshotSuffixPlanner` is deterministic observed-stateboundedsearch, not GA warm-start. Its candidatecapis240perdecision. Earlier/midstage evaluates3,525suffixcandidates inadditionto12,800initialoptimizer evaluations acrossthe32rows; latestageevaluates512suffixcandidates inadditionto25,600initialevaluations acrossthe64rows. Additionalpolicyworkisnotincludedintop-levelinitial`evaluation_count`butisretainedineventdetailsandphysicalruntime.

All recorded`discounted_pit_boundaries`areempty. The actualupdates are minorfuturestintlengthadjustments ratherthan demonstrated currentSCpitdiscount exploitation. Therefore:

- **Supported:** legalcontinuinghistory, boundedpolicywork, truthfulno-oprate, mixedpredicted-to-realizedgaintransfer, conditionaltinyupdates.
- **Not supported:** robustSCsavings, averagepolicyimprovement, successfulreachablepitdiscountbenefit, exactphysicsreplanning, or an adaptiveGAwarm-start superiorityclaim.
- **Not established either:** universalpolicyharmorpolicyuselessness outside these particularinitialplans/flagwindows/assumptions.

## Numerical precision and relevance

All nonzeroactualdeltas are at most0.635s. The separatefixed-strategytimestepaudit testedselectedstatic,no-event,nominalserviceconditions—nottheseSC/VSCdynamicpairedplans. **It provides no matchederrorbound for theseeventdeltas.** Its observed1–4second-scalechanges are a cautionaboutmodelnumericalresolution, not athresholdto mechanicallyapprove/rejecteveryeventresult. A rankstabilityclaimwouldrequirebothactualpairedplans under the sameeventscenarioatfinerstep; nore-runswereperformedforthisassessment.

Do not equate exactreproducibilityatdt0.05withvalidatedsub-secondphysicalaccuracy, and do not call≈0.45smodelimprovementa realF1gain. Even thepositive/negativepredictedgains are belowthelargercoarse-versus-finechangesobservedinotherconditions. Theproperpaperconclusionis restrained and conditional.

## What to put in the30-page report

Onecompacteventsectionis sufficient:

1. The96trial/48pairdesignandthe12conditiontableabove,withindependenceassumptionsandno-oprates.
2. A predictionversusrealizeddeltaexample: onefavorablestintupdate, oneunfavorableupdate; showretainedtyreage/history andemptypitdiscountboundaries.
3. Additionalpolicycandidatecounts andafixed20sforecaststatement, separatedfrominitialGAevaluations.
4. Anegative/uncertainconclusionwiththenumericalprecisioncaveat.

Omitdozensofreplayframes, unsupportedmillisecondwarm-startclaimsborrowedfromanotherimplementation,andp-valuesoverdeterministicflagconditions. FinalArena/holdoutconclusionsremainpendingtheirterminalreports. Thisassessmentstopsatthesetwocompletedstages; noadditionalcomputeorpolicytuningisjustifiedmerelytomakeafavorableeventtable.

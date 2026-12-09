# Reduced-order physical laboratory

## Three model levels, not interchangeable evidence

* **Analytical** retains the existing seconds-per-lap reference and exact finite-state DP subset. Its fitted/nominal coefficients do not become tyre friction coefficients.
* **Track based** (`TrackBasedEvaluator`) integrates a periodic speed envelope over arc length: curvature lateral bounds, a sustainable power/drag equilibrium bound, signed net-acceleration forward constraints and backward braking passes iterated to convergence. It is an optimization surrogate, not a full race and **not an exact reference**. It omits the standing start and transient line-following error, approximates midpoint wear/fuel, quantizes wear by 0.02 and fuel by 2 kg, and uses a scalar declared pit loss. Comparing its objective to the engine is a **surrogate residual**, not an optimality gap.
* **Full 2D** (`RaceEngine`) advances a reduced-order planar Frenet bicycle state at fixed simulation timesteps. It integrates force-limited speed, heading error, lateral motion, fuel mass and tyre wear. Lap/finish times are measured from arc-length crossings. Replay is sampled from those states; it never animates a preselected lap time or determines the result in JavaScript.

All physical presets and their dry-condition thermal/wear mapping are **estimated and uncalibrated**. Source circuit maps are unofficial digitizations. This is a deterministic comparative laboratory, not a professional F1 dynamics, strategy or lap-time predictor. The model snapshot retains the analytical source profile ID for reproducibility, not as a claim of physical map calibration. `synthetic_generic` is appropriate for uncalibrated map studies.

## Dynamics and units

SI units: metres, seconds, m/s, radians, kg, N and W. Temperature is track Celsius. The default vehicle is an explicitly generic estimated single-seater: 798 kg dry mass, 3.6 m wheelbase, 720 kW, 16 kN maximum drive force, 42 kN maximum brake force, 1.15 m² drag area and 3.8 m² downforce area. These are assumptions, not fitted telemetry. Editable presets reject nonfinite, negative and implausibly large values.

For mass `m = dry_mass + fuel`, speed `v`, air density `rho`, grip `mu`, and curvature `k`:

```
normal_load = m*g + 0.5*rho*downforce_area*v^2*aero_factor
friction_capacity = mu * normal_load
lateral_force_requested = m*v^2*tan(steer)/wheelbase
lateral_force = clamp(requested, +/- friction_capacity)
longitudinal_capacity = sqrt(capacity^2 - lateral_force^2)
drive = min(max_drive_force, power/max(v,8)) * throttle
brake = max_brake_force * brake_command
tyre_longitudinal_force = clamp(drive-brake, +/-longitudinal_capacity)
a = (tyre_longitudinal_force - drag - rolling_resistance)/m
```

The tyre friction circle has lateral priority. Aerodynamic/rolling forces are separate from tyre friction; normal-load downforce is quadratic in speed. A race/profile setup unable to overcome rolling resistance from rest at its effective mass/grip/pace is rejected explicitly, rather than assigning an impossible finite lap time. Signed net acceleration permits deceleration even at full throttle; the envelope cannot sustain speeds above its power/drag equilibrium. Speed is nonnegative, the preset max speed is a governor, and physical force utilization is reported. A force step is deterministic and finite. The semi-implicit speed step and midpoint route-heading update improve timestep convergence; they are not exact integration.

Route-relative `s`, lateral offset `e` and heading error `psi` follow approximately:

```
ds/dt = v*cos(psi) / (1-k*e)
de/dt = v*sin(psi)
dpsi/dt = yaw_rate - k*ds/dt
```

Steering combines route curvature feedforward with damped lateral/heading feedback and a friction bound. A transient speed margin responds to lateral error, rather than snapping the vehicle back onto its line. A visible-track multi-horizon preview reserves 8 m/s² comfortable braking before sharp corners; this is deliberately more conservative than the near-limit periodic optimizer envelope and avoids entering a hairpin with all tyre grip already consumed by lateral demand. Cartesian replay position is derived from the route frame plus the integrated lateral offset. A Frenet denominator guard prevents singular states but does not make far-off-route motion trustworthy. `max_lateral_m`, per-car maxima and `route_excursion_count` remain available even without replay frames. Optional Arena off-track DNF is triggered by modeled lateral excursion outside the usable half-width; benchmark defaults disable off-track and collisions.

`slip_rad` is the angle of modeled lateral route motion, not validated tyre slip/drift/smoke physics. There is no transient Pacejka tyre, load sensitivity, suspension, banking, elevation, hybrid energy system, gear changes, steering actuator, wet weather, aero CFD or realistic collision impulse solver. Source polygon corners and curvature regularization influence speed, particularly on tight circuits.

## Explicit tyre, temperature, pace and fuel mapping

Estimated fresh compound friction coefficients are Soft 1.76, Medium 1.66 and Hard 1.56. Their default life scales are 22/35/48 laps. Effective analytical `l_max` is used **only as the explicitly declared physical wear-distance life scale**, not a measured failure boundary. This mapping is an experimental assumption. Analytical `t_base`, `d1`, `d2`, `alpha_fuel` and `gamma_track` do **not** alter physical grip or add time penalties. Changing them alone therefore does not change a physical replay; changing life scale does change wear. All exact effective profile values remain in the manifest.

Tyre age increments with actual traveled distance divided by route length. Wear increments approximately as:

```
dwear = distance/(route_length*life_laps)
        * pace_wear_multiplier
        * (0.65 + 0.35*friction_utilization^2)
        * (1 + max(0,temperature_c-30)*0.012)
```

Grip declines continuously with wear and more steeply after wear 1. Temperature reduces grip by `max(.65, 1-.00028*(T-30)^2)`; this simple dry-temperature assumption is not a tyre core thermal model. Age/wear never reset at a lap, strategy update or event; a new set is installed only after actual pit service. Fuel starts at route race distance times explicit burn-per-metre, loses mass by distance, and changes physical acceleration/downforce-to-weight. There is no added analytical fuel/degradation time charge. Zero fuel is allowed as a modeling simplification; fuel starvation/engine failure is not simulated.

Balanced/push/save presets differ in envelope margin, throttle utilization and wear multiplier (1 / 1.65 / 0.62). Push can be quicker initially while consuming more tyre; it is not guaranteed to win long or very hot races. Pace is currently **per car**, not per stint. `center`, `balanced` and `late_apex` lines are source-center or small smooth estimated offset paths, not optimal or surveyed racing lines. Each route's own length is used for physical travel; leaderboard and traffic comparisons normalize lap fraction to the source route length.

## Tracks and topology

The offline catalog contains all **40 valid circuits** in bacinger/f1-circuits revision `8094e957b8d6aa8b9f4510c93968556cccd30e02`. Import is data-only, bounded and checksum-pinned. Catalog/list/get do not use the network. Refresh is explicit and accepts only the audited revision. Raw source, MIT license and SHA256 provenance ship with normalized cache. Unknown/invalid maps fail; there is no Silverstone fallback.

The local flat equirectangular projection is suitable for a few-km visualization but not geodetic surveying. Source vertex order and first vertex are retained, resampled in arc order, with a 12 m tangent window for curvature noise. Direction/start position are labeled source-order/first-point unverified. No circuit-specific direction corrections are asserted without evidence. Source published lengths are metadata, not forced scaling targets. Width defaults to estimated 12 m. The pit branch is an explicitly estimated offset path on the first up-to-350 m after the source start, not actual pit geometry.

A route-local projection window near previous arc length prevents branch jumps at Suzuka's overpass. Physics itself advances ordered route arc length; it does not globally project onto whichever crossing is closest. Elevation separation is not simulated. Explicit custom local-metre closed polyline JSON is supported with forced synthetic provenance and no filesystem/code execution. Width/pit estimates and sanity bounds still apply.

## Pits and time accounting

The engine has track -> entry -> stationary service -> exit -> track states. It slows for entry, drives the estimated branch under pit speed control, brakes to the service point, installs the next tyre after service, accelerates and merges. Exit control previews the main-route speed envelope and physically brakes **before** a merge immediately preceding a tight corner (important for Monaco's synthetic branch); neither route position nor velocity is teleported into safety. Service duration is vehicle default **2.5 s**, overridden by canonical `scenario.pit_service_s`; `scenario.pit_loss_s` is a legacy **service duration alias in full_2d**, not a promised incremental total loss. If both are provided canonical service wins. No analytical 23.2 s pit cost is added to the simulated physical time.

`estimate_pit_loss(track, vehicle, service_s, pace)` is a separate uncalibrated surrogate estimate: branch speed-limited transit + service + stop/start/entry slowdown estimates minus green-route bypass time. Full-2D optimization should pass that estimate to the track evaluator; actual engine pit/merge time remains force-integrated. Differences are residuals, not exact gaps.

Pit entry/exit discretization and service rounding are within timestep-scale errors; exact crossing finish timestamps are interpolated. Stationary service freezes wear/fuel. Pit distance contributes age and fuel. Pit duration in lap records is branch occupancy, **not incremental loss against an alternative race**: `running_time + pit_loss` equals the measured lap duration, but do not subtract pit duration and call that a counterfactual no-stop lap. Compound changes during a lap mean that lap records show the compound at lap end; complete stint and service events preserve the actual timeline. A finished car freezes physical state while other cars continue.

Rules are validated before running. Constraint and soft cliff risk costs are separately exposed as optimizer objective penalties, never added to physical `race_time_s`. `leaderboard.objective_value = race_time_s + declared rule/cliff penalties`; DNF/cancelled times/objectives are null. Invalid submitted strategies raise contextual `ValueError`. Soft risk penalties are assumptions, not physical damage time. Same-compound new sets are supported when rules allow them.

## Ghost, Arena, flags and snapshots

**Ghost** has no grid distance offset, no car interaction and no roster-dependent random numbers. A car's measured race time/state is identical alone, with opponents or under roster permutation for the same inputs. Rank/gaps are presentation comparisons only. **Arena** uses list order as grid, fixed 8 m longitudinal spacing, snapshot-of-tick following, estimated dirty-air reductions, bounded lateral passing requests, pit-exit yielding and optional simple overlap/contact DNF. It is roster/grid dependent and cannot be treated as independent Ghost observations. Green collisions disabled allows overlap in extreme closing cases; no claim of professional overtaking/collision validity is made.

Quarter-lap checkpoint crossings are timestamped from integrated route progress. The result includes ordered checkpoint histories and replay frames expose the latest `checkpoint_index`, measured `checkpoint_gap_s` and `checkpoint_reference_id` at that **same** checkpoint. These are measured crossing deltas; the separate live `gap_s` distance/speed estimate is labeled as estimated until finish. Checkpoint timestamps include pit transit and are immutable in snapshots.

SC/VSC events are wall-time schedules seeded only by environment seed, independent of optimizer RNG/roster. Explicit SC/VSC/temporary-temperature events are supported. Random flag generation is a declared exogenous distribution, not incident prediction; short races may finish before a generated event. SC imposes a 22 m/s cap, VSC 35 m/s; drivers brake physically, not instantaneously. Arena main-route SC/VSC overtaking is constrained before lap/finish accounting. There is no physical safety-car vehicle, real regulatory delta enforcement or F1 bunching rule. Pits/merges can change order under flags. Only current observations go to the controller/planner, not hidden future event timing.

`initialize(cars)`, `step()`, `snapshot()` and `apply_strategy_update(car_id, full_race_strategy, snapshot_time_s=...)` permit deterministic continuation inside the same engine. Snapshot is detached JSON including actual tyre age/wear/fuel/progress, immutable completed lap/stint histories and events. An update cannot modify completed stint prefix, change current compound without service, put a stop in the past, alter history or reset tyres. Stale time-tagged updates fail. Snapshot is currently an audit/export and replanning interface, **not a cross-process restart serialization API**.

A car with `replan: true` invokes bounded **snapshot suffix search** at observed SC/VSC start: stay, next legal boundary and alternative future one-to-three-stint compound/length plans are compared (max 240 valid evaluations). The completed prefix is fixed; actual current wear/progress/fuel carry forward. Periodic lap profiles approximate future physical cost. Current flag is forecast for an explicitly assumed **20 s**, never the scheduled hidden end time; a pit discount applies only when that actual future boundary is estimated reachable within this horizon. This is not DAGA warm-start reuse or exact Bellman replanning. Decision events record assumptions, candidate count, snapshot hash, chosen plan, retained age and estimated gain; staying or delaying can be chosen rather than blindly advancing every stop. Future weather, traffic and opponent behavior are not predicted.

## Reproducibility, performance and validation

Default `dt = .05 s`, replay sampling `.5 s`. Accepted dt is [.01,.1] s. Local guards cap a run at 3,000,000 car-steps and 200,000 sampled car states; use `retain_frames: false` for batch runs. Cancellation is checked each tick; interrupted cars retain partial history and a cancelled status, never fabricated completion. Time limits become explicit DNF. Progress callback emits simulation time/fraction at bounded intervals. Physical dynamics uses continuous wear/fuel even when cached controller envelopes quantize wear (.025), fuel (3 kg), grip factor (.025), and aero factor (.05).

Reproduce owned tests:

```bash
python -m unittest tests.test_track_import tests.test_vehicle_physics tests.test_race_engine -v
```

The **25 owned tests** cover pinned all-40 offline import/checksum rejection and custom geometry, crossing topology, force/friction limits, signed power-limited drive/braking and impossible-launch rejection, worn/hot grip, no seconds-coefficient grip conversion, fast/detailed surrogate parity, Ghost independence and repeatability, physical pits and frozen finish state, pace/wear trade-off, service alias/no-double-counting, event RNG separation, snapshot immutability and no-future-peeking search, effective model lap override, measured checkpoint histories/deltas, mixed-line Arena and lapped-car SC order, cancellation/DNF/resource guards, Monaco/Hockenheim corner and pit-merge validity, mixed-pace/line flag demo, and Monza/Silverstone/Suzuka timestep halving.

Final conservative-controller smoke (3 laps, Soft1/Medium2, default estimated vehicle, .05 s vs .025 s): Monza **326.8526 vs 326.7109 s**, Silverstone **383.3289 vs 383.1893 s**, Suzuka **378.5704 vs 378.3713 s**; relative differences below **0.06%**. All-tick maximum lateral offsets at .05 s were approximately .040/.045/.034 m, respectively. Separate synthetic-generic Soft2/Medium1 three-lap tests measured Monaco **297.2245 s / .059 m** maximum offset and Hockenheim **314.9815 s / .047 m**, both with zero route excursions; a mixed balanced/push/save, center/estimated-line flag/replan demo also had zero excursions. Earlier less conservative versions had Monaco/Hockenheim excursions; those results are **superseded, not valid physical evidence**. The final owned suite passed **25 tests in 32.001 s**. These are numerical sanity checks, **not calibration or predictive accuracy**. Broad-catalog surrogate residuals and tests should be re-run after parameter/controller changes and reported against their exact configuration. Tuning/validation seeds and maps are not independent held-out evidence unless split explicitly in an experiment protocol.

The Lead's final broad validation, independently inspected here, ran **all 40 cached tracks** with `synthetic_generic`, full-2D Ghost, one balanced/center-line car, three dry laps, Soft2/Medium1, .05 s timestep, default 30 C and estimated vehicle/service, no events and no replay retention. All **40/40 finished**, summed route excursions were **0**, and the largest all-tick lateral offset was **0.0591205 m**. The mean `(full_time - surrogate_time)/full_time * 100` residual was **9.3141%**, maximum absolute residual **11.2155%**. This comparatively large bias is reported, not tuned away: the conservative transient controller and physical start/stop/merge are not the optimizer's near-limit periodic envelope. These are same-configuration smoke checks across the entire catalog, not held-out calibration or proof of surrogate strategy ranking accuracy. Raw evidence is in [the catalog validation result](../output/validation/catalog_checked.json); the [validation script](../scripts/validate_catalog.py) reproduces the sweep. Other paces, temperatures, long stints, traffic and user vehicles can still generate excursions and must be checked/marked invalid in benchmark ranking rather than treated as successful physical laps.

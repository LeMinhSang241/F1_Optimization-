# Optional timing/telemetry and legacy analytical experiments

## Data boundaries

The optional [FastF1 loader](<../thanh_vien_1_algorithm_ga/src/data/fastf1_loader.py>) is not a calibration pipeline. It does not modify profiles, fitted models, archived benchmarks or stored historical evidence. A successful download or a good fit metric does not establish physical validity. Existing unverified artifacts remain unverified; mock tests are synthetic evidence about software behavior, not racing accuracy.

Importing the module or constructing `FastF1DataLoader(cache_dir=...)` imports neither pandas nor FastF1 and creates no cache directory. Cleaning a saved table requires pandas only. Downloading timing or telemetry additionally requires FastF1; missing dependencies raise an actionable error. Install optional dependencies with `pip install -e '.[data]'` from the project root. Only an explicit load request enables the cache and may access the network.

`load_race_laps(year, race_name)` returns a detached FastF1 lap table. `load_lap_telemetry(year, race_name, driver, lap_number=None)` returns one explicit lap, or the fastest available lap. Telemetry retains raw provider channels and units: it is **not** a verified centerline, an SI geometry conversion, an exact racing line or an inferred grip model. Load provenance records the event/session, provider version, selection, table checksum and assumptions in `DataFrame.attrs['provenance']` and `loader.last_load_report`. The checksum identifies returned table content, not a verified upstream revision. FastF1/upstream usage terms require separate review; this project does not grant rights to provider data.

## Auditable cleaning

`clean_race_laps(table, outlier_ratio=1.07, return_report=False)` keeps its DataFrame return by default. `return_report=True` returns `(clean_table, report)`. The same detached report is available in `DataFrame.attrs['cleaning_report']` and `loader.last_cleaning_report`. Save these reports explicitly alongside CSV: CSV does not preserve DataFrame attributes.

Required columns are `LapTime`, `Compound`, `TyreLife`; missing ones raise `ValueError`. Input is never mutated. Numeric lap times and numeric strings mean **seconds**; timedeltas and parseable duration strings are converted to seconds. Missing, non-finite, boolean and nonpositive times are excluded. Supported dry compounds are normalized to Soft/Medium/Hard. Positive finite tyre life is required.

When present, each check is applied and exclusions are counted sequentially (each row is counted only at its first exclusion):

- Track status must be exactly green (`1`, including numeric/string representation); SC, VSC and combined flags such as `14` or `167` are excluded. Presence of the digit `1` is insufficient.
- In/out laps are excluded using available pit timestamps. Empty strings are missing; timestamp zero remains a pit marker.
- `IsAccurate` must be true; `Deleted` must be false. Unknown flag values are not treated as verified.
- Lap number must be a positive integer, if present. Duplicate driver/lap rows keep the first retained row.
- Times above `outlier_ratio * median` within driver/compound groups are excluded. If driver is unavailable, compound grouping is used. There is no lower-tail causal correction; small groups or multi-modal pace can evade this heuristic.

Missing optional columns do **not** silently mean green/non-pit/accurate. Reports mark those checks `unverified_missing_columns`, include warnings and use `status='partial'`. Complete verified filtering gives `cleaned`; no retained rows gives `empty`. Neither `cleaned` nor `partial` means model-ready: fuel, traffic, driver pace, weather, track evolution, compound selection and sampling biases remain. No tyre parameters are fitted automatically.

## Pit-loss proxy, not measured pit-lane transit

`calculate_pit_loss(table, return_report=False, fallback=None)` retains a float interface. Its estimate is the median of positive `(in_lap_time + out_lap_time) - 2 * clean_driver_median` samples. It pairs only adjacent lap numbers for the **same driver**, excludes ambiguous duplicate timing, non-green and deleted pit rows, and requires a retained clean driver baseline. Pit laps may be marked inaccurate by FastF1, so `IsAccurate` filters the flying baseline, not the pit pair itself. DriverNumber is accepted when Driver is absent.

No arbitrary 18–30 second clipping or silent 22-second default remains. Insufficient evidence returns NaN in the float compatibility interface. For JSON/API use, request `return_report=True`: missing estimates are `null`, statuses are `estimated`, `insufficient_data` or explicitly `fallback`, and sample counts, individual paired laps, baseline cleaning report, source provenance and caveats are retained. A caller-specified nonnegative fallback is reported as `fallback_used=true` and never promoted to `estimated_pit_loss_s`.

This timing excess confounds tyre pace, fuel, traffic, weather and race evolution. Fewer than three samples are flagged; even many samples do not establish causal pit loss. There is no fabricated confidence interval or claim of real-data model calibration.

## Standalone simulator compatibility

[RaceSimulator](<../tyre/simulator.py>) now builds `AnalyticalTyreModel` from explicit copied Soft/Medium/Hard parameter dictionaries. Lap/stint math, validation, thermal behavior, penalties and accounting come from the common analytical evaluator. DP uses the exact shared analytical solver, and greedy/GA use current shared implementations. There is no restricted fixed-compound GA. `solve_bellman_dp()` considers the configured stop range (not the former implicit cap of two); an explicit `max_stops` overrides only that field. DP is not an exact reference for physical races.

Existing method names and solver keys (`stops`, `compounds`, `stint_lengths`, `pit_laps`, `total_time`) remain. `total_time` is now the common penalized objective, with unpenalized `race_time` and detailed accounting separate. Default shared rules can therefore differ from historical standalone scores. The float strategy facade returns infinity for structurally well-formed invalid plans; malformed shapes/unknown compounds raise instead of silently truncating vectors. `detailed=True` additionally returns shared violation/accounting details with finite `objective_value`. Do not JSON-export infinity directly. Configure `RuleConfig` explicitly when comparing runs; same-compound new-set changes, soft/hard cliffs and all stop counts use the same feasible set as common DP/GA.

## Paired Monte Carlo, limited to analytical pit cost

`simulate_monte_carlo_sc(..., strategies={name: plan}, sc_pit_loss=..., sc_duration_laps=(3,5))` evaluates configurable fixed plans against the **same generated schedule** per trial. Plans can be stint pairs, legacy two-vector plans, or solver dictionaries containing `strategy` or `compounds`/`stint_lengths`. With no plans supplied, shared DP derives one plan for each feasible configured fixed stop count. Historical `1_stop`/`2_stop` summary access remains when those plans are feasible; there are no hard-coded 53-lap contestants.

The returned `scope='analytical_pit_cost_only'`, `physical_sc=false`, paired scenarios/raw rows, strategies, configuration hash, assumptions and seeds disclose the experiment. Poisson event count is per race; starts are lap boundaries before the finish; durations are truncated at the final pit opportunity. Overlapping windows discount a stop **once**, via common evaluator pit overrides. Only applicable pit cost changes. There are no physical SC speed limits, field bunching, extra running time, dirty-air physics or online replanning, even if a separate physical engine is installed. Event rate/duration and default half-pit-loss discount are uncalibrated assumptions, not observed quantities.

Canonical summaries live under `summaries` and summarize unpenalized race time, not soft-cliff objective. Singleton standard deviation/CI are null. Raw objective values remain available. Shared paired statistics report ties/insufficient samples without invented p-values; multiple pair tests are exploratory, with no familywise significance claim. Invalid requested plans fail before trials rather than being dropped as convenient non-survivors. The separate dirty-air helper remains a labelled fixed per-lap surcharge, **not** multi-car physics.

## Offline verification

The assigned [legacy bridge tests](<../tests/test_legacy_simulator_bridge.py>) check nominal Monza 4497.997 s, temperature/accounting parity, nonzero tyre age, configurable DP/GA/rules, isolated RNG and identical shared scenarios. The [loader tests](<../tests/test_fastf1_loader.py>) use only saved synthetic pandas tables and mocked provider/session objects: optional import without site packages, malformed/nullable timing, green/SC/VSC flags, pit boundaries, absent flags, median outliers, paired pit estimates, explicit fallbacks, telemetry selection and provenance. No network, model training or historical artifact write is required.

Run with the repository virtual environment and stdlib unittest:

```bash
.venv/bin/python -m unittest discover -s tests -p test_legacy_simulator_bridge.py -v
.venv/bin/python -m unittest discover -s tests -p test_fastf1_loader.py -v
```

The data-table tests skip clearly if pandas is absent. Optional-import tests still run. These are software checks, not validation against held-out real-world races.

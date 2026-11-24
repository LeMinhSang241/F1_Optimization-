"""Legacy facade over shared analytical math, not a physical race simulator.

Monte Carlo uses paired lap-window pit-cost discounts only: no SC speed limits,
field bunching, traffic, additional running time, or adaptive replanning.
"""

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import replace
import itertools
from typing import Any, Dict, List, Tuple

import numpy as np

from f1lab.models.tyre import AnalyticalTyreModel
from f1lab.schemas import (
    COMPOUNDS, CompoundParameters, ModelProfile, RuleConfig, SourceProvenance,
    finite_number, integer,
)
from f1lab.strategy.dp import AnalyticalDPSolver
from f1lab.strategy.evaluators import AnalyticalEvaluator


class RaceSimulator:
    """Historical methods backed by the common model, evaluator, DP and GA.

    Parameters are a copied Soft/Medium/Hard mapping, not an inferred track.
    ``t_ref`` defaults to an explicit 30 C, with no calibration claim. The
    two-vector evaluator still returns a float (inf for a well-formed invalid
    plan). ``detailed=True`` returns (legacy_score, shared_accounting_details).
    Malformed plans raise ValueError rather than silently truncating zip().
    """

    def __init__(self, circuit_params: Dict[str, Any], total_laps: int = 53,
                 alpha_fuel: float = 0.058, gamma_track: float = 0.022,
                 t_pit: float = 23.2, *, rules: RuleConfig | None = None,
                 t_ref: float = 30.0, t_track: float | None = None,
                 traffic_penalty: float = 0.0) -> None:
        if not isinstance(circuit_params, Mapping) or set(circuit_params) != set(COMPOUNDS):
            raise ValueError(f"circuit_params must contain exactly {COMPOUNDS}")
        params = deepcopy(dict(circuit_params))
        compounds = {}
        for compound, values in params.items():
            if not isinstance(values, Mapping):
                raise ValueError(f"parameters for {compound} must be a mapping")
            missing = {"t_base", "d1", "d2", "l_max"} - set(values)
            if missing:
                raise ValueError(f"parameters for {compound} missing {sorted(missing)}")
            compounds[compound] = CompoundParameters(
                t_base=values["t_base"], d1=values["d1"], d2=values["d2"],
                l_max=values["l_max"], code=values.get("code", ""),
                metrics=deepcopy(values.get("metrics", {})))
        profile = ModelProfile(
            id="legacy_standalone", circuit="explicit_legacy_parameters",
            total_laps=total_laps, pit_loss=t_pit, alpha_fuel=alpha_fuel,
            gamma_track=gamma_track, t_ref=t_ref, compounds=compounds,
            provenance=SourceProvenance(source="caller:circuit_params",
                quality="legacy_unverified", notes="Caller parameters; no calibration claim."))
        self.circuit_params = params
        self.tyre_model = AnalyticalTyreModel(profile, t_track=t_track)
        self.evaluator = AnalyticalEvaluator(
            tyre_model=self.tyre_model, rules=rules, traffic_penalty=traffic_penalty)
        self.total_laps = self.evaluator.total_laps
        self.alpha_fuel = self.tyre_model.alpha_fuel
        self.gamma_track = self.tyre_model.gamma_track
        self.t_pit = self.evaluator.pit_loss
        self.rules = self.evaluator.rules

    @staticmethod
    def _strategy(compounds, stint_lengths=None):
        if stint_lengths is None:
            return compounds  # Shared evaluator checks shape and values.
        if not isinstance(compounds, (list, tuple)) or not isinstance(stint_lengths, (list, tuple)):
            raise ValueError("compounds and stint_lengths must be sequences")
        if len(compounds) != len(stint_lengths):
            raise ValueError("compounds and stint_lengths must have equal lengths")
        return list(zip(compounds, stint_lengths))

    def lap_time(self, compound: str, age: int, lap_idx: int, dirty_air: bool = False,
                 *, dirty_air_penalty: float = 0.35) -> float:
        if compound not in COMPOUNDS:
            raise ValueError(f"unknown compound {compound!r}")
        integer("age", age)
        integer("lap_idx", lap_idx, 1)
        if lap_idx > self.total_laps:
            raise ValueError("lap_idx must be within the race")
        if not isinstance(dirty_air, bool):
            raise ValueError("dirty_air must be boolean")
        penalty = finite_number("dirty_air_penalty", dirty_air_penalty, 0)
        value = self.tyre_model.predict_lap_time(compound, age, lap_idx, total_laps=self.total_laps)
        return float(value + (penalty if dirty_air else 0.0))

    def evaluate_stint(self, compound: str, length: int, start_lap: int,
                       *, initial_age: int = 0) -> float:
        if compound not in COMPOUNDS:
            raise ValueError(f"unknown compound {compound!r}")
        integer("length", length, 1)
        integer("start_lap", start_lap, 1)
        integer("initial_age", initial_age)
        if start_lap + length - 1 > self.total_laps:
            raise ValueError("stint extends beyond the race")
        return float(self.evaluator.stint_time(compound, length, start_lap, initial_age))

    def evaluate_strategy(self, compounds, stint_lengths=None, *, detailed=False,
                          pit_loss_overrides=None):
        score, details = self.evaluator.evaluate_strategy(
            self._strategy(compounds, stint_lengths), detailed=detailed,
            pit_loss_overrides=pit_loss_overrides)
        legacy_score = float(score) if details["is_valid"] else float("inf")
        return (legacy_score, details) if detailed else legacy_score

    def _result(self, strategy, *, evaluator=None, **metadata):
        evaluator = self.evaluator if evaluator is None else evaluator
        score, details = evaluator.evaluate_strategy(strategy, detailed=True)
        compounds = [compound for compound, _ in strategy]
        lengths = [int(length) for _, length in strategy]
        return {"stops": len(strategy) - 1, "compounds": compounds,
                "stint_lengths": lengths, "pit_laps": np.cumsum(lengths).tolist()[:-1],
                "total_time": float(score) if details["is_valid"] else float("inf"),
                "strategy": list(zip(compounds, lengths)), "objective_value": score,
                "race_time": details["race_time"], "is_valid": details["is_valid"],
                "violations": details["violations"], "details": details,
                "model_mode": "analytical", "configuration_hash": evaluator.configuration_hash,
                **metadata}

    def solve_bellman_dp(self, max_stops: int | None = None) -> Dict[str, Any]:
        """Exact for configured analytical rules; no override uses their stop range."""
        evaluator = self.evaluator
        if max_stops is not None:
            rules = replace(self.rules, max_stops=integer("max_stops", max_stops))
            evaluator = AnalyticalEvaluator(
                tyre_model=self.tyre_model, total_laps=self.total_laps, pit_loss=self.t_pit,
                traffic_penalty=self.evaluator.traffic_penalty, rules=rules)
        solver = AnalyticalDPSolver(evaluator)
        _, strategy = solver.solve()
        return self._result(strategy, evaluator=evaluator, reference_type=solver.reference_type,
                            states_evaluated=solver.states_evaluated)

    def solve_greedy(self) -> Dict[str, Any]:
        from thanh_vien_1_algorithm_ga.src.benchmark.run_comparison import greedy_strategy
        return self._result(greedy_strategy(self.evaluator), solver="greedy")

    def solve_adaptive_ga(self, generations: int = 150, pop_size: int = 50,
                          seed: int = 42, **optimizer_settings) -> Dict[str, Any]:
        from thanh_vien_1_algorithm_ga.src.ga_strategy.optimizer import AdaptiveGAOptimizer
        optimizer = AdaptiveGAOptimizer(
            self.evaluator, generations=generations, pop_size=pop_size, **optimizer_settings)
        strategy, _, details = optimizer.optimize(seed=seed)
        return self._result(strategy, solver="daga", optimizer_seed=seed,
            evaluation_count=details["evaluation_count"], runtime_seconds=details["runtime_seconds"],
            history=deepcopy(optimizer.history))

    def _monte_carlo_plans(self, strategies):
        generation = {}
        if strategies is None:
            # Historical <n>_stop names remain; plans come from the configured
            # model/rules/laps rather than fixed Monza contestant splits.
            strategies = {}
            for stops in range(self.rules.min_stops, self.rules.max_stops + 1):
                name = f"{stops}_stop"
                rules = replace(self.rules, min_stops=stops, max_stops=stops)
                evaluator = AnalyticalEvaluator(
                    tyre_model=self.tyre_model, total_laps=self.total_laps,
                    pit_loss=self.t_pit, traffic_penalty=self.evaluator.traffic_penalty, rules=rules)
                try:
                    _, strategies[name] = AnalyticalDPSolver(evaluator).solve()
                    generation[name] = {"status": "completed", "source": "exact_analytical_fixed_stop_dp"}
                except ValueError as error:
                    generation[name] = {"status": "infeasible", "error": str(error)}
        if not isinstance(strategies, Mapping) or not strategies:
            raise ValueError("strategies must be a nonempty name -> strategy mapping; no feasible defaults")
        plans = {}
        for name, plan in strategies.items():
            if not isinstance(name, str) or not name.strip():
                raise ValueError("strategy names must be nonempty strings")
            if isinstance(plan, Mapping):
                if "strategy" in plan:
                    plan = plan["strategy"]
                elif "compounds" in plan and "stint_lengths" in plan:
                    plan = self._strategy(plan["compounds"], plan["stint_lengths"])
                else:
                    raise ValueError(f"strategy {name!r} needs strategy or compounds/stint_lengths")
            elif (isinstance(plan, (list, tuple)) and len(plan) == 2
                  and isinstance(plan[0], (list, tuple))
                  and all(isinstance(c, str) for c in plan[0])
                  and isinstance(plan[1], (list, tuple))):
                plan = self._strategy(plan[0], plan[1])
            _, details = self.evaluator.evaluate_strategy(plan)
            if not details["is_valid"]:
                raise ValueError(f"strategy {name!r} is invalid: {details['violations']}")
            plans[name] = [(compound, int(length)) for compound, length in plan]
            generation.setdefault(name, {"status": "completed", "source": "caller_fixed_plan"})
        return plans, generation

    def simulate_monte_carlo_sc(
        self, num_simulations: int = 500, poisson_rate: float = 0.3, seed: int = 42,
        *, strategies=None, sc_pit_loss: float | None = None,
        sc_duration_laps: Tuple[int, int] = (3, 5),
    ) -> Dict[str, Any]:
        """Paired fixed-plan experiment: only pit costs change under lap windows.

        A generated schedule is reused for every named strategy, independently
        of mapping order. Overlapping windows never discount a stop twice.
        Defaults are shared-DP plans for each feasible configured stop count.
        These are analytical opportunities, NOT physical SC races.
        """
        from f1lab.experiments.statistics import compare_paired, summarize_samples

        count = integer("num_simulations", num_simulations, 1)
        rate = finite_number("poisson_rate", poisson_rate, 0)
        integer("seed", seed)
        if not isinstance(sc_duration_laps, (list, tuple)) or len(sc_duration_laps) != 2:
            raise ValueError("sc_duration_laps must be (minimum, maximum) inclusive")
        minimum, maximum = (integer("SC duration", value, 1) for value in sc_duration_laps)
        if minimum > maximum:
            raise ValueError("SC duration minimum must not exceed maximum")
        reduced_pit = finite_number("sc_pit_loss", self.t_pit * .5 if sc_pit_loss is None else sc_pit_loss, 0)
        if reduced_pit > self.t_pit:
            raise ValueError("sc_pit_loss must not exceed the nominal pit loss")
        plans, generation = self._monte_carlo_plans(strategies)
        rng = np.random.default_rng(seed)
        schedules = []
        for index in range(count):
            events = []
            if self.total_laps > 1:
                for _ in range(int(rng.poisson(rate))):
                    start = int(rng.integers(1, self.total_laps))
                    duration = int(rng.integers(minimum, maximum + 1))
                    events.append({"kind": "analytical_sc_pit_window", "start_lap": start,
                                   "end_lap": min(self.total_laps - 1, start + duration - 1)})
            schedules.append({"scenario_id": index, "events": events})
        values = {name: [] for name in plans}
        raw = []
        for scenario in schedules:
            overrides = {lap: reduced_pit for event in scenario["events"]
                         for lap in range(event["start_lap"], event["end_lap"] + 1)}
            for name, plan in plans.items():
                score, details = self.evaluator.evaluate_strategy(plan, pit_loss_overrides=overrides)
                values[name].append(float(details["race_time"]))
                raw.append({"scenario_id": scenario["scenario_id"], "strategy_id": name,
                            "status": "completed", "race_time_s": details["race_time"],
                            "objective_value": score, "pit_time_loss_s": details["pit_time_loss"],
                            "pit_discount_s": (len(plan) - 1) * self.t_pit - details["pit_time_loss"]})
        summaries = {}
        for name, samples in values.items():
            summaries[name] = {
                **summarize_samples(samples), "max": float(max(samples)),
                "requested_count": count, "executed_count": count,
                "successful_count": count, "failed_count": 0,
                "summary_quantity": "race_time_s_not_penalized_objective"}
        comparisons = [
            {"left": left, "right": right, **compare_paired(values[left], values[right])}
            for left, right in itertools.combinations(plans, 2)]
        result = {
            "schema_version": 1, "model_mode": "analytical",
            "scope": "analytical_pit_cost_only", "physical_sc": False, "paired": True,
            "strategy_mode": "fixed_plans_no_replanning", "strategies": plans,
            "strategy_generation": generation, "summaries": summaries,
            "schedules": schedules, "raw_runs": raw, "comparisons": comparisons,
            "requested_count": count * len(plans), "executed_count": count * len(plans),
            "successful_count": count * len(plans), "failed_count": 0,
            "configuration": self.evaluator.snapshot(),
            "configuration_hash": self.evaluator.configuration_hash,
            "monte_carlo_configuration": {
                "seed": seed, "poisson_rate_per_race": rate, "num_simulations": count,
                "sc_duration_laps": [minimum, maximum], "sc_pit_loss_s": reduced_pit},
            "warnings": [
                "Analytical pit-cost-only sensitivity experiment, not a physical safety-car simulation.",
                "No SC speed limits, field bunching, traffic, extra SC running time or adaptive replanning.",
                "Event frequency/duration/pit discount are uncalibrated caller-selected assumptions.",
                "Comparisons are exploratory paired tests; no multiple-test significance claim is made."]}
        # Keep result['1_stop']['mean'] where possible. Canonical summaries
        # always remain available even when a caller uses a reserved name.
        for name, summary in summaries.items():
            if name not in result:
                result[name] = summary
        return result

    def simulate_dirty_air_impact(self, clean_strategy: Tuple[List[str], List[int]],
                                  traffic_laps: int = 10, *, penalty_per_lap: float = 0.35) -> Dict[str, Any]:
        """Historical fixed per-lap surcharge, explicitly not dirty-air physics."""
        integer("traffic_laps", traffic_laps)
        if traffic_laps > self.total_laps:
            raise ValueError("traffic_laps cannot exceed the race length")
        penalty = finite_number("penalty_per_lap", penalty_per_lap, 0)
        compounds, lengths = clean_strategy
        clean_time = self.evaluate_strategy(compounds, lengths)
        if not np.isfinite(clean_time):
            raise ValueError("dirty-air sensitivity requires a valid clean strategy")
        delta = traffic_laps * penalty
        return {"clean_time": clean_time, "dirty_time": clean_time + delta, "delta": delta,
                "model_mode": "analytical", "scope": "fixed_per_lap_surcharge_not_dirty_air_physics"}


def __getattr__(name):
    # Preserve incidental legacy helper imports without another numerical path.
    if name in {"marginal_degradation", "closed_form_stint_lap_time", "fix_total_laps"}:
        from tyre import derivatives
        return getattr(derivatives, name)
    raise AttributeError(name)

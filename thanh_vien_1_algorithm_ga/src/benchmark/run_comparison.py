"""Analytical benchmark with equal search rules and raw per-seed evidence.

Run as a package: python -m thanh_vien_1_algorithm_ga.src.benchmark.run_comparison
Historical benchmark_results.json is never overwritten by default.
"""

import json
from pathlib import Path
import time

import numpy as np

from f1lab.config import load_model_profile
from f1lab.experiments.statistics import compare_paired, summarize_samples
from f1lab.schemas import COMPOUNDS, integer
from ..tyre_model.pirelli_physics import PirelliPhysicsTyreModel
from ..simulator.race_sim import F1RaceSimulator
from ..ga_strategy.optimizer import AdaptiveGAOptimizer
from ..ga_strategy.operators import repair_to_rules
from .dp_solver import BellmanDPSolver


class StandardGAOptimizer(AdaptiveGAOptimizer):
    """Fixed-rate variable-length GA: uniform initialization, no adaptation/chaos.

    Uses crossover, compound/pit/structure mutation, tournament selection and
    elitism on the same feasible domain as DAGA. Shared physics-aware repair is
    disclosed; this is not a claim that every heuristic component was removed.
    """

    def __init__(self, simulator, pop_size=60, generations=50, *, evaluation_budget=None):
        super().__init__(simulator, pop_size, generations, initial_pc=.80, min_pc=.80,
                         initial_pm=.15, min_pm=.15, adaptive=False, chaos=False,
                         evaluation_budget=evaluation_budget)
        self.pc, self.pm = .80, .15

    def _initial_population(self):
        population = []
        minimum = self.rules.min_stint_length
        lower = max(self.rules.min_stops + 1, self.rules.min_compounds)
        upper = min(self.rules.max_stops + 1, self.simulator.total_laps // minimum)
        if lower > upper:
            raise ValueError("no feasible initial population")
        for _ in range(self.pop_size):
            count = self.rng.randint(lower, upper)
            lengths = [minimum] * count
            for _ in range(self.simulator.total_laps - sum(lengths)):
                lengths[self.rng.randrange(count)] += 1
            population.append(self._repair([(self.rng.choice(COMPOUNDS), length) for length in lengths]))
        return population

    def optimize(self, seed=42, **kwargs):
        strategy, score, _ = super().optimize(seed=seed, **kwargs)
        return strategy, score


def greedy_strategy(sim):
    """Conservative one-stop target repaired to the scenario's declared rules."""
    import random
    n = sim.total_laps
    first = max(sim.rules.min_stint_length, min(n - sim.rules.min_stint_length,
                                               round(n * .49)))
    return repair_to_rules([("Medium", first), ("Hard", n - first)], n, sim.safe_limits,
                           sim.tyre_model.deg_coeffs, sim.rules, random.Random(0))


def run_greedy_heuristic(sim):
    return sim.evaluate_strategy(greedy_strategy(sim))[0]


def run_full_benchmark(track="Monza", num_seeds=15, *, profile_id=None, pop_size=60,
                       generations=45, output_path=None, t_track=None, pit_loss=None,
                       total_laps=None, rules=None):
    integer("num_seeds", num_seeds, 1)
    if profile_id is None:
        known = {"monza": "legacy_monza", "silverstone": "legacy_silverstone"}
        if not isinstance(track, str) or track.lower() not in known:
            raise ValueError("choose an explicit model profile for this circuit")
        profile_id = known[track.lower()]
    model = PirelliPhysicsTyreModel(profile=load_model_profile(profile_id), t_track=t_track)
    sim = F1RaceSimulator(total_laps=total_laps, pit_loss=pit_loss, tyre_model=model, rules=rules)
    dp = BellmanDPSolver(simulator=sim)
    started = time.perf_counter()
    dp_time, dp_strategy = dp.solve()
    dp_runtime = time.perf_counter() - started
    raw = []
    for seed in range(100, 100 + num_seeds):
        for name, cls in (("standard_ga", StandardGAOptimizer), ("daga_f1", AdaptiveGAOptimizer)):
            optimizer = cls(sim, pop_size=pop_size, generations=generations)
            outcome = optimizer.optimize(seed=seed)
            strategy, score = outcome[:2]
            _, details = sim.evaluate_strategy(strategy, detailed=True)
            raw.append({"solver": name, "seed": seed, "strategy": strategy, "score": score,
                        "gap_percent": (score - dp_time) / dp_time * 100,
                        "runtime_seconds": optimizer.best_details["runtime_seconds"],
                        "evaluation_count": optimizer.best_details["evaluation_count"],
                        "status": "completed" if details["is_valid"] else "invalid",
                        "details": details, "history": optimizer.history})
    summaries = {}
    for name in ("standard_ga", "daga_f1"):
        rows = [row for row in raw if row["solver"] == name]
        summary = summarize_samples([row["score"] for row in rows])
        summary.update(gap_percent=(summary["mean"] - dp_time) / dp_time * 100,
                       avg_runtime_s=float(np.mean([row["runtime_seconds"] for row in rows])),
                       evaluation_counts=[row["evaluation_count"] for row in rows],
                       invalid_count=sum(row["status"] != "completed" for row in rows))
        summary["eligible_for_ranking"] = summary["invalid_count"] == 0
        summary["summary_quantity"] = "penalized_objective_not_survivor_race_time"
        summaries[name] = summary
    if all(row["status"] == "completed" for row in raw):
        comparison = compare_paired([r["score"] for r in raw if r["solver"] == "standard_ga"],
                                    [r["score"] for r in raw if r["solver"] == "daga_f1"])
    else:
        comparison = {"status": "not_tested", "reason": "invalid_runs_present",
                      "p_value": None, "statistic": None, "pair_count": num_seeds}
    greedy = greedy_strategy(sim)
    greedy_time = sim.evaluate_strategy(greedy)[0]
    result = {
        "schema_version": 1, "track": model.track, "num_seeds": num_seeds,
        "configuration": sim.snapshot(), "configuration_hash": sim.configuration_hash,
        "benchmark_scope": "analytical_static_no_multicar_physics",
        "baseline_notes": "Both GAs use shared repair and operators; SGA has uniform initialization and fixed rates.",
        "dp_ground_truth": {"time": dp_time, "strategy": dp_strategy, "runtime_seconds": dp_runtime,
                            "reference_type": dp.reference_type, "states_evaluated": dp.states_evaluated},
        "greedy": {"time": greedy_time, "strategy": greedy,
                   "gap_percent": (greedy_time - dp_time) / dp_time * 100},
        **summaries, "wilcoxon_test": comparison, "raw_runs": raw,
    }
    if output_path is not None:
        path = Path(output_path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    return result


if __name__ == "__main__":
    results = run_full_benchmark(num_seeds=10,
                                 output_path=Path(__file__).resolve().parents[3] / "output/analytical_benchmark.json")
    print(json.dumps({key: value for key, value in results.items() if key != "raw_runs"}, indent=2))
"""Adaptive GA with isolated randomness and a shared analytical evaluator.

The SC helper models one discounted pit opportunity, not a full SC field model.
Completed laps remain immutable. Full event-driven replanning belongs to the
later race-engine phase described in implementation_plan.md.
"""

from copy import deepcopy
from dataclasses import asdict
import random
import time

import numpy as np

from f1lab.schemas import RuleConfig, finite_number, integer
from .operators import (
    CLIFF_LIMITS, COMPOUNDS, DEG_COEFFS, adaptive_crossover,
    capacity_aware_initialization, heuristic_weighted_initialization, repair_to_rules,
    tri_level_mutation, uniform_initialization,
)

_VARIANTS = ("v1", "v2")
_PRIORS = ("legacy", "uniform", "capacity_aware")


class AdaptiveGAOptimizer:
    def __init__(self, simulator, pop_size=60, generations=50,
                 initial_pc=.88, initial_pm=.25, min_pc=.65, min_pm=.08,
                 elitism_rate=.05, diversity_threshold=.15, *,
                 adaptive=True, chaos=True, split_merge=True, physics_repair=True,
                 evaluation_budget=None, variant="v1", init_prior=None):
        """``variant="v1"`` giữ nguyên hành vi đã kiểm toán (mốc 9.148 trial).

        ``variant="v2"`` (DAGA-v2): stint tối thiểu và giới hạn stop lấy từ RuleConfig trong mọi toán tử,
        mỗi toán tử được sửa chữa đúng một lần bằng ``repair_to_rules`` (không double-repair), không có
        ngưỡng merge 25/18, ``split_merge=False`` không làm giảm P_m, và prior khởi tạo mặc định là ``uniform``.
        ``init_prior``: ``legacy`` (65/30/5), ``uniform`` hoặc ``capacity_aware``; mặc định ``legacy`` cho v1,
        ``uniform`` cho v2.
        """
        if variant not in _VARIANTS:
            raise ValueError(f"variant must be one of {_VARIANTS}")
        if init_prior is None:
            init_prior = "legacy" if variant == "v1" else "uniform"
        if init_prior not in _PRIORS:
            raise ValueError(f"init_prior must be one of {_PRIORS}")
        if variant == "v1" and init_prior != "legacy":
            raise ValueError("DAGA-v1 is frozen for audit and only supports the legacy prior")
        self.variant, self.init_prior = variant, init_prior
        self.simulator = simulator
        self.pop_size = max(2, integer("pop_size", pop_size, 1))
        self.generations = integer("generations", generations, 1)
        for name, number in (("initial_pc", initial_pc), ("initial_pm", initial_pm),
                             ("min_pc", min_pc), ("min_pm", min_pm),
                             ("elitism_rate", elitism_rate), ("diversity_threshold", diversity_threshold)):
            if not 0 <= finite_number(name, number) <= 1:
                raise ValueError(f"{name} must be between 0 and 1")
        if min_pc > initial_pc or min_pm > initial_pm:
            raise ValueError("minimum crossover/mutation rates must not exceed initial rates")
        self.initial_pc, self.initial_pm = initial_pc, initial_pm
        self.min_pc, self.min_pm = min_pc, min_pm
        self.elitism_count = max(1, min(self.pop_size - 1, int(self.pop_size * elitism_rate)))
        self.diversity_threshold = diversity_threshold
        if not all(isinstance(value, bool) for value in (adaptive, chaos, split_merge, physics_repair)):
            raise ValueError("adaptive, chaos, split_merge and physics_repair must be boolean")
        self.adaptive, self.chaos, self.split_merge = adaptive, chaos, split_merge
        self.physics_repair = physics_repair
        self.evaluation_budget = None if evaluation_budget is None else integer(
            "evaluation_budget", evaluation_budget, self.pop_size)
        self.rng = random.Random()
        self.history = {}
        self.best_individual = self.best_details = None
        self.best_fitness = float("inf")
        self._refresh_model()

    def _refresh_model(self):
        self.cliff_limits = dict(getattr(self.simulator.tyre_model, "safe_limits", CLIFF_LIMITS))
        self.deg_coeffs = dict(getattr(self.simulator.tyre_model, "deg_coeffs", DEG_COEFFS))
        self.rules = getattr(self.simulator, "rules", RuleConfig())

    def _repair(self, individual):
        return repair_to_rules(individual, self.simulator.total_laps, self.cliff_limits,
                               self.deg_coeffs, self.rules, self.rng, physics_guided=self.physics_repair)

    def _calculate_diversity(self, population):
        if len(population) < 2:
            return 0.0
        distances = []
        for _ in range(min(35, len(population) * (len(population) - 1) // 2)):
            a, b = self.rng.sample(population, 2)
            count = min(len(a), len(b))
            structure = min(1, abs(len(a) - len(b)) / 2) * .35
            compounds = sum(a[i][0] != b[i][0] for i in range(count)) / max(1, count) * .35
            laps = min(1, sum(abs(a[i][1] - b[i][1]) for i in range(count))
                       / self.simulator.total_laps) * .30
            distances.append(min(1.0, structure + compounds + laps))
        return float(np.mean(distances))

    def _initial_population(self):
        if self.init_prior == "uniform":
            return [self._repair(i) for i in uniform_initialization(
                self.pop_size, self.simulator.total_laps, self.rules, rng=self.rng)]
        if self.init_prior == "capacity_aware":
            return [self._repair(i) for i in capacity_aware_initialization(
                self.pop_size, self.simulator.total_laps, self.rules, self.cliff_limits, rng=self.rng)]
        if self.variant == "v1" and not self.physics_repair:
            lower = max(self.rules.min_stops + 1, self.rules.min_compounds)
            upper = min(self.rules.max_stops + 1, self.simulator.total_laps // self.rules.min_stint_length)
            if lower > upper:
                raise ValueError("no feasible initial population")
            population = []
            for _ in range(self.pop_size):
                count = self.rng.randint(lower, upper)
                lengths = [self.rules.min_stint_length] * count
                for _ in range(self.simulator.total_laps - sum(lengths)):
                    lengths[self.rng.randrange(count)] += 1
                population.append(self._repair([(self.rng.choice(COMPOUNDS), length) for length in lengths]))
            return population
        if self.variant == "v2":
            population = heuristic_weighted_initialization(
                self.pop_size, self.simulator.total_laps, self.cliff_limits, self.deg_coeffs, rng=self.rng,
                min_stint_length=self.rules.min_stint_length, repair=False)
            return [self._repair(individual) for individual in population]
        population = heuristic_weighted_initialization(
            self.pop_size, self.simulator.total_laps, self.cliff_limits, self.deg_coeffs, rng=self.rng)
        return [self._repair(individual) for individual in population]

    def _children_v2(self, parent1, parent2, pc, pm):
        """DAGA-v2: toán tử không tự sửa chữa; mỗi đầu ra được sửa đúng một lần bằng ``repair_to_rules``."""
        n = self.simulator.total_laps
        a, b = adaptive_crossover(parent1, parent2, n, pc, self.cliff_limits, self.deg_coeffs,
                                  rng=self.rng, physics_repair=False)
        result = []
        for child in (self._repair(a), self._repair(b)):
            proposal = tri_level_mutation(child, n, pm, self.cliff_limits, self.deg_coeffs, rng=self.rng,
                                          physics_repair=False, rules=self.rules, allow_macro=self.split_merge)
            result.append(child if proposal == child else self._repair(proposal))
        return result

    def _children(self, parent1, parent2, pc, pm):
        if self.variant == "v2":
            return self._children_v2(parent1, parent2, pc, pm)
        a, b = adaptive_crossover(parent1, parent2, self.simulator.total_laps, pc,
                                  self.cliff_limits, self.deg_coeffs, rng=self.rng,
                                  physics_repair=self.physics_repair)
        result = []
        for child in (a, b):
            proposal = tri_level_mutation(child, self.simulator.total_laps, pm,
                                          self.cliff_limits, self.deg_coeffs, rng=self.rng,
                                          physics_repair=self.physics_repair)
            if not self.split_merge and len(proposal) != len(child):
                proposal = child
            result.append(self._repair(proposal))
        return result

    def optimize(self, seed=None, initial_pop=None, *, progress_callback=None):
        if seed is not None:
            integer("seed", seed)
        self.rng = random.Random(seed)
        self._refresh_model()
        started = time.perf_counter()
        self.history = {key: [] for key in (
            "best_time", "best_so_far", "avg_time", "diversity", "pc", "pm", "chaos_events", "evaluations")}
        if initial_pop is not None:
            if len(initial_pop) != self.pop_size:
                raise ValueError("initial_pop length must equal pop_size")
            population = [self._repair(individual) for individual in initial_pop]
        else:
            population = self._initial_population()
        best_score, best_strategy, best_details = float("inf"), None, None
        evaluations = 0
        for generation in range(self.generations):
            if self.evaluation_budget is not None and evaluations + self.pop_size > self.evaluation_budget:
                break
            evaluated = [(self.simulator.evaluate_strategy(individual), individual) for individual in population]
            evaluations += len(evaluated)
            evaluated.sort(key=lambda item: item[0][0])
            population = [item[1] for item in evaluated]
            scores = [item[0][0] for item in evaluated]
            if scores[0] < best_score:
                best_score = scores[0]
                best_strategy = list(population[0])
                best_details = dict(evaluated[0][0][1])
            valid = [item[0][0] for item in evaluated if item[0][1].get("is_valid", False)]
            diversity = self._calculate_diversity(population)
            progress = generation / max(1, self.generations - 1)
            pc = (self.min_pc + (self.initial_pc - self.min_pc) * (1 - progress ** 1.5)
                  if self.adaptive else self.initial_pc)
            pm = (self.min_pm + (self.initial_pm - self.min_pm) * (1 - progress ** 1.2)
                  if self.adaptive else self.initial_pm)
            if self.chaos and diversity < self.diversity_threshold and generation < int(self.generations * .70):
                pm = min(.65, pm * 2.5)
                self.history["chaos_events"].append(generation)
            for key, value in (("best_time", scores[0]), ("best_so_far", best_score),
                               ("avg_time", float(np.mean(valid)) if valid else scores[0]),
                               ("diversity", diversity), ("pc", pc), ("pm", pm), ("evaluations", evaluations)):
                self.history[key].append(value)
            if progress_callback is not None:
                progress_callback({"generation": generation, "evaluations": evaluations, "best_time": best_score})
            if generation == self.generations - 1:
                break
            next_population = [list(individual) for individual in population[:self.elitism_count]]
            while len(next_population) < self.pop_size:
                # Indices refer to the fitness-sorted population.
                p1 = population[min(self.rng.sample(range(self.pop_size), min(3, self.pop_size)))]
                p2 = population[min(self.rng.sample(range(self.pop_size), min(3, self.pop_size)))]
                for child in self._children(p1, p2, pc, pm):
                    if len(next_population) < self.pop_size:
                        next_population.append(child)
            population = next_population
        best_details.update(runtime_seconds=time.perf_counter() - started, evaluation_count=evaluations,
                            optimizer_seed=seed, rules=asdict(self.rules),
                            physics_repair=self.physics_repair, variant=self.variant,
                            init_prior=self.init_prior,
                            repair_scope="gradient_guided" if self.physics_repair else "neutral_feasibility")
        self.best_individual, self.best_fitness, self.best_details = best_strategy, best_score, best_details
        return best_strategy, best_score, best_details

    def warm_start_optimize(self, current_lap, sc_pit_loss=12.5, warm_generations=15,
                            current_strategy=None, *, seed=None):
        """Freeze completed laps and test a single discounted pit opportunity.

        At an exact scheduled pit boundary the stop has NOT yet been serviced.
        Candidate suffixes use current total_laps; no past stint is repaired.
        This analytical helper still compares immediate-box candidates against
        the existing stay-out plan, not a full receding-horizon race policy.
        """
        started = time.perf_counter()
        integer("current_lap", current_lap)
        integer("warm_generations", warm_generations, 1)
        finite_number("sc_pit_loss", sc_pit_loss, 0)
        self._refresh_model()
        rng = random.Random(seed) if seed is not None else self.rng
        base = deepcopy(current_strategy or self.best_individual)
        if base is None:
            # A baseline must be valid under this scenario, never a hard-coded Monza split.
            base = repair_to_rules([], self.simulator.total_laps,
                                   self.cliff_limits, self.deg_coeffs, self.rules, rng)
        _, base_details = self.simulator.evaluate_strategy(base)
        if not base_details["is_valid"]:
            raise ValueError("warm-start requires a valid baseline strategy")
        n = self.simulator.total_laps
        lap = min(current_lap, n)
        if lap == 0 or lap >= n:
            score, detail = self.simulator.evaluate_strategy(base)
            detail.update(is_warm_start=True, pit_at_sc=False, sc_lap=lap,
                          sc_pit_loss=sc_pit_loss, full_strategy=base,
                          recommendation="RACE COMPLETED - NO ACTION" if lap >= n else "RACE NOT STARTED",
                          runtime_seconds=time.perf_counter() - started)
            return base, score, detail

        past = []
        remaining = lap
        for compound, length in base:
            taken = min(length, remaining)
            if taken:
                past.append((compound, taken))
            remaining -= taken
            if remaining == 0:
                break
        # Only the boundary at lap receives a discount; prior/later pit costs stay unchanged.
        def evaluate(candidate):
            return self.simulator.evaluate_strategy(candidate, pit_loss_overrides={lap: sc_pit_loss})

        best_score, best_details = evaluate(base)
        best = list(base)
        past_length = 0
        base_boxes = False
        for _, length in base[:-1]:
            past_length += length
            base_boxes |= past_length == lap
        pit_at_sc = base_boxes
        remaining_laps = n - lap
        max_future_stints = min(self.rules.max_stops + 1 - len(past),
                                remaining_laps // self.rules.min_stint_length)
        if past[-1][1] >= self.rules.min_stint_length and max_future_stints >= 1:
            # Small randomized suffix search with immutable prefix and shared evaluator.
            # Include all one-stint compounds and balanced two-stint candidates.
            suffixes = [[(c, remaining_laps)] for c in COMPOUNDS]
            if max_future_stints >= 2:
                for a in COMPOUNDS:
                    for b in COMPOUNDS:
                        first = remaining_laps // 2
                        suffixes.append([(a, first), (b, remaining_laps - first)])
            for _ in range(warm_generations * 12):
                count = rng.randint(1, max_future_stints)
                lengths = [self.rules.min_stint_length] * count
                for _ in range(remaining_laps - sum(lengths)):
                    lengths[rng.randrange(count)] += 1
                suffixes.append([(rng.choice(COMPOUNDS), length) for length in lengths])
            for suffix in suffixes:
                candidate = past + suffix
                score, detail = evaluate(candidate)
                if detail["is_valid"] and score < best_score:
                    best, best_score, best_details, pit_at_sc = candidate, score, detail, True
        best_details.update(is_warm_start=True, pit_at_sc=pit_at_sc, sc_lap=lap,
                            sc_pit_loss=sc_pit_loss, full_strategy=best,
                            frozen_prefix=past,
                            recommendation="BOX THIS LAP (SC PIT OPPORTUNITY)" if pit_at_sc else "STAY OUT",
                            runtime_seconds=time.perf_counter() - started,
                            warm_start_scope="immediate_box_vs_existing_stay_plan")
        return best, best_score, best_details


DAGAOptimizer = AdaptiveGAOptimizer
F1StrategyGAOptimizer = AdaptiveGAOptimizer
"""Exact stint-level Bellman reference for the declared analytical problem only."""

from dataclasses import replace
from functools import lru_cache
import math

from ..schemas import COMPOUNDS, integer
from .evaluators import AnalyticalEvaluator


class AnalyticalDPSolver:
    def __init__(self, evaluator: AnalyticalEvaluator):
        self.evaluator = evaluator
        self.reference_type = "exact_analytical"
        self.states_evaluated = 0

    def solve(self, max_stops=None):
        evaluator = self.evaluator
        rules = evaluator.rules if max_stops is None else replace(
            evaluator.rules, max_stops=integer("max_stops", max_stops))
        n = evaluator.total_laps
        minimum = rules.min_stint_length
        if n < max(rules.min_stops + 1, rules.min_compounds) * minimum:
            raise ValueError("no feasible analytical strategy for the requested laps and rules")
        # Model may have changed temperature since constructing this solver.
        limits = dict(evaluator.safe_limits)
        costs = {}
        for start in range(1, n + 1):
            for compound in COMPOUNDS:
                maximum = n - start + 1
                if rules.cliff_mode == "hard":
                    maximum = min(maximum, limits[compound])
                for length in range(minimum, maximum + 1):
                    costs[start, compound, length] = (evaluator.stint_time(compound, length, start)
                                                     + rules.cliff_penalty(length, limits[compound]))
        actions = {}

        @lru_cache(maxsize=None)
        def value(start, used_stints, mask, previous):
            remaining = n - start + 1
            if used_stints >= rules.max_stops + 1 or remaining < minimum:
                return math.inf
            best = math.inf
            for ci, compound in enumerate(COMPOUNDS):
                if not rules.allow_same_compound and compound == previous:
                    continue
                next_mask = mask | (1 << ci)
                maximum = remaining if rules.cliff_mode == "soft" else min(remaining, limits[compound])
                for length in range(minimum, maximum + 1):
                    stint_cost = costs[start, compound, length]
                    if length == remaining:
                        if used_stints < rules.min_stops or next_mask.bit_count() < rules.min_compounds:
                            continue
                        candidate = stint_cost
                    else:
                        if remaining - length < minimum:
                            continue
                        candidate = (stint_cost + evaluator.pit_loss + evaluator.traffic_penalty
                                     + value(start + length, used_stints + 1, next_mask, compound))
                    if candidate < best:
                        best = candidate
                        actions[start, used_stints, mask, previous] = (compound, length, next_mask)
            return best

        score = value(1, 0, 0, "")
        self.states_evaluated = value.cache_info().currsize
        if not math.isfinite(score):
            raise ValueError("no feasible analytical strategy for the requested laps and rules")
        strategy = []
        state = (1, 0, 0, "")
        while state[0] <= n:
            compound, length, mask = actions[state]
            strategy.append((compound, length))
            state = (state[0] + length, state[1] + 1, mask, compound)
        return float(score), strategy
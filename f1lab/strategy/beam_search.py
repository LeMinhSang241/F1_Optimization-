"""Deterministic surrogate beam search: a strong non-evolutionary baseline.

The search builds a strategy stint by stint. A prefix covers ``s`` laps; its heuristic
value is the objective of its best *completion* (every completion is a full, legal
strategy scored by the shared ``evaluate_strategy``), so the same code works for the
analytical evaluator and for the geometry-aware ``TrackBasedEvaluator`` surrogate and
no model-specific partial-cost function is needed.

Properties (all verified in tests/test_beam_and_v2_ga.py):

* no randomness: the result depends only on the evaluator and the settings;
* every returned strategy is valid under the evaluator's ``RuleConfig``;
* the best complete strategy ever evaluated is returned, so the score never gets worse
  when the beam widens (monotone in ``beam_width`` for nested beams is NOT claimed);
* it is a heuristic: it is NOT exact. On the analytical model, use ``AnalyticalDPSolver``
  for the exact reference.
"""

import math

from ..schemas import COMPOUNDS, integer


class SurrogateBeamSearch:
    def __init__(self, evaluator, beam_width=16, length_candidates=24, *, evaluation_budget=None):
        self.evaluator = evaluator
        self.beam_width = integer("beam_width", beam_width, 1)
        self.length_candidates = integer("length_candidates", length_candidates, 2)
        self.evaluation_budget = None if evaluation_budget is None else integer(
            "evaluation_budget", evaluation_budget, 1)
        self.evaluations = 0
        self.best_details = None
        self.history = {"level": [], "best_so_far": [], "evaluations": [], "beam_size": []}
        self._cache = {}

    # -- evaluation -------------------------------------------------------------------
    def _out_of_budget(self):
        return self.evaluation_budget is not None and self.evaluations >= self.evaluation_budget

    def _score(self, strategy):
        """Objective of a complete strategy; ``inf`` if invalid. Memoised, counted once."""
        key = tuple(strategy)
        if key not in self._cache:
            if self._out_of_budget():
                return math.inf
            score, details = self.evaluator.evaluate_strategy(list(key))
            self.evaluations += 1
            self._cache[key] = score if details.get("is_valid", False) else math.inf
        return self._cache[key]

    # -- candidate generation ---------------------------------------------------------
    def _cap(self, compound, remaining):
        rules = self.evaluator.rules
        cap = remaining
        if rules.cliff_mode == "hard":
            cap = min(cap, int(self.evaluator.safe_limits[compound]))
        return cap

    def _lengths(self, low, high):
        """All lengths if the range is small; otherwise an evenly spaced grid including both ends."""
        if high < low:
            return []
        if high - low + 1 <= self.length_candidates:
            return list(range(low, high + 1))
        step = (high - low) / (self.length_candidates - 1)
        return sorted({low + round(i * step) for i in range(self.length_candidates)})

    def _completions(self, prefix, covered):
        """Legal full strategies that extend ``prefix``: one more stint, or an even two-stint tail."""
        rules, n = self.evaluator.rules, self.evaluator.total_laps
        minimum = rules.min_stint_length
        remaining = n - covered
        used = len(prefix)
        previous = prefix[-1][0] if prefix else ""
        out = []
        for c in COMPOUNDS:
            if not rules.allow_same_compound and c == previous:
                continue
            if minimum <= remaining <= self._cap(c, remaining):
                out.append(prefix + [(c, remaining)])
        if used + 2 <= rules.max_stops + 1 and remaining >= 2 * minimum:
            half = remaining // 2
            for a in COMPOUNDS:
                if not rules.allow_same_compound and a == previous:
                    continue
                for b in COMPOUNDS:
                    if not rules.allow_same_compound and a == b:
                        continue
                    la, lb = half, remaining - half
                    if la <= self._cap(a, la) and lb <= self._cap(b, lb):
                        out.append(prefix + [(a, la), (b, lb)])
        return out

    def _expansions(self, prefix, covered):
        rules, n = self.evaluator.rules, self.evaluator.total_laps
        minimum = rules.min_stint_length
        previous = prefix[-1][0] if prefix else ""
        remaining = n - covered
        for c in COMPOUNDS:
            if not rules.allow_same_compound and c == previous:
                continue
            high = min(self._cap(c, remaining - minimum), remaining - minimum)  # leave room for a next stint
            for length in self._lengths(minimum, high):
                yield prefix + [(c, length)], covered + length

    # -- search -----------------------------------------------------------------------
    def solve(self, *, progress_callback=None, cancel_check=None):
        rules, n = self.evaluator.rules, self.evaluator.total_laps
        if n < max(rules.min_stops + 1, rules.min_compounds) * rules.min_stint_length:
            raise ValueError("no feasible strategy for the requested laps and rules")
        self.evaluations = 0
        self.best_details = None
        self.history = {"level": [], "best_so_far": [], "evaluations": [], "beam_size": []}
        self._cache = {}
        best_score, best = math.inf, None

        def check_cancelled():
            if cancel_check is not None and cancel_check():
                raise InterruptedError("optimization cancelled")

        def consider(strategy):
            nonlocal best_score, best
            check_cancelled()
            before = self.evaluations
            value = self._score(strategy)
            if value < best_score or (value == best_score and best is not None and tuple(strategy) < tuple(best)):
                best_score, best = value, list(strategy)
            if (progress_callback is not None and self.evaluations > before
                    and self.evaluations % 64 == 0):
                progress_callback({"level": current_level, "evaluations": self.evaluations, "best_time": best_score})
            return value

        current_level = 0
        if rules.min_stops == 0 and rules.min_compounds <= 1:
            for c in COMPOUNDS:
                if rules.min_stint_length <= n <= self._cap(c, n):
                    consider([(c, n)])
                if self._out_of_budget():
                    break
            if progress_callback is not None:
                progress_callback({"level": 0, "evaluations": self.evaluations, "best_time": best_score})

        beam = [([], 0)]
        for level in range(1, rules.max_stops + 1):  # level = number of stints fixed before a completion
            if self._out_of_budget():
                break
            current_level = level
            scored = []
            for prefix, covered in beam:
                check_cancelled()
                for child, child_covered in self._expansions(prefix, covered):
                    values = [consider(c) for c in self._completions(child, child_covered)]
                    heuristic = min(values, default=math.inf)
                    if math.isfinite(heuristic):
                        scored.append((heuristic, tuple(child), child, child_covered))
                    if self._out_of_budget():
                        break
                if self._out_of_budget():
                    break
            self.history["level"].append(level)
            self.history["best_so_far"].append(best_score)
            self.history["evaluations"].append(self.evaluations)
            scored.sort(key=lambda item: (item[0], item[1]))
            unique, seen = [], set()
            for item in scored:
                if item[1] not in seen:
                    seen.add(item[1]); unique.append((item[2], item[3]))
                if len(unique) == self.beam_width:
                    break
            self.history["beam_size"].append(len(unique))
            if progress_callback is not None:
                progress_callback({"level": level, "evaluations": self.evaluations, "best_time": best_score})
            if not unique or self._out_of_budget():
                break
            beam = unique
        if best is None:
            raise ValueError("no feasible strategy found by beam search")
        _, details = self.evaluator.evaluate_strategy(best, detailed=False)
        details = dict(details)
        details.update(evaluation_count=self.evaluations, beam_width=self.beam_width,
                       length_candidates=self.length_candidates, solver="beam", exact=False,
                       deterministic=True)
        self.best_details = details
        return best, best_score, details

    def optimize(self, seed=None, *, progress_callback=None, cancel_check=None, **_):
        """Optimizer-style entry point; ``seed`` is accepted for API symmetry and ignored (deterministic)."""
        return self.solve(progress_callback=progress_callback, cancel_check=cancel_check)

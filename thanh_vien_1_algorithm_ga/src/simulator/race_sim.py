"""Backward-compatible analytical simulator (not a multi-car physics engine)."""

from f1lab.strategy.evaluators import AnalyticalEvaluator


class F1RaceSimulator(AnalyticalEvaluator):
    """Keep the historical name and tuple result while sharing validated scoring."""
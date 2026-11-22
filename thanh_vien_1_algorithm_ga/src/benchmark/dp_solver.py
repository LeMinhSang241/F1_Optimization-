"""Compatibility adapter for the exact, explicitly constrained analytical DP."""

from f1lab.strategy.dp import AnalyticalDPSolver
from f1lab.strategy.evaluators import AnalyticalEvaluator


class BellmanDPSolver(AnalyticalDPSolver):
    def __init__(self, tyre_model=None, traffic_penalty=0.0, *, simulator=None,
                 total_laps=None, pit_loss=None, rules=None):
        evaluator = simulator if simulator is not None else AnalyticalEvaluator(
            total_laps=total_laps, pit_loss=pit_loss, tyre_model=tyre_model,
            traffic_penalty=traffic_penalty, rules=rules)
        super().__init__(evaluator)
        self.model = evaluator.tyre_model
        self.N = evaluator.total_laps
        self.pit_loss = evaluator.pit_loss
        self.traffic_penalty = evaluator.traffic_penalty
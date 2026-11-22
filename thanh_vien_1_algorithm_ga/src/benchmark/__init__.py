"""Module benchmark của Thành viên 1."""
from .dp_solver import BellmanDPSolver


def __getattr__(name):
    if name in {'run_full_benchmark', 'run_greedy_heuristic', 'StandardGAOptimizer'}:
        from . import run_comparison
        return getattr(run_comparison, name)
    raise AttributeError(name)

__all__ = ['BellmanDPSolver', 'run_full_benchmark', 'run_greedy_heuristic', 'StandardGAOptimizer']

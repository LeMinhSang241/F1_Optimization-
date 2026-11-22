"""Statistical summaries that never invent significance on test failure."""

import math

import numpy as np
from scipy import stats


def summarize_samples(values, confidence=.95):
    if not 0 < confidence < 1:
        raise ValueError("confidence must lie strictly between 0 and 1")
    array = np.asarray(values, dtype=float)
    if array.ndim != 1 or not len(array) or not np.all(np.isfinite(array)):
        raise ValueError("samples must be a nonempty finite one-dimensional array")
    n = len(array)
    mean = float(np.mean(array))
    std = float(np.std(array, ddof=1)) if n > 1 else None
    margin = float(stats.t.ppf((1 + confidence) / 2, n - 1) * std / math.sqrt(n)) if n > 1 else None
    return {"sample_count": n, "mean": mean, "std": std,
            "median": float(np.median(array)), "best": float(np.min(array)),
            "p5": float(np.percentile(array, 5)), "p95": float(np.percentile(array, 95)),
            "confidence": confidence, "ci_method": "student_t_mean" if n > 1 else None,
            "mean_ci": [mean - margin, mean + margin] if margin is not None else None}


def compare_paired(left, right, *, alternative="two-sided", tolerance=1e-9):
    """Wilcoxon on explicitly paired observations, with auditable non-test states.

    Positive differences mean left is slower. Equal floating-point optima within
    tolerance are treated as ties rather than evidence for either optimizer.
    """
    if alternative not in ("two-sided", "greater", "less"):
        raise ValueError("invalid alternative")
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("tolerance must be finite and nonnegative")
    a, b = np.asarray(left, dtype=float), np.asarray(right, dtype=float)
    if a.ndim != 1 or b.ndim != 1 or len(a) != len(b):
        raise ValueError("paired samples must be one-dimensional and have equal lengths")
    if not np.all(np.isfinite(a)) or not np.all(np.isfinite(b)):
        raise ValueError("paired samples must be finite; report failures separately, do not drop them silently")
    difference = a - b
    difference[np.abs(difference) <= tolerance] = 0.0
    result = {"method": "wilcoxon", "alternative": alternative, "pair_count": len(a),
              "nonzero_pair_count": int(np.count_nonzero(difference)),
              "mean_difference": float(np.mean(difference)) if len(a) else None,
              "statistic": None, "p_value": None, "status": "not_tested", "reason": None}
    if len(a) < 2:
        result["reason"] = "insufficient_pairs"
    elif not np.any(difference):
        result["reason"] = "all_differences_within_tolerance"
    else:
        try:
            test = stats.wilcoxon(difference, alternative=alternative, zero_method="wilcox")
            if not math.isfinite(float(test.pvalue)):
                result["reason"] = "nonfinite_test_result"
            else:
                result.update(status="ok", statistic=float(test.statistic), p_value=float(test.pvalue))
        except ValueError as error:
            result["reason"] = str(error)
    return result
from typing import Dict
import numpy as np


def calculate_metrics(y_true: np.ndarray, y_pred: np.ndarray, num_params: int = 3) -> Dict[str, float]:
    """Compute regression goodness-of-fit and information-criterion metrics safely."""
    if isinstance(num_params, bool) or not isinstance(num_params, (int, np.integer)) or int(num_params) < 0:
        raise ValueError("num_params must be a non-negative integer")
    p = int(num_params)

    yt = np.asarray(y_true, dtype=np.float64).ravel()
    yp = np.asarray(y_pred, dtype=np.float64).ravel()
    if yt.shape != yp.shape:
        raise ValueError(f"shape mismatch between y_true {yt.shape} and y_pred {yp.shape}")
    m = int(yt.size)
    if m == 0:
        raise ValueError("y_true and y_pred must be non-empty")
    if not (np.all(np.isfinite(yt)) and np.all(np.isfinite(yp))):
        raise ValueError("y_true and y_pred must contain only finite values")

    residuals = yt - yp
    ss_res = float(np.sum(residuals ** 2))
    ss_tot = float(np.sum((yt - np.mean(yt)) ** 2))

    if ss_tot > 0.0:
        r2 = float(1.0 - (ss_res / ss_tot))
    else:
        r2 = 1.0 if ss_res <= 1e-15 else 0.0

    # num_params already includes the intercept; residual degrees of freedom are m - p.
    if m > max(1, p):
        r2_adj = float(1.0 - (1.0 - r2) * ((m - 1) / (m - p)))
    else:
        r2_adj = float(r2)

    rmse = float(np.sqrt(ss_res / m))
    mae = float(np.mean(np.abs(residuals)))

    eps = 1e-12
    nonzero = np.abs(yt) > eps
    if np.any(nonzero):
        mape = float(np.mean(np.abs(residuals[nonzero] / yt[nonzero])) * 100.0)
    else:
        mape = float("nan")

    mse_floor = max(ss_res / m, eps)
    aic = float(m * np.log(mse_floor) + 2 * p)
    bic = float(m * np.log(mse_floor) + p * np.log(m))

    return {
        "r2": r2,
        "r2_adj": r2_adj,
        "rmse": rmse,
        "mae": mae,
        "mape": mape,
        "aic": aic,
        "bic": bic,
        "ss_res": ss_res,
        "sample_size": m,
    }

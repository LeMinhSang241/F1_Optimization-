from typing import Any, Dict, Iterable, List, Optional, Tuple
import numpy as np
from scipy.optimize import nnls as _scipy_nnls

from tyre.metrics import calculate_metrics


def _validate_1d_finite(name: str, values: Iterable[float]) -> np.ndarray:
    arr = np.asarray(values, dtype=np.float64).ravel()
    if arr.size == 0:
        raise ValueError(f"{name} must be non-empty")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} must contain only finite values")
    return arr


def _validate_drivers(drivers: Iterable[Any], expected_len: int) -> np.ndarray:
    raw = list(drivers)
    if len(raw) != expected_len:
        raise ValueError(f"drivers length ({len(raw)}) must match sample count ({expected_len})")
    cleaned: List[str] = []
    for idx, item in enumerate(raw):
        if item is None:
            raise ValueError(f"drivers[{idx}] cannot be None")
        text = str(item).strip()
        if not text:
            raise ValueError(f"drivers[{idx}] cannot be empty")
        cleaned.append(text)
    return np.asarray(cleaned, dtype=object)


def isolate_response_variable(
    t_lap: np.ndarray,
    lap_index: np.ndarray,
    n_total: int,
    alpha_fuel: float,
    gamma_track: float,
) -> np.ndarray:
    t = _validate_1d_finite("t_lap", t_lap)
    laps = _validate_1d_finite("lap_index", lap_index)
    if t.shape != laps.shape:
        raise ValueError("t_lap and lap_index must have the same length")
    return t - float(alpha_fuel) * (int(n_total) - laps) + float(gamma_track) * laps


def compute_age_weights(tyre_age: np.ndarray, l_max: float) -> np.ndarray:
    age = _validate_1d_finite("tyre_age", tyre_age)
    l_val = float(l_max)
    if not np.isfinite(l_val) or l_val <= 0.0:
        raise ValueError("l_max must be finite and > 0")
    ratio = np.maximum(0.0, (age - l_val) / 5.0)
    return 1.0 / (1.0 + 0.5 * (ratio ** 2))


def compute_huber_weights(residuals: np.ndarray, delta_huber: float = 1.2) -> np.ndarray:
    res = _validate_1d_finite("residuals", residuals)
    delta = float(delta_huber)
    if not np.isfinite(delta) or delta <= 0.0:
        raise ValueError("delta_huber must be finite and > 0")
    abs_res = np.abs(res)
    weights = np.ones_like(abs_res)
    mask = abs_res > delta
    weights[mask] = delta / (abs_res[mask] + 1e-12)
    return weights


def _solve_weighted_nnls(
    x_mat: np.ndarray,
    y: np.ndarray,
    weights: np.ndarray,
    tikhonov_lambda: float = 0.0,
) -> Tuple[np.ndarray, float]:
    """Solve min_{beta >= 0} sum_i w_i (y_i - x_i^T beta)^2 + lambda ||beta||_2^2 via scipy.optimize.nnls."""
    sw = np.sqrt(np.maximum(weights, 0.0))
    a_mat = x_mat * sw[:, None]
    b_vec = y * sw
    if tikhonov_lambda > 0.0:
        p = x_mat.shape[1]
        a_mat = np.vstack([a_mat, np.sqrt(tikhonov_lambda) * np.eye(p, dtype=np.float64)])
        b_vec = np.concatenate([b_vec, np.zeros(p, dtype=np.float64)])
    beta, rnorm = _scipy_nnls(a_mat, b_vec)
    return np.asarray(beta, dtype=np.float64), float(rnorm)


def check_nnls_kkt(
    x_mat: np.ndarray,
    y: np.ndarray,
    beta: np.ndarray,
    weights: np.ndarray,
    tikhonov_lambda: float = 0.0,
    tol: float = 1e-7,
) -> Dict[str, Any]:
    """Verify Karush-Kuhn-Tucker optimality conditions for non-negative ridge WLS."""
    x = np.asarray(x_mat, dtype=np.float64)
    yv = np.asarray(y, dtype=np.float64).ravel()
    bv = np.asarray(beta, dtype=np.float64).ravel()
    wv = np.asarray(weights, dtype=np.float64).ravel()
    residual = x @ bv - yv
    grad = x.T @ (wv * residual) + float(tikhonov_lambda) * bv
    primal_min = float(np.min(bv))
    dual_min = float(np.min(grad))
    comp_max = float(np.max(np.abs(bv * grad)))
    satisfied = (primal_min >= -tol) and (dual_min >= -tol) and (comp_max <= tol)
    return {
        "satisfied": bool(satisfied),
        "primal_min": primal_min,
        "dual_min": dual_min,
        "complementarity_max": comp_max,
        "gradient": grad,
    }


def predict_isolated(
    fit_result: Dict[str, Any],
    tyre_age: np.ndarray,
    drivers: Optional[Iterable[Any]] = None,
) -> np.ndarray:
    """Predict fuel- & track-isolated lap time from fitted parameters and optional driver pace effects."""
    age = _validate_1d_finite("tyre_age", tyre_age)
    pred = float(fit_result["t_base"]) + float(fit_result["d1"]) * age + float(fit_result["d2"]) * (age ** 2)
    effects = fit_result.get("driver_effects")
    if drivers is not None and effects:
        drv = _validate_drivers(drivers, age.size)
        offsets = np.array([float(effects.get(str(d), 0.0)) for d in drv], dtype=np.float64)
        pred = pred + offsets
    return pred


class WLSFitter:
    """Weighted Huber-IRLS tyre degradation fitter with Exact NNLS and optional driver fixed effects."""

    def __init__(
        self,
        tikhonov_lambda: float = 1e-9,
        delta_huber: float = 1.2,
        max_irls_iter: int = 25,
        tol: float = 1e-7,
        solver: str = "nnls",
    ) -> None:
        if solver not in ("nnls", "legacy_clipped"):
            raise ValueError("solver must be 'nnls' or 'legacy_clipped'")
        if not np.isfinite(tikhonov_lambda) or tikhonov_lambda < 0.0:
            raise ValueError("tikhonov_lambda must be finite and >= 0")
        if not np.isfinite(delta_huber) or delta_huber <= 0.0:
            raise ValueError("delta_huber must be finite and > 0")
        if isinstance(max_irls_iter, bool) or int(max_irls_iter) < 1:
            raise ValueError("max_irls_iter must be >= 1")
        if not np.isfinite(tol) or tol <= 0.0:
            raise ValueError("tol must be finite and > 0")
        self.tikhonov_lambda = float(tikhonov_lambda)
        self.delta_huber = float(delta_huber)
        self.max_irls_iter = int(max_irls_iter)
        self.tol = float(tol)
        self.solver = solver

    def _fit_legacy_clipped(
        self,
        age: np.ndarray,
        y: np.ndarray,
        w_age: np.ndarray,
        use_huber: bool,
    ) -> Dict[str, Any]:
        m = age.size
        x_mat = np.column_stack([np.ones(m, dtype=np.float64), age, age ** 2])
        eye3 = np.eye(3, dtype=np.float64)
        w_huber = np.ones(m, dtype=np.float64)
        beta = np.zeros(3, dtype=np.float64)
        w = w_age.copy()
        iterations = 0
        converged = False

        for it in range(1, self.max_irls_iter + 1):
            iterations = it
            w = w_age * w_huber
            x_w = x_mat.T * w
            xtwx = x_w @ x_mat + self.tikhonov_lambda * eye3
            xtwy = x_w @ y
            new_beta = np.maximum(0.0, np.linalg.solve(xtwx, xtwy))
            diff = float(np.linalg.norm(new_beta - beta))
            beta = new_beta
            if not use_huber or diff < self.tol:
                converged = True
                break
            w_huber = compute_huber_weights(y - x_mat @ beta, self.delta_huber)

        y_pred = x_mat @ beta
        metrics = calculate_metrics(y, y_pred, num_params=3)
        return {
            "t_base": float(beta[0]),
            "d1": float(beta[1]),
            "d2": float(beta[2]),
            "beta": beta,
            "weights": w,
            "metrics": metrics,
            "y_pred": y_pred,
            "solver": "legacy_clipped",
            "iterations": iterations,
            "converged": converged,
            "driver_effects": None,
            "driver_intercepts": None,
            "num_params": 3,
        }

    def _fit_pooled_nnls(
        self,
        age: np.ndarray,
        y: np.ndarray,
        w_age: np.ndarray,
        use_huber: bool,
    ) -> Dict[str, Any]:
        m = age.size
        x_mat = np.column_stack([np.ones(m, dtype=np.float64), age, age ** 2])
        w_huber = np.ones(m, dtype=np.float64)
        beta = np.zeros(3, dtype=np.float64)
        w = w_age.copy()
        iterations = 0
        converged = False

        for it in range(1, self.max_irls_iter + 1):
            iterations = it
            w = w_age * w_huber
            new_beta, _ = _solve_weighted_nnls(x_mat, y, w, self.tikhonov_lambda)
            diff = float(np.linalg.norm(new_beta - beta))
            beta = new_beta
            if not use_huber or diff < self.tol:
                converged = True
                break
            w_huber = compute_huber_weights(y - x_mat @ beta, self.delta_huber)

        y_pred = x_mat @ beta
        metrics = calculate_metrics(y, y_pred, num_params=3)
        return {
            "t_base": float(beta[0]),
            "d1": float(beta[1]),
            "d2": float(beta[2]),
            "beta": beta,
            "weights": w,
            "metrics": metrics,
            "y_pred": y_pred,
            "solver": "nnls",
            "iterations": iterations,
            "converged": converged,
            "driver_effects": None,
            "driver_intercepts": None,
            "num_params": 3,
        }

    def _fit_driver_fe_nnls(
        self,
        age: np.ndarray,
        y: np.ndarray,
        w_age: np.ndarray,
        driver_arr: np.ndarray,
        use_huber: bool,
    ) -> Dict[str, Any]:
        """Exact Frisch-Waugh-Lovell within-driver fixed-effect NNLS with Huber IRLS."""
        uniq, inv = np.unique(driver_arr, return_inverse=True)
        n_drivers = len(uniq)
        if n_drivers == 1:
            res = self._fit_pooled_nnls(age, y, w_age, use_huber)
            key = str(uniq[0])
            res["driver_effects"] = {key: 0.0}
            res["driver_intercepts"] = {key: res["t_base"]}
            res["pooled_metrics"] = dict(res["metrics"])
            return res

        age2 = age ** 2
        m = age.size
        w_huber = np.ones(m, dtype=np.float64)
        d12 = np.zeros(2, dtype=np.float64)
        mu = np.zeros(n_drivers, dtype=np.float64)
        w = w_age.copy()
        iterations = 0
        converged = False

        for it in range(1, self.max_irls_iter + 1):
            iterations = it
            w = w_age * w_huber
            wsum = np.maximum(np.bincount(inv, weights=w, minlength=n_drivers), 1e-15)
            ybar = np.bincount(inv, weights=w * y, minlength=n_drivers) / wsum
            abar = np.bincount(inv, weights=w * age, minlength=n_drivers) / wsum
            a2bar = np.bincount(inv, weights=w * age2, minlength=n_drivers) / wsum

            x_within = np.column_stack([age - abar[inv], age2 - a2bar[inv]])
            y_within = y - ybar[inv]
            new_d12, _ = _solve_weighted_nnls(x_within, y_within, w, self.tikhonov_lambda)
            new_mu = ybar - new_d12[0] * abar - new_d12[1] * a2bar
            diff = float(np.linalg.norm(new_d12 - d12) + np.linalg.norm(new_mu - mu))
            d12 = new_d12
            mu = new_mu
            if not use_huber or diff < self.tol:
                converged = True
                break
            y_cur = mu[inv] + d12[0] * age + d12[1] * age2
            w_huber = compute_huber_weights(y - y_cur, self.delta_huber)

        t_base = float(np.mean(mu))
        delta = mu - t_base
        beta = np.array([t_base, float(d12[0]), float(d12[1])], dtype=np.float64)
        y_pred = mu[inv] + beta[1] * age + beta[2] * age2
        y_pooled = beta[0] + beta[1] * age + beta[2] * age2

        num_params = 2 + n_drivers  # (d1, d2) + t_base + (n_drivers - 1) zero-sum driver effects
        metrics = calculate_metrics(y, y_pred, num_params=num_params)
        pooled_metrics = calculate_metrics(y, y_pooled, num_params=3)
        return {
            "t_base": t_base,
            "d1": float(beta[1]),
            "d2": float(beta[2]),
            "beta": beta,
            "weights": w,
            "metrics": metrics,
            "pooled_metrics": pooled_metrics,
            "y_pred": y_pred,
            "solver": "nnls",
            "iterations": iterations,
            "converged": converged,
            "driver_effects": {str(u): float(d) for u, d in zip(uniq, delta)},
            "driver_intercepts": {str(u): float(v) for u, v in zip(uniq, mu)},
            "num_params": num_params,
        }

    def fit(
        self,
        tyre_age: np.ndarray,
        y_isolated: np.ndarray,
        l_max: float,
        use_age_weight: bool = True,
        use_huber: bool = True,
        *,
        drivers: Optional[Iterable[Any]] = None,
    ) -> Dict[str, Any]:
        age = _validate_1d_finite("tyre_age", tyre_age)
        y = _validate_1d_finite("y_isolated", y_isolated)
        if age.shape != y.shape:
            raise ValueError("tyre_age and y_isolated must have the same length")
        w_age = compute_age_weights(age, l_max) if use_age_weight else np.ones(age.size, dtype=np.float64)

        if self.solver == "legacy_clipped":
            if drivers is not None:
                raise ValueError("legacy_clipped solver does not support driver fixed-effects separation")
            return self._fit_legacy_clipped(age, y, w_age, use_huber)
        if drivers is not None:
            driver_arr = _validate_drivers(drivers, age.size)
            return self._fit_driver_fe_nnls(age, y, w_age, driver_arr, use_huber)
        return self._fit_pooled_nnls(age, y, w_age, use_huber)


def evaluate_leave_one_driver_out(
    tyre_age: np.ndarray,
    y_isolated: np.ndarray,
    drivers: Iterable[Any],
    l_max: float,
    *,
    fitter: Optional[WLSFitter] = None,
    use_age_weight: bool = True,
    use_huber: bool = True,
) -> Dict[str, Any]:
    """Leave-One-Driver-Out out-of-sample CV measuring both raw and within-driver curve generalization."""
    age = _validate_1d_finite("tyre_age", tyre_age)
    y = _validate_1d_finite("y_isolated", y_isolated)
    if age.shape != y.shape:
        raise ValueError("tyre_age and y_isolated must have the same length")
    drv = _validate_drivers(drivers, age.size)
    uniq = np.unique(drv)
    if len(uniq) < 2:
        raise ValueError("Leave-One-Driver-Out requires at least 2 distinct drivers")

    est = fitter if fitter is not None else WLSFitter(solver="nnls")
    if est.solver != "nnls":
        raise ValueError("Leave-One-Driver-Out requires an nnls fitter supporting driver separation")

    raw_pred = np.empty_like(y)
    within_pred = np.empty_like(y)
    folds: List[Dict[str, Any]] = []

    for held_driver in uniq:
        test_mask = drv == held_driver
        train_mask = ~test_mask
        fit_res = est.fit(
            age[train_mask],
            y[train_mask],
            l_max,
            use_age_weight=use_age_weight,
            use_huber=use_huber,
            drivers=drv[train_mask],
        )
        a_test, y_test = age[test_mask], y[test_mask]
        y_hat_raw = predict_isolated(fit_res, a_test, drivers=None)
        deg_only = fit_res["d1"] * a_test + fit_res["d2"] * (a_test ** 2)
        mu_test = float(np.mean(y_test - deg_only))
        y_hat_within = mu_test + deg_only

        raw_pred[test_mask] = y_hat_raw
        within_pred[test_mask] = y_hat_within
        folds.append({
            "driver": str(held_driver),
            "n_test": int(np.sum(test_mask)),
            "t_base_train": fit_res["t_base"],
            "d1_train": fit_res["d1"],
            "d2_train": fit_res["d2"],
            "driver_intercept_test": mu_test,
            "raw_metrics": calculate_metrics(y_test, y_hat_raw, num_params=3),
            "within_driver_metrics": calculate_metrics(y_test, y_hat_within, num_params=3),
        })

    return {
        "cv_scheme": "leave_one_driver_out",
        "n_drivers": int(len(uniq)),
        "sample_size": int(age.size),
        "raw_metrics": calculate_metrics(y, raw_pred, num_params=3),
        "within_driver_metrics": calculate_metrics(y, within_pred, num_params=2 + len(uniq)),
        "folds": folds,
    }


def evaluate_held_out_stint(
    tyre_age: np.ndarray,
    y_isolated: np.ndarray,
    drivers: Iterable[Any],
    stints: Iterable[Any],
    l_max: float,
    *,
    fitter: Optional[WLSFitter] = None,
    use_age_weight: bool = True,
    use_huber: bool = True,
) -> Dict[str, Any]:
    """Held-Out Stint out-of-sample CV grouped by (driver, stint)."""
    age = _validate_1d_finite("tyre_age", tyre_age)
    y = _validate_1d_finite("y_isolated", y_isolated)
    if age.shape != y.shape:
        raise ValueError("tyre_age and y_isolated must have the same length")
    drv = _validate_drivers(drivers, age.size)
    stint_raw = list(stints)
    if len(stint_raw) != age.size:
        raise ValueError("stints length must match sample count")
    keys = np.asarray([f"{d}::{s}" for d, s in zip(drv, stint_raw)], dtype=object)
    uniq_keys = np.unique(keys)
    if len(uniq_keys) < 2:
        raise ValueError("Held-Out Stint CV requires at least 2 distinct (driver, stint) groups")

    est = fitter if fitter is not None else WLSFitter(solver="nnls")
    if est.solver != "nnls":
        raise ValueError("Held-Out Stint CV requires an nnls fitter supporting driver separation")

    oos_pred = np.empty_like(y)
    within_pred = np.empty_like(y)
    seen_mask = np.zeros(age.size, dtype=bool)
    folds: List[Dict[str, Any]] = []

    for key in uniq_keys:
        test_mask = keys == key
        train_mask = ~test_mask
        fit_res = est.fit(
            age[train_mask],
            y[train_mask],
            l_max,
            use_age_weight=use_age_weight,
            use_huber=use_huber,
            drivers=drv[train_mask],
        )
        a_test, y_test, d_test = age[test_mask], y[test_mask], drv[test_mask]
        driver_seen = bool(d_test[0] in set(drv[train_mask]))
        y_hat = predict_isolated(fit_res, a_test, drivers=d_test)
        deg_only = fit_res["d1"] * a_test + fit_res["d2"] * (a_test ** 2)
        mu_stint = float(np.mean(y_test - deg_only))
        y_hat_within = mu_stint + deg_only

        oos_pred[test_mask] = y_hat
        within_pred[test_mask] = y_hat_within
        if driver_seen:
            seen_mask[test_mask] = True
        driver_name, stint_name = str(key).split("::", 1)
        folds.append({
            "driver": driver_name,
            "stint": stint_name,
            "n_test": int(np.sum(test_mask)),
            "seen_driver": driver_seen,
            "metrics": calculate_metrics(y_test, y_hat, num_params=3),
            "within_stint_metrics": calculate_metrics(y_test, y_hat_within, num_params=3),
        })

    seen_metrics = calculate_metrics(y[seen_mask], oos_pred[seen_mask], num_params=3) if np.any(seen_mask) else None
    return {
        "cv_scheme": "held_out_stint",
        "n_stints": int(len(uniq_keys)),
        "sample_size": int(age.size),
        "metrics": calculate_metrics(y, oos_pred, num_params=3),
        "seen_driver_metrics": seen_metrics,
        "within_stint_metrics": calculate_metrics(y, within_pred, num_params=2 + len(np.unique(drv))),
        "folds": folds,
    }

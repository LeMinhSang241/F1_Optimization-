import math
from pathlib import Path
import unittest
import warnings

import numpy as np

from tyre.fitter import (
    WLSFitter,
    check_nnls_kkt,
    compute_age_weights,
    compute_huber_weights,
    evaluate_held_out_stint,
    evaluate_leave_one_driver_out,
    isolate_response_variable,
    predict_isolated,
)
from tyre.metrics import calculate_metrics

ROOT = Path(__file__).resolve().parents[1]


class MetricsEdgeCasesTests(unittest.TestCase):
    def test_rejects_empty_mismatch_nan_and_invalid_num_params(self):
        with self.assertRaises(ValueError):
            calculate_metrics([], [])
        with self.assertRaises(ValueError):
            calculate_metrics([1.0, 2.0], [1.0])
        with self.assertRaises(ValueError):
            calculate_metrics([1.0, np.nan], [1.0, 1.0])
        with self.assertRaises(ValueError):
            calculate_metrics([1.0, 2.0], [1.0, np.inf])
        with self.assertRaises(ValueError):
            calculate_metrics([1.0, 2.0], [1.0, 2.0], num_params=-1)
        with self.assertRaises(ValueError):
            calculate_metrics([1.0, 2.0], [1.0, 2.0], num_params=True)

    def test_handles_zero_targets_and_constant_series_without_warnings(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            m_partial = calculate_metrics([0.0, 10.0, 20.0], [0.5, 11.0, 19.0], num_params=2)
            self.assertFalse(caught)
        self.assertTrue(math.isfinite(m_partial["mape"]))
        self.assertAlmostEqual(m_partial["mape"], (1.0 / 10.0 + 1.0 / 20.0) / 2.0 * 100.0, places=9)

        m_all_zero = calculate_metrics([0.0, 0.0, 0.0], [0.0, 0.1, -0.1], num_params=1)
        self.assertTrue(math.isnan(m_all_zero["mape"]))

        m_const_exact = calculate_metrics([5.0, 5.0, 5.0], [5.0, 5.0, 5.0], num_params=1)
        self.assertEqual(m_const_exact["r2"], 1.0)
        m_const_bad = calculate_metrics([5.0, 5.0, 5.0], [5.0, 6.0, 4.0], num_params=1)
        self.assertEqual(m_const_bad["r2"], 0.0)

        m_single = calculate_metrics([80.0], [80.5], num_params=3)
        self.assertEqual(m_single["sample_size"], 1)
        self.assertAlmostEqual(m_single["rmse"], 0.5, places=9)

    def test_adjusted_r2_uses_m_minus_num_params_df(self):
        y = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
        yp = np.array([1.1, 1.9, 3.2, 3.8, 5.1, 5.9])
        res = calculate_metrics(y, yp, num_params=3)
        expected_r2_adj = 1.0 - (1.0 - res["r2"]) * ((6 - 1) / (6 - 3))
        self.assertAlmostEqual(res["r2_adj"], expected_r2_adj, places=12)


class ExactNNLSFitterTests(unittest.TestCase):
    def test_exact_nnls_dominates_naive_clipping_and_satisfies_kkt(self):
        # Negative unconstrained quadratic curvature triggers naive clipping failure vs exact NNLS.
        age = np.arange(1, 21, dtype=np.float64)
        rng = np.random.default_rng(7)
        y = 85.0 + 0.16 * age - 0.0045 * (age ** 2) + rng.normal(0.0, 0.05, size=age.size)
        x_mat = np.column_stack([np.ones_like(age), age, age ** 2])

        exact = WLSFitter(solver="nnls").fit(age, y, l_max=22, use_age_weight=True, use_huber=True)
        clipped = WLSFitter(solver="legacy_clipped").fit(age, y, l_max=22, use_age_weight=True, use_huber=True)

        self.assertGreaterEqual(exact["t_base"], 0.0)
        self.assertGreaterEqual(exact["d1"], 0.0)
        self.assertGreaterEqual(exact["d2"], 0.0)

        kkt = check_nnls_kkt(x_mat, y, exact["beta"], exact["weights"], tikhonov_lambda=1e-9, tol=1e-6)
        self.assertTrue(kkt["satisfied"], msg=f"KKT failed: {kkt}")
        self.assertGreater(exact["metrics"]["r2"], clipped["metrics"]["r2"])

        w_obj_exact = float(np.sum(exact["weights"] * ((y - exact["y_pred"]) ** 2)))
        w_obj_clipped = float(np.sum(exact["weights"] * ((y - clipped["y_pred"]) ** 2)))
        self.assertLessEqual(w_obj_exact, w_obj_clipped + 1e-9)

    def test_driver_fixed_effects_recovery_and_huber_robustness(self):
        rng = np.random.default_rng(123)
        drivers_true = {"VER": -0.65, "LEC": -0.15, "HAM": 0.25, "ALO": 0.55}
        true_t_base, true_d1, true_d2 = 84.0, 0.085, 0.0025

        ages, ys, drvs, stints = [], [], [], []
        for d_idx, (d_name, d_offset) in enumerate(drivers_true.items()):
            for s_idx in range(2):
                stint_len = 14 + s_idx * 4
                for a in range(1, stint_len + 1):
                    y_val = true_t_base + d_offset + true_d1 * a + true_d2 * (a ** 2) + rng.normal(0.0, 0.03)
                    if a == 7 and s_idx == 1 and d_idx % 2 == 0:
                        y_val += 2.8  # Huber-suppressed traffic/mistake outlier
                    ages.append(float(a))
                    ys.append(float(y_val))
                    drvs.append(d_name)
                    stints.append(f"s{s_idx + 1}")

        age_arr = np.asarray(ages, dtype=np.float64)
        y_arr = np.asarray(ys, dtype=np.float64)

        fit_fe = WLSFitter(solver="nnls").fit(age_arr, y_arr, l_max=22, drivers=drvs)
        fit_no_huber = WLSFitter(solver="nnls").fit(age_arr, y_arr, l_max=22, drivers=drvs, use_huber=False)
        self.assertTrue(fit_fe["converged"])
        self.assertAlmostEqual(sum(fit_fe["driver_effects"].values()), 0.0, places=9)
        self.assertAlmostEqual(fit_fe["t_base"], true_t_base, delta=0.05)
        self.assertAlmostEqual(fit_fe["d1"], true_d1, delta=0.02)
        self.assertAlmostEqual(fit_fe["d2"], true_d2, delta=0.0015)
        a_grid = np.arange(1.0, 19.0)
        deg_true = true_d1 * a_grid + true_d2 * (a_grid ** 2)
        err_huber = float(np.max(np.abs(fit_fe["d1"] * a_grid + fit_fe["d2"] * (a_grid ** 2) - deg_true)))
        err_no_hub = float(np.max(np.abs(fit_no_huber["d1"] * a_grid + fit_no_huber["d2"] * (a_grid ** 2) - deg_true)))
        self.assertLess(err_huber, 0.08)
        self.assertLess(err_huber, err_no_hub)
        for d_name, true_off in drivers_true.items():
            self.assertAlmostEqual(fit_fe["driver_effects"][d_name], true_off, delta=0.06)
        self.assertGreater(fit_fe["metrics"]["r2"], fit_fe["pooled_metrics"]["r2"])

        lodo = evaluate_leave_one_driver_out(age_arr, y_arr, drvs, l_max=22)
        self.assertEqual(lodo["n_drivers"], 4)
        self.assertEqual(len(lodo["folds"]), 4)
        self.assertLess(lodo["within_driver_metrics"]["rmse"], lodo["raw_metrics"]["rmse"])

        stint_cv = evaluate_held_out_stint(age_arr, y_arr, drvs, stints, l_max=22)
        self.assertEqual(stint_cv["n_stints"], 8)
        self.assertIsNotNone(stint_cv["seen_driver_metrics"])
        self.assertGreater(stint_cv["metrics"]["r2"], 0.70)

        preds = predict_isolated(fit_fe, np.array([1.0, 5.0]), drivers=["VER", "UNKNOWN_DRV"])
        self.assertAlmostEqual(preds[0] - fit_fe["driver_effects"]["VER"],
                               fit_fe["t_base"] + fit_fe["d1"] * 1.0 + fit_fe["d2"] * 1.0, places=9)
        self.assertAlmostEqual(preds[1],
                               fit_fe["t_base"] + fit_fe["d1"] * 5.0 + fit_fe["d2"] * 25.0, places=9)

    def test_single_driver_and_single_lap_per_driver_edge_cases(self):
        age = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        y = 82.0 + 0.1 * age + 0.002 * (age ** 2)
        res_single = WLSFitter(solver="nnls").fit(age, y, l_max=20, drivers=["VER"] * 5)
        self.assertEqual(res_single["driver_effects"], {"VER": 0.0})
        self.assertAlmostEqual(res_single["metrics"]["r2"], 1.0, places=9)

        res_1_each = WLSFitter(solver="nnls").fit(np.array([2.0, 4.0]), np.array([82.5, 83.0]),
                                                 l_max=20, drivers=["VER", "HAM"])
        self.assertEqual(res_1_each["d1"], 0.0)
        self.assertEqual(res_1_each["d2"], 0.0)
        self.assertAlmostEqual(sum(res_1_each["driver_effects"].values()), 0.0, places=9)

    def test_legacy_clipped_preserves_old_behavior_and_rejects_drivers(self):
        age = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
        y = np.array([82.0, 82.1, 82.3, 82.4, 82.7])
        with self.assertRaises(ValueError):
            WLSFitter(solver="legacy_clipped").fit(age, y, l_max=20, drivers=["VER"] * 5)
        legacy = WLSFitter(solver="legacy_clipped").fit(age, y, l_max=20)
        self.assertEqual(legacy["solver"], "legacy_clipped")
        self.assertIsNone(legacy["driver_effects"])

    def test_real_2023_telemetry_nnls_and_driver_fe_if_available(self):
        try:
            import pandas as pd
            from f1lab.models.tyre import AnalyticalTyreModel
        except ImportError:
            self.skipTest("pandas not available")
        silver_path = ROOT / "src/data/silverstone_2023/clean_laps.parquet"
        monza_path = ROOT / "src/data/monza_2023/clean_laps.parquet"
        if not (silver_path.is_file() and monza_path.is_file()):
            self.skipTest("2023 telemetry parquet fixtures not present")

        # Silverstone Soft previously had negative R2 under naive clipped WLS; Exact NNLS fixes it.
        df_s = pd.read_parquet(silver_path)
        soft = df_s[df_s["Compound"].astype(str).str.title() == "Soft"]
        model_s = AnalyticalTyreModel("legacy_silverstone")
        age = soft["TyreLife"].to_numpy(float)
        lap = soft["LapNumber"].to_numpy(int)
        drv = soft["Driver"].to_numpy(str)
        y_iso = isolate_response_variable(
            soft["LapTimeSeconds"].to_numpy(float), lap, model_s.total_laps, model_s.alpha_fuel, model_s.gamma_track
        )
        old_soft = WLSFitter(solver="legacy_clipped").fit(age, y_iso, model_s.safe_limits["Soft"])
        nnls_soft = WLSFitter(solver="nnls").fit(age, y_iso, model_s.safe_limits["Soft"])
        fe_soft = WLSFitter(solver="nnls").fit(age, y_iso, model_s.safe_limits["Soft"], drivers=drv)

        self.assertLess(old_soft["metrics"]["r2"], 0.0)
        self.assertGreater(nnls_soft["metrics"]["r2"], 0.0)
        self.assertGreater(fe_soft["metrics"]["r2"], nnls_soft["metrics"]["r2"])
        self.assertAlmostEqual(sum(fe_soft["driver_effects"].values()), 0.0, places=9)

        # Verify LODO CV runs cleanly on Monza Hard
        df_m = pd.read_parquet(monza_path)
        hard = df_m[df_m["Compound"].astype(str).str.title() == "Hard"]
        model_m = AnalyticalTyreModel("legacy_monza")
        y_m = isolate_response_variable(
            hard["LapTimeSeconds"].to_numpy(float),
            hard["LapNumber"].to_numpy(int),
            model_m.total_laps,
            model_m.alpha_fuel,
            model_m.gamma_track,
        )
        lodo = evaluate_leave_one_driver_out(
            hard["TyreLife"].to_numpy(float), y_m, hard["Driver"].to_numpy(str), model_m.safe_limits["Hard"]
        )
        self.assertGreater(lodo["within_driver_metrics"]["r2"], 0.5)


if __name__ == "__main__":
    unittest.main()

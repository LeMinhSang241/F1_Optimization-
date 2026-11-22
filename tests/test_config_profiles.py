import json
from pathlib import Path
import subprocess
import sys
import unittest

from f1lab.config import configuration_hash, load_model_artifact, load_model_profile
from f1lab.models.tyre import AnalyticalTyreModel
from tyre.thermal import adjust_degradation_parameters

ROOT = Path(__file__).resolve().parents[1]


class TestProfiles(unittest.TestCase):
    def test_artifact_really_loads_fitted_coefficients_and_global_parameters(self):
        for circuit in ("monza", "silverstone"):
            payload = json.loads((ROOT / "tyre/models" / f"tyre_params_{circuit}.json").read_text())
            model = AnalyticalTyreModel(f"artifact_{circuit}")
            self.assertEqual(model.pit_loss, payload["t_pit"])
            self.assertEqual(model.alpha_fuel, payload["alpha_fuel"])
            self.assertEqual(model.gamma_track, payload["gamma_track"])
            self.assertEqual(model.total_laps, payload["total_laps"])
            for compound, values in payload["compounds"].items():
                self.assertEqual(model.base_times[compound], values["t_base"])
                self.assertEqual(model.deg_coeffs[compound], (values["d1"], values["d2"]))
            self.assertEqual(model.profile.provenance.quality, "legacy_unverified")
            self.assertEqual(len(model.profile.provenance.checksum), 64)

    def test_profiles_preserve_silverstone_difference_without_silent_merge(self):
        self.assertEqual(load_model_profile("legacy_silverstone").pit_loss, 21.5)
        self.assertEqual(load_model_profile("artifact_silverstone").pit_loss, 25.0)

    def test_invalid_profile_inputs(self):
        for name in ("unknown", "Monza"):
            with self.assertRaises(ValueError):
                load_model_profile(name)
        for overrides in ({"total_laps": True}, {"total_laps": 0}, {"pit_loss": float("nan")},
                          {"t_ref": 0}, {"unexpected": 2}):
            with self.assertRaises(ValueError):
                load_model_profile("legacy_monza", **overrides)
        with self.assertRaises(ValueError):
            load_model_artifact(ROOT / "tyre/models/tyre_params_monza.json")

    def test_thermal_parity_including_extreme_cold(self):
        for profile in ("legacy_monza", "legacy_silverstone"):
            for temperature in (0.0, 12.0, 28.0, 30.0, 48.0, 62.0):
                model = AnalyticalTyreModel(profile, t_track=temperature)
                for c, coefficients in model.nominal_deg_coeffs.items():
                    self.assertEqual(model.deg_coeffs[c], adjust_degradation_parameters(
                        c, *coefficients, temperature, t_ref=model.t_ref))

    def test_snapshot_is_detached_and_hash_tracks_temperature(self):
        model = AnalyticalTyreModel()
        old_hash = model.configuration_hash
        snapshot = model.snapshot()
        snapshot["compounds"]["Soft"]["d1"] = 999
        self.assertEqual(model.nominal_deg_coeffs["Soft"][0], .12)
        self.assertEqual(old_hash, model.configuration_hash)
        model.set_track_temperature(48)
        self.assertNotEqual(old_hash, model.configuration_hash)
        self.assertEqual(configuration_hash({"b": 1, "a": 2}), configuration_hash({"a": 2, "b": 1}))

    def test_package_import_has_no_optional_plotting_or_sklearn(self):
        code = ("import sys; from f1lab.models.tyre import AnalyticalTyreModel; "
                "from thanh_vien_1_algorithm_ga.src.tyre_model.pirelli_physics import PirelliPhysicsTyreModel; "
                "AnalyticalTyreModel(); PirelliPhysicsTyreModel(); "
                "assert 'matplotlib' not in sys.modules; assert 'sklearn' not in sys.modules")
        subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, check=True)

    def test_legacy_analytical_ensemble_prediction_needs_no_sklearn(self):
        code = ("import sys; "
                "from thanh_vien_1_algorithm_ga.src.tyre_model.rcga_ensemble import RealValuedGATyreEnsemble; "
                "model = RealValuedGATyreEnsemble(); "
                "assert model.predict_lap_time('Soft', 1, 1) > 0; "
                "assert 'sklearn' not in sys.modules")
        subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, check=True)


if __name__ == "__main__":
    unittest.main()
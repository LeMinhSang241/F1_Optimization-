from pathlib import Path
import tempfile
import unittest

from f1lab.config import load_model_artifact
from tyre.train import run_training_pipeline


class TestTrainingArtifacts(unittest.TestCase):
    def test_synthetic_training_has_explicit_provenance_and_roundtrips(self):
        with tempfile.TemporaryDirectory() as directory:
            payload = run_training_pipeline("monza", seed=42, output_root=directory, make_plots=False)
            path = Path(directory) / "tyre/models/tyre_params_monza.json"
            profile = load_model_artifact(path)
            self.assertEqual(profile.provenance.quality, "synthetic_fit")
            self.assertEqual(payload["provenance"]["seed"], 42)
            self.assertEqual(payload["schema_version"], 1)
            self.assertEqual(profile.compounds["Soft"].d1, payload["compounds"]["Soft"]["d1"])
            self.assertTrue((Path(directory) / "models/lookup_tensor_monza.json").is_file())
            self.assertFalse((Path(directory) / "figures/fit_validation_monza.png").exists())


if __name__ == "__main__":
    unittest.main()
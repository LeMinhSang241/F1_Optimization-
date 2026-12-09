import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class TestCLI(unittest.TestCase):
    def test_solve_json_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "result.json"
            subprocess.run([sys.executable, "-B", "-m", "f1lab", "solve", "--solver", "dp",
                            "--detailed", "--output", str(output)], cwd=ROOT, check=True,
                           capture_output=True, text=True)
            result = json.loads(output.read_text())
            self.assertAlmostEqual(result["score"], 4497.997)
            self.assertEqual(len(result["details"]["lap_records"]), 53)
            self.assertEqual(result["reference_type"], "exact_analytical")

    def test_invalid_scenario_fails_with_actionable_message(self):
        process = subprocess.run([sys.executable, "-B", "-m", "f1lab", "solve", "--laps", "1"],
                                 cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(process.returncode, 2)
        self.assertIn("no feasible", process.stderr)
        self.assertNotIn("Traceback", process.stderr)


if __name__ == "__main__":
    unittest.main()
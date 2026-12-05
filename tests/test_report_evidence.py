"""Small offline checks for the report verifier, not benchmark re-execution."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "scripts/verify_report_evidence.py"
spec = importlib.util.spec_from_file_location("report_evidence", PATH)
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)


class TestReportEvidence(unittest.TestCase):
    def test_numeric_rows_and_rounded_tolerance(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "table.tex"
            path.write_text("%ignored\nMonza & nominal & 4497.997 \\\\\n")
            line, cells = verifier.select(verifier.rows(path), ["Monza", "nominal"])
            self.assertEqual(line, 2)
            self.assertEqual(verifier.number(cells[2]), 4497.997)
            checks = []
            verifier.check(checks, "rounding", 4821.8165, 4821.816, .00051)
            verifier.check(checks, "wrong", 4821.82, 4821.816, .00051)
            self.assertTrue(checks[0]["passed"])
            self.assertFalse(checks[1]["passed"])
            with self.assertRaises(ValueError):
                verifier.number("--")
            with self.assertRaises(ValueError):
                verifier.select(verifier.rows(path), ["Missing"])

    def test_asset_manifest_checksum_escape_and_symlink(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            asset = root / "data.json"
            asset.write_text("{}")
            manifest = {"revision": "frozen", "files": [{"path": "data.json", "sha256": hashlib.sha256(b"{}").hexdigest()}]}
            meta = root / "RECOVERY_MANIFEST.json"
            meta.write_text(json.dumps(manifest))
            self.assertEqual(verifier.verify_assets(root)["file_count"], 1)
            asset.write_text("tampered")
            with self.assertRaisesRegex(ValueError, "checksum"):
                verifier.verify_assets(root)
            manifest["files"][0]["path"] = "../escape"
            meta.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "Unsafe"):
                verifier.verify_assets(root)
            manifest["files"][0]["path"] = "linked.json"
            (root / "linked.json").symlink_to(asset)
            meta.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "symlink"):
                verifier.verify_assets(root)

    def test_numeric_capsule_never_calls_ga_optimize(self):
        root = Path(__file__).resolve().parents[1]
        report = root / "output/report_review/2026-12-04/report_original"
        if not report.is_dir():
            self.skipTest("Supplied report fixture is not present")
        from thanh_vien_1_algorithm_ga.src.ga_strategy.optimizer import AdaptiveGAOptimizer
        with patch.object(AdaptiveGAOptimizer, "optimize", side_effect=AssertionError("No duplicate GA work")):
            checks = []
            result = verifier.numerical(checks, report)
        self.assertEqual(len(result["profiles"]), 4)
        self.assertEqual(len(result["temperature"]), 6)
        self.assertEqual(len(result["sc"]), 6)
        self.assertTrue(all(c["passed"] for c in checks))
        sc = {(r["baseline"], r["lap"]): r for r in result["sc"]}
        self.assertFalse(sc["S14_M20_M19", 18]["pit_at_sc"])
        self.assertTrue(sc["M20_S14_M19", 18]["pit_at_sc"])
        self.assertEqual(sc["S14_M20_M19", 25]["scope"], "immediate_box_vs_existing_stay_plan")

    def test_json_rejects_nonfinite(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "bad.json"
            path.write_text('{"value":NaN}')
            with self.assertRaisesRegex(ValueError, "Non-finite"):
                verifier.load_json(path)


if __name__ == "__main__":
    unittest.main()

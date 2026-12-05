"""Final handoff orchestration must never analyze unfinished/incompatible studies."""

import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("final_analysis_gate", Path(__file__).resolve().parents[1] / "scripts/finalize_report_analysis.py")
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class TestFinalAnalysisGate(unittest.TestCase):
    def test_running_campaign_blocks_all_subprocess_analysis(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(module, "verify", side_effect=ValueError("Campaign is not terminal")), patch.object(module.subprocess, "run") as run:
            with patch("sys.argv", ["finalize", "--study-root", temp, "--review-dir", temp]):
                with self.assertRaisesRegex(ValueError, "not terminal"):
                    module.main()
            run.assert_not_called()
            self.assertFalse((Path(temp) / "FINAL_EVIDENCE_LEDGER.json").exists())

    def test_different_sources_cannot_be_merged_into_final_ledger(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(module, "verify", side_effect=[{"source_fingerprint": "a"}, {"source_fingerprint": "b"}]), patch.object(module.subprocess, "run") as run:
            with patch("sys.argv", ["finalize", "--study-root", temp, "--review-dir", temp]):
                with self.assertRaises(SystemExit) as error:
                    module.main()
                self.assertEqual(error.exception.code, 2)
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()

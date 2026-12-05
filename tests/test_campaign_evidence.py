import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from f1lab.config import configuration_hash

spec = importlib.util.spec_from_file_location("campaign_evidence", Path(__file__).resolve().parents[1] / "scripts/verify_campaign_evidence.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class TestCampaignEvidence(unittest.TestCase):
    def fixture(self, path):
        case = {"id": "case-1", "solver": "greedy"}
        plan = {"cases": [case], "stages": [{"id": "a", "role": "validation", "case_ids": ["case-1"],
                 "experiment_plan": {"cases": [case], "implementation_fingerprint": "frozen"}}],
                "source_fingerprint": "source", "plan_hash": "plan"}
        row = {"id": "case-1", "status": "completed", "violations": [], "config_hash": configuration_hash(case),
               "manifest": {"case": case, "configuration": {}, "configuration_hash": configuration_hash({}),
                            "implementation_fingerprint": "frozen", "implementation_fingerprint_after": "frozen"}}
        state = {"campaign_id": "campaign-a", "status": "completed", "plan": plan}
        report = {"campaign_id": "campaign-a", "plan_hash": "plan", "source_fingerprint": "source", "runs": [row],
                  "summary": {"requested_count": 1, "successful_count": 1, "missing_count": 0}}
        (path / "campaign.json").write_text(json.dumps(state))
        (path / "report.json").write_text(json.dumps(report))
        return state, report

    def test_terminal_consistent_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            self.fixture(path)
            result = module.verify(path)
            self.assertTrue(result["verified"])
            self.assertTrue(result["all_trials_successful"])

    def test_source_mutation_or_inflated_denominator_rejected(self):
        for change in ("source", "count"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temp:
                path = Path(temp)
                _, report = self.fixture(path)
                if change == "source":
                    report["runs"][0]["manifest"]["implementation_fingerprint_after"] = "changed"
                else:
                    report["summary"]["requested_count"] = 2
                (path / "report.json").write_text(json.dumps(report))
                with self.assertRaises(ValueError):
                    module.verify(path)

    def test_active_marker_is_not_a_final_result(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            state, _ = self.fixture(path)
            state["status"] = "running"
            (path / "campaign.json").write_text(json.dumps(state))
            with self.assertRaisesRegex(ValueError, "not terminal"):
                module.verify(path)


if __name__ == "__main__":
    unittest.main()

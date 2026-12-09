"""Campaign stage evidence stays accessible without bypassing campaign budgets."""

import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from backend.main import create_app
from backend.lab_store import atomic_json
from f1lab.storage import ExperimentStore
from f1lab.experiments.runner import expand_experiment, run_case


class TestCampaignStageAPI(unittest.TestCase):
    def test_stage_analysis_export_and_resume_guard(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root / "campaigns" / "campaign-test"
            atomic_json(directory / "campaign.json", {"id": "campaign-test"})
            store = ExperimentStore(directory / "store")
            spec = {"scenarios": [{"model_mode": "analytical", "model_profile": "legacy_monza", "total_laps": 8,
                                    "rules": {"min_stint_length": 2}}],
                    "solvers": ["greedy"], "optimizer_seeds": [42], "environment_seeds": [42]}
            plan = expand_experiment(spec)
            experiment_id = store.create_experiment(spec, plan)
            store.save_run(experiment_id, run_case(plan["cases"][0]))
            with TestClient(create_app(root)) as client:
                response = client.get(f"/api/experiments/{experiment_id}")
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["experiment"]["campaign_id"], "campaign-test")
                self.assertEqual(len(response.json()["runs"]), 1)
                self.assertTrue(any(row["id"] == experiment_id for row in client.get("/api/experiments").json()["experiments"]))
                self.assertEqual(client.get(f"/api/experiments/{experiment_id}/export?format=json").status_code, 200)
                self.assertEqual(client.post(f"/api/experiments/{experiment_id}/resume", json={}).status_code, 422)


if __name__ == "__main__":
    unittest.main()

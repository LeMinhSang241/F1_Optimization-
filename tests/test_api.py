"""Real local API contracts, failure visibility, persistence and origin boundaries."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import create_app


SPEC = {"scenarios": [{"model_mode": "analytical", "model_profile": "legacy_monza",
                        "track_id": "monza", "total_laps": 8,
                        "rules": {"min_stint_length": 2, "max_stops": 2}}],
        "solvers": ["greedy"], "paces": ["balanced"], "racing_lines": ["center"],
        "optimizer_seeds": [42], "environment_seeds": [1],
        "optimizer": {"population": 4, "generations": 2}}


class TestAPI(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.app = create_app(self.temporary.name)
        self.client_context = TestClient(self.app)
        self.client = self.client_context.__enter__()

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.temporary.cleanup()

    def test_health_loopback_and_origin_guard(self):
        self.assertEqual(self.client.get("/api/health").status_code, 200)
        self.assertEqual(self.client.get("/api/health", headers={"host": "evil.example"}).status_code, 403)
        self.assertEqual(self.client.post("/api/experiments", json={"spec": SPEC},
                                         headers={"origin": "https://evil.example"}).status_code, 403)
        self.assertEqual(self.client.get("/api/health", headers={"origin": "null"}).status_code, 403)

    def test_preview_validates_and_does_not_start_jobs(self):
        response = self.client.post("/api/experiments/preview", json={"spec": SPEC})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["total_runs"], 1)
        self.assertFalse(self.client.get("/api/jobs").json()["jobs"])
        self.assertEqual(self.client.post("/api/experiments/preview", json={"spec": {"solvers": ["fake"]}}).status_code, 422)
        self.assertEqual(self.client.get("/api/jobs/not-found").status_code, 404)

    def test_batch_endpoint_persists_after_restart_and_exports(self):
        # A direct managed job executes synchronously for deterministic API tests;
        # the runner itself has actual process/resume tests in its own suite.
        def immediate(kind, function, **kwargs):
            result = function(lambda _: None, lambda: False)
            self.result = result
            return "test-job"

        with patch.object(self.app.state.jobs, "submit", side_effect=immediate):
            response = self.client.post("/api/experiments", json={"spec": SPEC, "workers": 1})
        self.assertEqual(response.status_code, 202, response.text)
        eid = response.json()["experiment_id"]
        result = self.client.get(f"/api/experiments/{eid}")
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(len(result.json()["runs"]), 1)
        self.assertEqual(result.json()["runs"][0]["status"], "completed")
        exported = self.client.get(f"/api/experiments/{eid}/export?format=json")
        self.assertEqual(exported.status_code, 200)
        self.assertEqual(self.client.get(f"/api/experiments/{eid}/export?format=exe").status_code, 422)
        from f1lab.storage import ExperimentStore
        self.assertEqual(len(ExperimentStore(self.temporary.name).list_runs(eid)), 1)

    def test_catalog_and_physical_replay_persist_with_chunks(self):
        catalog = self.client.get("/api/catalog")
        self.assertEqual(catalog.status_code, 200, catalog.text)
        self.assertGreaterEqual(len(catalog.json()["tracks"]), 40)
        saved = []

        def immediate(kind, function, **kwargs):
            saved.append(function(lambda _: None, lambda: False))
            return "test-race"

        setup = {"scenario": {"model_mode": "full_2d", "track_id": "monza", "total_laps": 3,
                               "rules": {"min_stint_length": 1, "max_stops": 2}},
                 "cars": [{"id": "ghost", "strategy": [["Soft", 2], ["Medium", 1]]}]}
        with patch.object(self.app.state.jobs, "submit", side_effect=immediate):
            response = self.client.post("/api/lab/run", json=setup)
        self.assertEqual(response.status_code, 202, response.text)
        rid = saved[0]["id"]
        replay = self.client.get(f"/api/lab/runs/{rid}").json()
        self.assertEqual(replay["leaderboard"][0]["status"], "finished")
        self.assertGreater(len(replay["frames"]), 10)
        self.assertEqual(replay["frames"], saved[0]["frames"])
        self.assertEqual(self.client.get(f"/api/lab/runs/{rid}/chunks/0").status_code, 200)
        self.assertEqual(self.client.get(f"/api/lab/runs/{rid}/export").status_code, 200)
        self.assertEqual(len(self.client.get("/api/lab/runs").json()["runs"]), 1)

    def test_custom_track_validation_rejects_open_or_nonfinite_geometry(self):
        valid = {"name": "Sandbox square", "points": [[0, 0], [200, 0], [200, 200], [0, 200], [0, 0]]}
        response = self.client.post("/api/tracks/validate", json=valid)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["provenance"]["quality"], "synthetic")
        valid["points"][-1] = [10, 10]
        self.assertEqual(self.client.post("/api/tracks/validate", json=valid).status_code, 422)

    def test_invalid_lab_inputs_are_errors_not_successful_fake_runs(self):
        response = self.client.post("/api/lab/run", json={"scenario": {"model_mode": "full_2d"}, "cars": []})
        self.assertEqual(response.status_code, 422)
        response = self.client.post("/api/lab/run", json={"scenario": {"model_mode": "analytical"},
                                                        "cars": [{"id": "a", "solver": "dp"}]})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.client.get("/api/lab/runs/missing").status_code, 404)


if __name__ == "__main__":
    unittest.main()

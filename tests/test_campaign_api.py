"""Campaign orchestration endpoints must preview first and never submit remotely."""

import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.main import create_app


class TestCampaignAPI(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.app = create_app(self.directory.name)
        self.context = TestClient(self.app)
        self.client = self.context.__enter__()

    def tearDown(self):
        self.context.__exit__(None, None, None)
        self.directory.cleanup()

    def test_presets_and_preview_do_not_submit_or_start_jobs(self):
        response = self.client.get("/api/campaigns/presets")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertFalse(response.json()["remote_submission_enabled"])
        self.assertIn("smoke", [row["id"] for row in response.json()["presets"]])
        preview = self.client.post("/api/campaigns/preview", json={"spec": {"preset": "smoke"}})
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertGreater(preview.json()["total_runs"], 0)
        self.assertEqual(self.client.get("/api/jobs").json()["jobs"], [])

    def test_prepare_download_is_not_remote_submission(self):
        prepared = self.client.post("/api/campaigns/kaggle/prepare", json={"spec": {"preset": "smoke"}, "shards": 2})
        self.assertEqual(prepared.status_code, 200, prepared.text)
        value = prepared.json()
        self.assertFalse(value["submitted"])
        self.assertFalse(value["remote_submission_enabled"])
        response = self.client.get(value["download_url"])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers["content-type"], "application/zip")
        import io
        import zipfile
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            self.assertTrue(any(name.endswith(".ipynb") for name in archive.namelist()))
            self.assertFalse(any(".env" in name or ".git/" in name or "credentials" in name for name in archive.namelist()))
        self.assertEqual(self.client.get("/api/jobs").json()["jobs"], [])
        self.assertEqual(self.client.post("/api/campaigns/kaggle/prepare", json={"shards": 999}).status_code, 422)

    def test_campaign_job_has_identity_and_duplicate_guard(self):
        with patch.object(self.app.state.jobs, "submit", return_value="queued-campaign") as submit:
            response = self.client.post("/api/campaigns", json={"spec": {"preset": "smoke"}, "workers": 1})
        self.assertEqual(response.status_code, 202, response.text)
        self.assertEqual(submit.call_args.kwargs["campaign_id"], response.json()["campaign_id"])
        with patch.object(self.app.state.jobs, "list", return_value=[{"campaign_id": response.json()["campaign_id"], "status": "running"}]):
            duplicate = self.client.post("/api/campaigns", json={"spec": {"preset": "smoke"}})
        self.assertEqual(duplicate.status_code, 422)
        self.assertEqual(self.client.post("/api/campaigns", json={"spec": {"preset": "smoke"}, "workers": 99}).status_code, 422)


if __name__ == "__main__":
    unittest.main()

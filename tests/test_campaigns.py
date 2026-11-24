from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from f1lab.campaigns import (plan_campaign, run_campaign, load_campaign, list_campaigns, shard_plan,
                             export_kaggle_bundle, run_campaign_shard, collect_campaign_outputs,
                             verify_prepared_plan, list_campaign_presets)
from f1lab.config import configuration_hash
from f1lab.experiments.runner import run_case
from f1lab.campaigns.sources import source_files


def tiny_spec():
    base = {"scenarios": [{"model_mode": "analytical", "model_profile": "legacy_monza", "total_laps": 8,
                           "rules": {"min_stint_length": 1}}], "solvers": ["greedy", "dp"],
            "optimizer_seeds": [11, 12], "environment_seeds": [101]}
    return {"name": "Tiny paired end to end", "budget": {"max_cases": 20, "max_evaluations": 100000,
            "max_wall_time_s": 120, "max_workers": 2},
            "stages": [{"id": "reference", "name": "Reference", "role": "reference", "spec": base},
                       {"id": "validation", "name": "Reuse reference evidence", "role": "validation", "spec": deepcopy(base)}]}


def shard_payload(plan, count, index):
    assignment = shard_plan(plan, count)["shards"][index]
    by_id = {case["id"]: case for case in plan["cases"]}
    rows = [run_case(by_id[run_id]) for run_id in assignment["case_ids"]]
    payload = {"schema_version": 1, "campaign_id": plan["campaign_id"], "plan_hash": plan["plan_hash"],
               "source_fingerprint": plan["source_fingerprint"], "shard_count": count, "shard_index": index,
               "shard_hash": assignment["shard_hash"], "case_ids": assignment["case_ids"], "status": "completed",
               "active_elapsed_s": .1, "runs": rows}
    payload["payload_hash"] = configuration_hash(payload)
    return payload


class TestPlanning(unittest.TestCase):
    def test_all_presets_have_real_finite_stages_and_costs(self):
        expected = {"smoke": 14, "research": 612, "extended": 3172}
        self.assertEqual({entry["id"] for entry in list_campaign_presets()}, set(expected))
        for name, count in expected.items():
            with self.subTest(name=name):
                plan = plan_campaign({"preset": name})
                self.assertEqual(plan["total_runs"], count)
                self.assertGreater(plan["estimated_evaluations"], 0)
                self.assertGreater(plan["estimated_car_steps"], 0)
                self.assertLessEqual(plan["total_runs"], plan["budget"]["max_cases"])
                self.assertTrue(any(stage["role"] == "holdout" for stage in plan["stages"]))
                self.assertTrue(plan["cpu_only"])

    def test_deduplicate_stage_measurements_and_deterministic_paired_shards(self):
        a, b = plan_campaign(tiny_spec()), plan_campaign(tiny_spec())
        self.assertEqual(a["plan_hash"], b["plan_hash"])
        self.assertEqual(a["total_runs"], 4)
        self.assertEqual(a["requested_stage_runs"], 8)
        partition = shard_plan(a, 2)
        self.assertEqual(partition, shard_plan(a, 2))
        self.assertEqual({tuple(case["solver"] for case in a["cases"] if case["id"] in shard["case_ids"]) for shard in partition["shards"]}, {("greedy", "dp")})
        self.assertEqual(len({case_id for shard in partition["shards"] for case_id in shard["case_ids"]}), 4)
        with self.assertRaises(ValueError):
            shard_plan(a, 3)

    def test_invalid_fields_limits_and_holdout_leakage(self):
        for spec in ({"preset": "smoke", "secret": "not-accepted"}, {"preset": "smoke", "budget": {"max_cases": 1}},
                     {"preset": "smoke", "budget": {"max_wall_time_s": 0}}):
            with self.assertRaises(ValueError):
                plan_campaign(spec)
        spec = tiny_spec()
        spec["stages"][0]["role"] = "tuning"
        spec["stages"][1]["role"] = "holdout"
        spec["stages"][1]["spec"]["optimizer_seeds"] = [99]
        with self.assertRaisesRegex(ValueError, "environment seeds"):
            plan_campaign(spec)

    def test_source_allowlist_no_extra_user_file_or_symlink(self):
        root = Path(__file__).resolve().parents[1]
        manifest = source_files()
        self.assertIn("data/tracks/upstream/LICENSE.md", manifest)
        self.assertIn("f1lab/campaigns/collection.py", manifest)
        self.assertFalse(any(any(part.startswith(".") for part in Path(name).parts) for name in manifest))
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            (temp / "f1lab" / "campaigns").mkdir(parents=True)
            (temp / "f1lab" / "campaigns" / "runner.py").symlink_to(root / "f1lab" / "campaigns" / "runner.py")
            with self.assertRaisesRegex(ValueError, "symlink"):
                source_files(temp)


class TestRunAndCollect(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def test_actual_campaign_reuse_resume_and_report_stage_shape(self):
        result = run_campaign(tiny_spec(), self.root, workers=2)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["summary"]["successful_count"], 4)
        self.assertEqual(result["stages"][1]["summary"]["successful_count"], 4)
        self.assertIsNone(result["stages"][1]["experiment_id"])
        archived = load_campaign(self.root, result["campaign_id"])
        self.assertIsInstance(archived["stages"], list)
        self.assertIn("stage_records", archived)
        self.assertTrue(Path(result["artifacts"]["json"]).is_file())
        resumed = run_campaign(tiny_spec(), self.root, campaign_id=result["campaign_id"], workers=1)
        self.assertEqual(resumed["runs"], result["runs"])
        self.assertEqual(len(list_campaigns(self.root)), 1)

    def test_wall_budget_interrupts_worker_and_resume_does_not_reset(self):
        spec = tiny_spec()
        spec["budget"]["max_wall_time_s"] = .01
        result = run_campaign(spec, self.root, workers=1)
        self.assertEqual(result["status"], "budget_exhausted")
        self.assertEqual(result["summary"]["requested_count"], 4)
        before = result["active_elapsed_s"]
        resumed = run_campaign(spec, self.root, workers=1)
        self.assertEqual(resumed["status"], "budget_exhausted")
        self.assertGreaterEqual(resumed["active_elapsed_s"], before)
        self.assertEqual(resumed["summary"]["successful_count"], 0)

    def test_collection_idempotent_missing_then_complete_and_forgery_rejection(self):
        plan = plan_campaign(tiny_spec())
        plan["partition"] = shard_plan(plan, 2)
        paths = []
        for index in range(2):
            payload = shard_payload(plan, 2, index)
            path = self.root / f"shard-{index}.json"
            path.write_text(json.dumps(payload))
            paths.append(path)
        output = self.root / "collected"
        partial = collect_campaign_outputs(plan, paths[:1], output)
        self.assertEqual(partial["status"], "incomplete")
        self.assertEqual(partial["summary"]["missing_count"], 2)
        self.assertFalse(any(group["eligible_for_ranking"] for group in partial["summary"]["groups"]))
        complete = collect_campaign_outputs(plan, paths, output)
        self.assertEqual(complete["status"], "completed")
        self.assertEqual(complete["summary"]["successful_count"], 4)
        repeated = collect_campaign_outputs(plan, paths, output)
        self.assertEqual(repeated["runs"], complete["runs"])
        forged = json.loads(paths[0].read_text())
        forged["runs"][0]["manifest"]["implementation_fingerprint"] = "wrong-source"
        forged["payload_hash"] = configuration_hash({key: value for key, value in forged.items() if key != "payload_hash"})
        bad = self.root / "forged.json"
        bad.write_text(json.dumps(forged))
        with self.assertRaisesRegex(ValueError, "implementation"):
            collect_campaign_outputs(plan, [bad], self.root / "reject-forged")
        forged = json.loads(paths[0].read_text())
        forged["runs"][0]["manifest"]["configuration"]["total_laps"] = 99
        forged["runs"][0]["manifest"]["configuration_hash"] = configuration_hash(forged["runs"][0]["manifest"]["configuration"])
        forged["payload_hash"] = configuration_hash({key: value for key, value in forged.items() if key != "payload_hash"})
        bad.write_text(json.dumps(forged))
        with self.assertRaisesRegex(ValueError, "configuration differs"):
            collect_campaign_outputs(plan, [bad], self.root / "reject-config")
        # A rejected import never damages the already complete collection.
        self.assertEqual(json.loads((output / "collection.json").read_text())["summary"]["successful_count"], 4)

    def test_resumed_shard_collection_monotonic_terminal_evidence_immutable(self):
        from f1lab.experiments.runner import _case_metadata
        plan = plan_campaign(tiny_spec())
        plan["partition"] = shard_plan(plan, 2)
        payload = shard_payload(plan, 2, 0)
        completed_rows = deepcopy(payload["runs"])
        interrupted = deepcopy(payload)
        interrupted["status"] = "cancelled"
        by_id = {case["id"]: case for case in plan["cases"]}
        interrupted["runs"][1] = {**_case_metadata(by_id[completed_rows[1]["id"]]), "status": "interrupted"}
        interrupted["payload_hash"] = configuration_hash({key: value for key, value in interrupted.items() if key != "payload_hash"})
        path = self.root / "resumable.json"
        path.write_text(json.dumps(interrupted))
        output = self.root / "resumable-collect"
        first = collect_campaign_outputs(plan, [path], output)
        self.assertEqual(first["summary"]["successful_count"], 1)
        path.write_text(json.dumps(payload))
        second = collect_campaign_outputs(plan, [path], output)
        self.assertEqual(second["summary"]["successful_count"], 2)
        state = json.loads((output / "collection.json").read_text())
        self.assertEqual(len(state["accepted_shards"]["0"]["previous_payload_hashes"]), 1)
        payload["runs"][0]["race_time_s"] += 1
        payload["payload_hash"] = configuration_hash({key: value for key, value in payload.items() if key != "payload_hash"})
        path.write_text(json.dumps(payload))
        with self.assertRaisesRegex(ValueError, "terminal"):
            collect_campaign_outputs(plan, [path], output)

    def test_bundle_is_deterministic_and_actual_launcher_spawn_safe(self):
        path = export_kaggle_bundle(tiny_spec(), self.root / "kit.zip", shards=2)
        again = export_kaggle_bundle(tiny_spec(), self.root / "kit-again.zip", shards=2)
        self.assertEqual(path.read_bytes(), again.read_bytes())
        kit = self.root / "kit"
        with zipfile.ZipFile(path) as archive:
            archive.extractall(kit)
            metadata = json.loads(archive.read("kernel-metadata.json"))
            self.assertFalse(metadata["enable_gpu"])
            self.assertFalse(metadata["enable_internet"])
            source = zipfile.ZipFile(io.BytesIO(archive.read("source.zip")))
            names = source.namelist()
            self.assertIn("data/tracks/upstream/LICENSE.md", names)
            self.assertFalse(any(name.startswith(("output/", ".git/", ".venv/", "backend/", "frontend/")) for name in names))
        out = self.root / "remote-output"
        (out / "verified-source").mkdir(parents=True)
        (out / "verified-source" / "numpy.py").write_text("raise RuntimeError('UNVERIFIED STALE MODULE')")
        env = {**os.environ, "OPENBLAS_NUM_THREADS": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        env.pop("PYTHONPATH", None)
        process = subprocess.run([sys.executable, "-B", str(kit / "run_campaign.py"), "--plan", str(kit / "campaign-plan.json"),
                                  "--shard-index", "0", "--workers", "1", "--output", str(out)],
                                 cwd=self.root, env=env, text=True, capture_output=True, timeout=90)
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        payload = json.loads((out / "shard-000-results.json").read_text())
        self.assertEqual(payload["status"], "completed")
        self.assertEqual(len(payload["runs"]), 2)
        self.assertEqual(len(list(out.glob("verified-source-*"))), 1)
        plan = json.loads((kit / "campaign-plan.json").read_text())
        collected = collect_campaign_outputs(plan, [out / "shard-000-results.json"], self.root / "portable-collected")
        self.assertEqual(collected["summary"]["successful_count"], 2)
        self.assertEqual(collected["summary"]["requested_count"], 4)


if __name__ == "__main__":
    unittest.main()

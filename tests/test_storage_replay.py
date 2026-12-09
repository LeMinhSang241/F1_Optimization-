import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from f1lab.storage import ExperimentStore
from f1lab.replay import ReplayWriter, ReplayReader, sample_replay_at_time


class TestExperimentStore(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.store = ExperimentStore(self.temporary.name)
        self.spec = {"name": "roundtrip"}
        self.plan = {"cases": [{"id": "run-1", "solver": "dp", "cohort_id": "cohort"}], "total_runs": 1}
        self.id = self.store.create_experiment(self.spec, self.plan)

    def test_roundtrip_transactional_run_artifact_and_restart(self):
        row = {"id": "run-1", "status": "completed", "race_time_s": 10, "solver": "dp", "cohort_id": "cohort"}
        self.store.save_run(self.id, row)
        self.store.save_artifact(self.id, "summary.json", {"hello": [1, 2]})
        restarted = ExperimentStore(self.temporary.name)
        self.assertEqual(restarted.list_runs(self.id), [row])
        self.assertEqual(restarted.get_run(self.id, "run-1"), row)
        self.assertEqual(restarted.read_artifact(self.id, "summary.json"), {"hello": [1, 2]})
        self.assertEqual(len(restarted.list_experiments()), 1)
        self.assertEqual(restarted.get_experiment(self.id)["total_runs"], 1)

    def test_nan_and_unsafe_paths_and_foreign_runs_are_rejected(self):
        for value in ("../escape", "x/y", "..", "", "/etc/passwd"):
            with self.assertRaises(ValueError):
                self.store.get_experiment(value)
            with self.assertRaises(ValueError):
                self.store.save_artifact(self.id, value, {})
        with self.assertRaises(ValueError):
            self.store.save_run(self.id, {"id": "not-planned", "status": "failed"})
        with self.assertRaises(ValueError):
            self.store.save_artifact(self.id, "nan.json", {"value": float("nan")})
        with self.assertRaises(KeyError):
            self.store.read_artifact(self.id, "nan.json")

    def test_artifact_failed_publish_preserves_old_version_and_checksum(self):
        self.store.save_artifact(self.id, "data", b"first")
        with patch("f1lab.storage.os.replace", side_effect=OSError("simulated write failure")):
            with self.assertRaises(OSError):
                self.store.save_artifact(self.id, "data", b"second")
        self.assertEqual(self.store.read_artifact(self.id, "data"), b"first")
        artifact = next(self.store.experiment_path(self.id).glob("artifacts/*-data"))
        artifact.write_bytes(b"tampered")
        with self.assertRaisesRegex(OSError, "checksum"):
            self.store.read_artifact(self.id, "data")

    def test_duplicate_coordinator_lock_rejected(self):
        with self.store.execution_lock(self.id):
            with self.assertRaisesRegex(ValueError, "active coordinator"):
                with ExperimentStore(self.temporary.name).execution_lock(self.id):
                    pass
        with self.store.execution_lock(self.id):
            pass

    def test_exports_include_full_spec_and_manifest_and_parquet(self):
        row = {"id": "run-1", "status": "completed", "race_time_s": 10, "solver": "dp",
               "cohort_id": "cohort", "manifest": {"model": {"checksum": "abc"}}, "environment_seed": 1, "optimizer_seed": 1}
        self.store.save_run(self.id, row)
        payload = json.loads(self.store.export_experiment(self.id, "json").read_text())
        self.assertEqual(payload["experiment"]["spec"], self.spec)
        self.assertEqual(payload["summary"]["requested_count"], 1)
        data = list(csv.DictReader(io.StringIO(self.store.export_experiment(self.id, "csv").read_text())))
        self.assertEqual(json.loads(data[0]["experiment_spec"]), self.spec)
        self.assertEqual(json.loads(data[0]["manifest"]), row["manifest"])
        try:
            import pyarrow.parquet as pq
        except ImportError:
            with self.assertRaisesRegex(RuntimeError, "pyarrow"):
                self.store.export_experiment(self.id, "parquet")
        else:
            table = pq.read_table(self.store.export_experiment(self.id, "parquet"))
            self.assertEqual(table.num_rows, 1)
            self.assertEqual(json.loads(table.to_pylist()[0]["manifest"]), row["manifest"])

    def test_parquet_retains_fields_appearing_only_in_later_rows(self):
        try:
            import pyarrow.parquet as pq
        except ImportError:
            self.skipTest("optional pyarrow missing")
        plan = {"cases": [{"id": "first"}, {"id": "second"}], "total_runs": 2}
        experiment_id = self.store.create_experiment({}, plan)
        self.store.save_run(experiment_id, {"id": "first", "status": "failed", "error": "first failure"})
        self.store.save_run(experiment_id, {"id": "second", "status": "completed", "solver": "greedy", "race_time_s": 10.,
                                            "manifest": {"later": True}, "checkpoint_records": [{"checkpoint": 2}]})
        path = self.store.export_experiment(experiment_id, "parquet")
        table = pq.read_table(path)
        self.assertIn("checkpoint_records", table.column_names)
        self.assertEqual(json.loads(table.to_pylist()[1]["checkpoint_records"]), [{"checkpoint": 2}])
        self.assertTrue(path.with_suffix(".manifest.json").is_file())


class TestReplay(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "replay"
        self.replay = {"schema_version": 1, "summary": {"winner": "a"}, "frames": [
            {"time_s": 0, "cars": [{"id": "a", "x_m": 0, "y_m": 0, "heading_rad": 3.1, "status": "running"}]},
            {"time_s": 1, "cars": [{"id": "a", "x_m": 10, "y_m": 4, "heading_rad": -3.1, "status": "finished"}]},
            {"time_s": 2, "cars": [{"id": "a", "x_m": 10, "y_m": 4, "heading_rad": -3.1, "status": "finished"}]},
        ]}

    def test_chunked_roundtrip(self):
        writer = ReplayWriter(self.root, chunk_size=2)
        manifest = writer.write(self.replay)
        self.assertEqual(manifest["frame_count"], 3)
        self.assertEqual(len(manifest["chunks"]), 2)
        self.assertEqual(ReplayReader(self.root).read(), self.replay)
        self.assertEqual(writer.read_chunk(1)["frames"], self.replay["frames"][2:])
        with self.assertRaises(IndexError):
            writer.read_chunk(2)

    def test_partial_write_not_published(self):
        with patch("f1lab.replay.atomic_write", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                ReplayWriter(self.root, 1).write(self.replay)
        self.assertFalse((self.root / "manifest.json").exists())
        bad = {**self.replay, "frames": [self.replay["frames"][0]] * 2}
        with self.assertRaises(ValueError):
            ReplayWriter(self.root).write(bad)

    def test_interpolate_shortest_heading_and_freeze_finish(self):
        frame = sample_replay_at_time(self.replay, .5)
        self.assertEqual(frame["cars"][0]["x_m"], 5)
        self.assertGreater(frame["cars"][0]["heading_rad"], 3.1)
        self.assertEqual(sample_replay_at_time(self.replay, 1.5)["cars"][0]["x_m"], 10)
        self.assertEqual(sample_replay_at_time(self.replay, 9), self.replay["frames"][-1])


if __name__ == "__main__":
    unittest.main()

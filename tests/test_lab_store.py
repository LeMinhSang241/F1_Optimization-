from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend.lab_store import LabStore, atomic_json


class TestLabStore(unittest.TestCase):
    def test_failed_result_publication_not_in_history(self):
        with tempfile.TemporaryDirectory() as root:
            store = LabStore(root)
            value = {"schema_version": 1, "frames": [], "leaderboard": [], "configuration": {},
                     "model_mode": "full_2d", "race_mode": "ghost", "track": {"id": "sandbox"}}
            with patch("backend.lab_store.atomic_json", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    store.save(value)
            self.assertEqual(store.list(), [])
            rid = next(store.root.iterdir()).name
            with self.assertRaises(KeyError):
                store.get(rid)

    def test_symlink_escape_and_invalid_ids_are_rejected(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as other:
            store = LabStore(root)
            (store.root / "escape").symlink_to(other, target_is_directory=True)
            with self.assertRaises(ValueError):
                store.get("escape")
            for value in ("../", "foo/bar", "", "a.b"):
                with self.assertRaises(ValueError):
                    store.get(value)


if __name__ == "__main__":
    unittest.main()

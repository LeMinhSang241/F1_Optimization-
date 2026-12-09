"""Persist replay manifests/chunks atomically; never trust paths from HTTP."""

from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import threading
from uuid import uuid4


_ID = re.compile(r"^[a-zA-Z0-9_-]{1,96}$")


def safe_id(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError("invalid resource ID")
    return value


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    encoded = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    if temporary.resolve().parent != path.resolve().parent:
        raise ValueError("unexpected atomic temporary path")
    os.replace(temporary, path)
    if hasattr(os, "O_DIRECTORY"):
        descriptor = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


class LabStore:
    def __init__(self, root):
        self.root = Path(root).resolve() / "lab_runs"
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def save(self, result):
        from f1lab.replay import ReplayWriter

        run_id = uuid4().hex
        directory = self.root / run_id
        directory.mkdir()
        replay = deepcopy(result)
        replay["id"] = run_id
        replay["created_at"] = datetime.now(timezone.utc).isoformat()
        frames = replay.pop("frames", [])
        writer = ReplayWriter(directory / "replay", chunk_size=500)
        manifest = writer.write({**replay, "frames": frames})
        metadata = {"id": run_id, "created_at": replay["created_at"],
                    "track_id": replay.get("track", {}).get("id"),
                    "track_name": replay.get("track", {}).get("name"),
                    "race_mode": replay.get("race_mode"), "model_mode": replay.get("model_mode"),
                    "total_laps": replay.get("configuration", {}).get("scenario", {}).get("total_laps"),
                    "car_count": len(replay.get("leaderboard", [])), "frame_count": len(frames)}
        with self._lock:
            atomic_json(directory / "result.json", {**replay, "replay_manifest": manifest})
            # Metadata is the publication marker and must be committed last.
            atomic_json(directory / "metadata.json", metadata)
        return {**replay, "frames": frames, "replay_manifest": manifest}

    def list(self):
        values = []
        with self._lock:
            for directory in self.root.iterdir():
                path = directory / "metadata.json"
                if directory.is_dir() and path.is_file():
                    try:
                        values.append(json.loads(path.read_text(encoding="utf-8")))
                    except (ValueError, OSError):
                        continue  # Interrupted writes are not published as complete runs.
        return sorted(values, key=lambda row: row["created_at"], reverse=True)

    def _directory(self, run_id):
        directory = (self.root / safe_id(run_id)).resolve()
        if directory.parent != self.root:
            raise ValueError("resource path escapes replay root")
        return directory

    def get(self, run_id, *, frames=True):
        from f1lab.replay import ReplayReader

        directory = self._directory(run_id)
        path = directory / "result.json"
        if not path.is_file() or not (directory / "metadata.json").is_file():
            raise KeyError(run_id)
        result = json.loads(path.read_text(encoding="utf-8"))
        if frames:
            replay = ReplayReader(directory / "replay").read()
            result["frames"] = replay["frames"]
        else:
            result["frames"] = []
        return result

    def chunk(self, run_id, index):
        from f1lab.replay import ReplayReader

        directory = self._directory(run_id)
        if not (directory / "metadata.json").is_file():
            raise KeyError(run_id)
        if not isinstance(index, int) or index < 0:
            raise ValueError("chunk index must be nonnegative")
        return ReplayReader(directory / "replay").read_chunk(index)

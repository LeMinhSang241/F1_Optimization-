"""Versioned, gzip-chunked replay publication and timestamp-only interpolation.

A manifest is published last. Readers never mistake an interrupted series of
chunk writes for a complete replay. Simulation remains the source of all race
results; interpolation only changes renderable numeric position/state fields.
"""
from __future__ import annotations

import bisect
from copy import deepcopy
import gzip
import hashlib
import json
import math
from pathlib import Path
import uuid

from .schemas import finite_number, integer
from .storage import atomic_write, checked_path, json_bytes, safe_id


class ReplayWriter:
    def __init__(self, root, chunk_size=500):
        self.root = Path(root).expanduser().resolve()
        self.chunk_size = integer("chunk_size", chunk_size, 1)
        if self.chunk_size > 10000:
            raise ValueError("chunk_size must not exceed 10000 frames")

    def write(self, replay):
        if not isinstance(replay, dict) or replay.get("schema_version", 1) != 1:
            raise ValueError("replay must be a schema_version 1 object")
        frames = replay.get("frames")
        if not isinstance(frames, list):
            raise ValueError("replay.frames must be a list")
        previous = -1.0
        for index, frame in enumerate(frames):
            if not isinstance(frame, dict) or not isinstance(frame.get("cars"), list):
                raise ValueError(f"replay.frames[{index}] must contain a cars list")
            timestamp = finite_number(f"replay.frames[{index}].time_s", frame.get("time_s"), 0)
            if timestamp <= previous:
                raise ValueError("replay frame timestamps must be strictly increasing")
            previous = timestamp
        # Validate the complete payload before writing anything, including NaN in telemetry.
        json_bytes(replay)
        self.root.mkdir(parents=True, exist_ok=True)
        generation = uuid.uuid4().hex
        chunks = []
        for start in range(0, len(frames), self.chunk_size):
            index = len(chunks)
            subset = frames[start:start + self.chunk_size]
            name = f"{generation}-{index:06d}.json.gz"
            payload = {"schema_version": 1, "index": index, "frames": subset}
            data = gzip.compress(json_bytes(payload), compresslevel=6, mtime=0)
            atomic_write(checked_path(self.root, name), data)
            chunks.append({"index": index, "name": name, "frame_count": len(subset),
                           "first_time_s": subset[0]["time_s"], "last_time_s": subset[-1]["time_s"],
                           "sha256": hashlib.sha256(data).hexdigest(), "size_bytes": len(data)})
        manifest = {"schema_version": 1, "complete": True, "compression": "gzip",
                    "frame_count": len(frames), "chunk_size": self.chunk_size,
                    "first_time_s": frames[0]["time_s"] if frames else None,
                    "last_time_s": frames[-1]["time_s"] if frames else None,
                    "chunks": chunks, "replay": {key: value for key, value in replay.items() if key != "frames"}}
        atomic_write(checked_path(self.root, "manifest.json"), json_bytes(manifest))
        return manifest

    def read_chunk(self, index):
        return ReplayReader(self.root).read_chunk(index)


class ReplayReader:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()

    def manifest(self):
        manifest = json.loads(checked_path(self.root, "manifest.json").read_text(encoding="utf-8"))
        if manifest.get("schema_version") != 1 or manifest.get("complete") is not True:
            raise ValueError("replay manifest is unsupported or not complete")
        return manifest

    def read_chunk(self, index):
        return self._read_chunk(index, self.manifest())

    def _read_chunk(self, index, manifest):
        index = integer("chunk index", index)
        if index >= len(manifest["chunks"]):
            raise IndexError(f"replay chunk {index} not found")
        entry = manifest["chunks"][index]
        name = safe_id(entry["name"], "chunk name")
        data = checked_path(self.root, name).read_bytes()
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise OSError(f"replay chunk {index} checksum mismatch")
        payload = json.loads(gzip.decompress(data))
        if payload.get("index") != index or len(payload.get("frames", [])) != entry["frame_count"]:
            raise ValueError("replay chunk does not match its manifest")
        return payload

    def read(self):
        manifest = self.manifest()
        replay = deepcopy(manifest["replay"])
        replay["frames"] = [frame for index in range(len(manifest["chunks"]))
                            for frame in self._read_chunk(index, manifest)["frames"]]
        if len(replay["frames"]) != manifest["frame_count"]:
            raise ValueError("replay frame count does not match its manifest")
        return replay


def sample_replay_at_time(replay, time_s):
    """Return an interpolated frame, with shortest-angle heading and frozen finish.

    Discrete lap/tyre/pit/status/rank fields are held from the left sample. No
    standings, crossings, finish times or race results are inferred here.
    """
    time_s = finite_number("time_s", time_s, 0)
    frames = replay.get("frames", [])
    if not frames:
        return {"time_s": time_s, "cars": []}
    times = [frame["time_s"] for frame in frames]
    if time_s <= times[0]:
        return deepcopy(frames[0])
    if time_s >= times[-1]:
        return deepcopy(frames[-1])
    index = bisect.bisect_right(times, time_s) - 1
    left, right = frames[index], frames[index + 1]
    fraction = (time_s - left["time_s"]) / (right["time_s"] - left["time_s"])
    next_cars = {car["id"]: car for car in right["cars"]}
    cars = []
    for car in left["cars"]:
        interpolated = deepcopy(car)
        next_car = next_cars.get(car["id"])
        if next_car and car.get("status") not in {"finished", "completed", "dnf", "cancelled", "invalid"}:
            for field in ("x_m", "y_m", "speed_mps", "slip_rad", "wear", "grip"):
                if field in car and field in next_car:
                    interpolated[field] = car[field] + fraction * (next_car[field] - car[field])
            if "heading_rad" in car and "heading_rad" in next_car:
                delta = (next_car["heading_rad"] - car["heading_rad"] + math.pi) % (2 * math.pi) - math.pi
                interpolated["heading_rad"] = car["heading_rad"] + fraction * delta
        cars.append(interpolated)
    return {"time_s": time_s, "cars": cars}


__all__ = ["ReplayWriter", "ReplayReader", "sample_replay_at_time"]

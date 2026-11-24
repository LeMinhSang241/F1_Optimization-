"""Read-only, checksum-verified offline catalog. No network during list/get."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re

from .geometry import TrackGeometry
from .importer import DEFAULT_ROOT, SOURCE_REVISION, SOURCE_SHA256


def track_from_scenario(scenario):
    """Resolve catalog or explicit local-metre sandbox JSON; never a host path."""
    custom=scenario.get("track_geometry")
    if custom is None:
        return TrackCatalog().get_track(scenario.get("track_id","monza"))
    if not isinstance(custom,dict):
        raise ValueError("scenario.track_geometry must be an object")
    track_id=scenario.get("track_id",custom.get("id","custom_preview"))
    if not isinstance(track_id,str) or not re.fullmatch(r"[a-z0-9_-]{1,60}",track_id):
        raise ValueError("custom track_id must be a safe identifier")
    if custom.get("id",track_id)!=track_id:
        raise ValueError("track_geometry.id disagrees with track_id")
    points=custom.get("points")
    if not isinstance(points,list):
        raise ValueError("track_geometry.points must be a closed local-metre polyline")
    checksum=sha256(json.dumps(points,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    return TrackGeometry(id=track_id,name=custom.get("name","Custom sandbox"),
        points=tuple(tuple(p) for p in points),width_m=custom.get("width_m",12.),
        provenance={"source":"user sandbox JSON","quality":"synthetic","geometry_sha256":checksum,
                    "calibrated":False,"assumptions":["User supplied local-metre closed route; width and pit path estimated."]},
        metadata={"start_quality":"user_first_vertex","direction_quality":"user_vertex_order"})


class TrackCatalog:
    def __init__(self, root=None):
        self.root=DEFAULT_ROOT if root is None else Path(root)
        path=self.root/"catalog.json"
        if not path.is_file():
            raise ValueError(f"offline track catalog missing: {path}; run the explicit importer")
        self._catalog=json.loads(path.read_text(encoding="utf-8"))
        if self._catalog.get("revision")!=SOURCE_REVISION or self._catalog.get("source_sha256")!=SOURCE_SHA256:
            raise ValueError("unsupported track catalog provenance")
        self._entries={entry["id"]:entry for entry in self._catalog["tracks"]}
        self._aliases={entry["source_id"]:entry["id"] for entry in self._catalog["tracks"]}
        self._loaded={}

    def list_tracks(self):
        return deepcopy(self._catalog["tracks"])

    @property
    def failures(self):
        return deepcopy(self._catalog.get("failures",[]))

    def get_track(self, track_id):
        if not isinstance(track_id,str) or not re.fullmatch(r"[a-z0-9_-]{1,60}",track_id):
            raise ValueError("track_id must identify a supported circuit")
        track_id=self._aliases.get(track_id,track_id)
        if track_id not in self._entries:
            raise ValueError(f"unsupported track_id {track_id!r}")
        if track_id not in self._loaded:
            entry=self._entries[track_id]
            path=(self.root/entry["cache"]).resolve()
            if not path.is_relative_to(self.root.resolve()):
                raise ValueError("catalog cache path escapes root")
            payload=json.loads(path.read_text(encoding="utf-8"))
            checksum=sha256(json.dumps(payload["points"],separators=(",",":")).encode()).hexdigest()
            if checksum!=entry["provenance"]["geometry_sha256"]:
                raise ValueError(f"cached map {track_id} geometry checksum mismatch")
            self._loaded[track_id]=TrackGeometry(id=payload["id"],name=payload["name"],
                points=tuple(tuple(p) for p in payload["points"]),width_m=payload["width_m"],
                pit_path=payload["pit_path"],provenance=payload["provenance"],metadata=payload.get("metadata",{}))
        return self._loaded[track_id]

    def validate(self):
        for entry in self.list_tracks():
            self.get_track(entry["id"])
        return {"valid":True,"count":len(self._entries),"failures":self.failures}

    def refresh(self):
        from .importer import import_catalog
        import_catalog(refresh=True,root=self.root)
        self.__init__(self.root)
        return self.list_tracks()

"""Transactional experiment metadata and atomically published local artifacts.

Workers return JSON-compatible results; only the coordinating process writes here.
SQLite transactions publish a run as a whole. Artifact contents are fsynced and
renamed before a checksum/encoding record is committed; unregistered orphan files
from a crash are never served as completed artifacts.
"""
from __future__ import annotations

from contextlib import contextmanager
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import threading
import uuid

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")


def safe_id(value, field="id"):
    if not isinstance(value, str) or not _ID.fullmatch(value) or value in {".", ".."}:
        raise ValueError(f"{field} must contain only letters, numbers, '.', '_' or '-' (1..128 characters)")
    return value


@contextmanager
def file_lock(path: Path, *, blocking: bool = False, busy_message: str = "resource already locked"):
    """Cross-platform advisory file lock (POSIX flock / Windows msvcrt)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        try:
            import fcntl
        except ImportError:
            import msvcrt

            stream.seek(0, os.SEEK_END)
            if stream.tell() == 0:
                stream.write(b"\0")
                stream.flush()
            stream.seek(0)
            mode = msvcrt.LK_LOCK if blocking else msvcrt.LK_NBLCK
            try:
                msvcrt.locking(stream.fileno(), mode, 1)
            except OSError as error:
                raise ValueError(busy_message) from error
            try:
                yield
            finally:
                try:
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
        else:
            flags = fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB)
            try:
                fcntl.flock(stream, flags)
            except BlockingIOError as error:
                raise ValueError(busy_message) from error
            try:
                yield
            finally:
                fcntl.flock(stream, fcntl.LOCK_UN)


def json_bytes(payload):
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def checked_path(root: Path, *parts) -> Path:
    """Reject symlinks escaping the requested persistence root as well as '..'."""
    root = Path(root).resolve()
    candidate = root.joinpath(*parts).resolve()
    if not candidate.is_relative_to(root) or candidate == root:
        raise ValueError("storage path escapes its root")
    return candidate


def atomic_write(path: Path, data: bytes) -> Path:
    """Write one complete file; a failed replacement leaves the old file intact."""
    path = Path(path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".pending-", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name).resolve()
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        # Both paths have been resolved and verified to be in this exact parent.
        if temporary.parent != path.parent:
            raise ValueError("unexpected temporary-file location")
        os.replace(temporary, path)
        temporary = None
        # Persist the directory entry on POSIX; not all platforms expose O_DIRECTORY.
        if hasattr(os, "O_DIRECTORY"):
            descriptor = os.open(path.parent, os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        return path
    finally:
        if temporary is not None and temporary.parent == path.parent and temporary.exists():
            temporary.unlink()


def _now():
    return datetime.now(timezone.utc).isoformat()


class ExperimentStore:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = checked_path(self.root, "experiments.sqlite3")
        self._lock = threading.RLock()
        with self._connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS experiments (
                    id TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    status TEXT NOT NULL, spec TEXT NOT NULL, plan TEXT NOT NULL,
                    progress TEXT NOT NULL, error TEXT
                );
                CREATE TABLE IF NOT EXISTS runs (
                    experiment_id TEXT NOT NULL REFERENCES experiments(id),
                    id TEXT NOT NULL, status TEXT NOT NULL, updated_at TEXT NOT NULL,
                    payload TEXT NOT NULL, PRIMARY KEY (experiment_id, id)
                );
                CREATE TABLE IF NOT EXISTS artifacts (
                    experiment_id TEXT NOT NULL REFERENCES experiments(id),
                    name TEXT NOT NULL, encoding TEXT NOT NULL, checksum TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL, updated_at TEXT NOT NULL,
                    PRIMARY KEY (experiment_id, name)
                );
            """)

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.db_path, timeout=30)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=FULL")
            with connection:
                yield connection
        finally:
            connection.close()

    def experiment_path(self, experiment_id):
        safe_id(experiment_id, "experiment_id")
        return checked_path(self.root, "experiments", experiment_id)

    def create_experiment(self, spec, plan):
        spec_json, plan_json = json_bytes(spec).decode(), json_bytes(plan).decode()
        experiment_id = "exp-" + uuid.uuid4().hex
        now = _now()
        total = len(plan.get("cases", []))
        progress = {"total": total, "finished": 0, "completed": 0, "failed": 0,
                    "running": 0, "pending": total}
        with self._lock, self._connect() as connection:
            connection.execute("INSERT INTO experiments VALUES (?,?,?,?,?,?,?,?)",
                               (experiment_id, now, now, "queued", spec_json, plan_json,
                                json_bytes(progress).decode(), None))
        self.experiment_path(experiment_id).mkdir(parents=True, exist_ok=True)
        return experiment_id

    def update_experiment(self, experiment_id, *, status=None, progress=None, error=None):
        self.get_experiment(experiment_id)
        if status is not None and status not in {"queued", "running", "completed", "cancelled", "interrupted", "failed"}:
            raise ValueError("unsupported experiment status")
        assignments, values = ["updated_at=?", "error=?"], [_now(), error]
        if status is not None:
            assignments.append("status=?")
            values.append(status)
        if progress is not None:
            assignments.append("progress=?")
            values.append(json_bytes(progress).decode())
        values.append(experiment_id)
        with self._lock, self._connect() as connection:
            connection.execute(f"UPDATE experiments SET {','.join(assignments)} WHERE id=?", values)

    def get_experiment(self, experiment_id):
        safe_id(experiment_id, "experiment_id")
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM experiments WHERE id=?", (experiment_id,)).fetchone()
        if row is None:
            raise KeyError(f"unknown experiment {experiment_id!r}")
        result = dict(row)
        for field in ("spec", "plan", "progress"):
            result[field] = json.loads(result[field])
        result["total_runs"] = result["plan"].get("total_runs", len(result["plan"].get("cases", [])))
        return result

    def list_experiments(self):
        with self._connect() as connection:
            rows = connection.execute("SELECT id FROM experiments ORDER BY created_at DESC, id").fetchall()
        return [self.get_experiment(row["id"]) for row in rows]

    def save_run(self, experiment_id, result):
        experiment = self.get_experiment(experiment_id)
        if not isinstance(result, dict):
            raise ValueError("run result must be an object")
        run_id = safe_id(result.get("id"), "run id")
        if result.get("status") not in {"queued", "running", "completed", "invalid", "dnf", "failed", "cancelled", "interrupted"}:
            raise ValueError("unsupported run status")
        expected = {case["id"] for case in experiment["plan"].get("cases", [])}
        if expected and run_id not in expected:
            raise ValueError("run id is not part of the persisted experiment plan")
        encoded = json_bytes(result).decode()
        with self._lock, self._connect() as connection:
            connection.execute("""INSERT INTO runs VALUES (?,?,?,?,?)
                ON CONFLICT(experiment_id,id) DO UPDATE SET
                status=excluded.status, updated_at=excluded.updated_at, payload=excluded.payload""",
                (experiment_id, run_id, result["status"], _now(), encoded))

    def get_run(self, experiment_id, run_id):
        self.get_experiment(experiment_id)
        safe_id(run_id, "run id")
        with self._connect() as connection:
            row = connection.execute("SELECT payload FROM runs WHERE experiment_id=? AND id=?",
                                     (experiment_id, run_id)).fetchone()
        if row is None:
            raise KeyError(f"unknown run {run_id!r}")
        return json.loads(row["payload"])

    def list_runs(self, experiment_id):
        experiment = self.get_experiment(experiment_id)
        with self._connect() as connection:
            rows = connection.execute("SELECT id,payload FROM runs WHERE experiment_id=? ORDER BY id",
                                      (experiment_id,)).fetchall()
        positions = {case["id"]: index for index, case in enumerate(experiment["plan"].get("cases", []))}
        return [json.loads(row["payload"]) for row in sorted(rows, key=lambda row: positions.get(row["id"], len(positions)))]

    def save_artifact(self, experiment_id, name, payload):
        self.get_experiment(experiment_id)
        safe_id(name, "artifact name")
        if isinstance(payload, bytes):
            encoding, data = "bytes", payload
        elif isinstance(payload, str):
            encoding, data = "text", payload.encode("utf-8")
        else:
            encoding, data = "json", json_bytes(payload)
        path = checked_path(self.experiment_path(experiment_id), "artifacts", name)
        # Publish under a content-addressed name, so an interrupted replacement cannot
        # invalidate a previously registered version of this logical artifact.
        digest = hashlib.sha256(data).hexdigest()
        physical = checked_path(path.parent, digest + "-" + name)
        with self._lock:
            atomic_write(physical, data)
            with self._connect() as connection:
                connection.execute("""INSERT INTO artifacts VALUES (?,?,?,?,?,?)
                    ON CONFLICT(experiment_id,name) DO UPDATE SET encoding=excluded.encoding,
                    checksum=excluded.checksum,size_bytes=excluded.size_bytes,updated_at=excluded.updated_at""",
                    (experiment_id, name, encoding, digest, len(data), _now()))
        return physical

    def read_artifact(self, experiment_id, name):
        self.get_experiment(experiment_id)
        safe_id(name, "artifact name")
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM artifacts WHERE experiment_id=? AND name=?",
                                     (experiment_id, name)).fetchone()
        if row is None:
            raise KeyError(f"unknown artifact {name!r}")
        path = checked_path(self.experiment_path(experiment_id), "artifacts", row["checksum"] + "-" + name)
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != row["checksum"]:
            raise OSError(f"artifact checksum mismatch: {name}")
        if row["encoding"] == "bytes":
            return data
        text = data.decode("utf-8")
        return json.loads(text) if row["encoding"] == "json" else text

    @contextmanager
    def execution_lock(self, experiment_id):
        """A crash-released OS lock prevents concurrent resumes of one experiment."""
        self.get_experiment(experiment_id)
        path = checked_path(self.experiment_path(experiment_id), ".runner.lock")
        with file_lock(path, blocking=False, busy_message="this experiment already has an active coordinator"):
            yield

    def export_experiment(self, experiment_id, format="json"):
        if format not in {"json", "csv", "parquet"}:
            raise ValueError("export format must be json, csv or parquet")
        from .experiments.statistics import summarize_results, compare_runs
        experiment = self.get_experiment(experiment_id)
        runs = self.list_runs(experiment_id)
        cases = experiment["plan"].get("cases", [])
        package = {"schema_version": 1, "experiment": experiment, "runs": runs,
                   "summary": summarize_results(runs, cases=cases),
                   "comparisons": compare_runs(runs, cases=cases)}
        snapshot_hash = hashlib.sha256(json_bytes(package)).hexdigest()[:16]
        path = checked_path(self.experiment_path(experiment_id), "exports", f"{experiment_id}-{snapshot_hash}.{format}")
        if format == "json":
            return atomic_write(path, json_bytes(package))
        # Every row contains the complete spec and resolved run manifest. A companion
        # JSON also retains the full matrix, statuses, comparisons and uncertainty.
        rows = [{"experiment_id": experiment_id, "experiment_spec": experiment["spec"], **run} for run in runs]
        columns = sorted(set().union(*(row.keys() for row in rows))) if rows else ["experiment_id", "status"]
        if format == "csv":
            stream = io.StringIO(newline="")
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            for row in rows:
                writer.writerow({key: json_bytes(value).decode() if isinstance(value, (dict, list, tuple)) else value
                                 for key, value in row.items()})
            data = stream.getvalue().encode("utf-8")
        else:
            try:
                import pyarrow as pa
                import pyarrow.parquet as pq
            except ImportError as error:
                raise RuntimeError("Parquet export requires optional dependency pyarrow; install f1lab[data] or pyarrow") from error
            # Complex columns use canonical JSON so heterogeneous manifests remain
            # portable and no fields disappear through inferred Arrow struct types.
            portable = [{key: json_bytes(value).decode() if isinstance(value, (dict, list, tuple)) else value
                         for key, value in row.items()} for row in rows]
            if portable:
                # from_pylist infers fields only from its first mapping; build the
                # union explicitly so replay/error/traceback fields in later trials
                # cannot silently disappear from a Parquet export.
                table = pa.table({key: pa.array([row.get(key) for row in portable]) for key in columns})
            else:
                table = pa.table({"experiment_id": pa.array([], type=pa.string())})
            sink = pa.BufferOutputStream()
            pq.write_table(table, sink)
            data = sink.getvalue().to_pybytes()
        atomic_write(path.with_suffix(".manifest.json"), json_bytes(package))
        return atomic_write(path, data)


def export_experiment(store, experiment_id, format="json"):
    """Functional alias for callers that do not use the store method."""
    return store.export_experiment(experiment_id, format)


__all__ = ["ExperimentStore", "export_experiment"]

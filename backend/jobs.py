"""Bounded local jobs with cooperative cancellation and visible terminal states."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
import threading
import traceback
from uuid import uuid4


def utc_now():
    return datetime.now(timezone.utc).isoformat()


class JobManager:
    def __init__(self, max_jobs=2):
        self._executor = ThreadPoolExecutor(max_workers=max_jobs, thread_name_prefix="f1lab")
        self._lock = threading.RLock()
        self._jobs = {}
        self._cancel = {}
        self._closed = False

    def submit(self, kind, function, *, experiment_id=None, campaign_id=None):
        """function(progress_callback, cancel_check) returns a JSON-compatible result."""
        with self._lock:
            if self._closed:
                raise ValueError("job manager is shutting down")
            active = sum(j["status"] in ("queued", "running", "cancelling") for j in self._jobs.values())
            if active >= 8:
                raise ValueError("local queue is full (8 jobs); cancel or finish an existing job")
            job_id = uuid4().hex
            event = threading.Event()
            self._cancel[job_id] = event
            self._jobs[job_id] = {"id": job_id, "kind": kind, "status": "queued", "progress": {},
                                  "created_at": utc_now(), "started_at": None, "finished_at": None,
                                  "error": None, "result": None, "experiment_id": experiment_id,
                                  "campaign_id": campaign_id}
            self._executor.submit(self._execute, job_id, function)
            return job_id

    def _execute(self, job_id, function):
        event = self._cancel[job_id]
        with self._lock:
            if event.is_set():
                self._jobs[job_id].update(status="cancelled", finished_at=utc_now())
                return
            self._jobs[job_id].update(status="running", started_at=utc_now())

        def progress(value):
            with self._lock:
                self._jobs[job_id]["progress"] = deepcopy(value)

        try:
            result = function(progress, event.is_set)
            with self._lock:
                result_state = result.get("status") if isinstance(result, dict) else None
                state = ("cancelled" if event.is_set() or result_state == "cancelled" else
                         "failed" if result_state == "failed" else "completed")
                error = result.get("error") if state == "failed" and isinstance(result, dict) else None
                self._jobs[job_id].update(status=state, result=result, error=error, finished_at=utc_now())
        except Exception as error:
            with self._lock:
                self._jobs[job_id].update(status="cancelled" if event.is_set() else "failed",
                                           error=f"{type(error).__name__}: {error}", finished_at=utc_now())
            if not event.is_set():
                traceback.print_exc()

    def status(self, job_id, *, include_result=True):
        with self._lock:
            if job_id not in self._jobs:
                raise KeyError(job_id)
            value = deepcopy(self._jobs[job_id])
        if not include_result:
            value.pop("result", None)
        return value

    def list(self):
        with self._lock:
            return [self.status(key, include_result=False) for key in reversed(list(self._jobs))]

    def cancel(self, job_id):
        with self._lock:
            if job_id not in self._jobs:
                raise KeyError(job_id)
            if self._jobs[job_id]["status"] in ("queued", "running", "cancelling"):
                self._cancel[job_id].set()
                self._jobs[job_id]["status"] = "cancelling"
        return self.status(job_id, include_result=False)

    def shutdown(self):
        with self._lock:
            self._closed = True
            for event in self._cancel.values():
                event.set()
        self._executor.shutdown(wait=True, cancel_futures=False)

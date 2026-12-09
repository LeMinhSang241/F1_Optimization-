"""Persistent multistage study orchestration over real experiment process workers."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from ..config import configuration_hash
from ..experiments.runner import ExperimentRunner, _case_metadata
from ..experiments.statistics import summarize_results, compare_runs
from ..storage import ExperimentStore, atomic_write, checked_path, json_bytes, safe_id
from .planning import plan_campaign, shard_plan
from .sources import source_manifest

_FINAL = {"completed", "invalid", "dnf", "failed"}


def _now():
    return datetime.now(timezone.utc).isoformat()


def _directory(root, campaign_id):
    safe_id(campaign_id, "campaign_id")
    return checked_path(Path(root).expanduser().resolve(), "campaigns", campaign_id)


def load_campaign(root, campaign_id):
    path = checked_path(_directory(root, campaign_id), "campaign.json")
    if not path.is_file():
        raise KeyError(campaign_id)
    state = json.loads(path.read_text(encoding="utf-8"))
    report_path = checked_path(path.parent, "report.json")
    records = state.get("stages", {})
    state["stage_records"] = records
    if report_path.is_file():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        state.update(stages=report["stages"], runs=report["runs"], summary=report["summary"], comparisons=report["comparisons"])
    elif isinstance(records, dict):
        state["stages"] = [{"id": stage["id"], "name": stage["name"], "role": stage["role"], **records.get(stage["id"], {"status": "pending"})} for stage in state["plan"]["stages"]]
    return state


def list_campaigns(root):
    directory = Path(root).expanduser().resolve() / "campaigns"
    if not directory.exists():
        return []
    entries = []
    for path in sorted(directory.glob("*/campaign.json")):
        if path.is_symlink() or not path.resolve().is_relative_to(directory.resolve()):
            raise ValueError("Campaign history contains an unsafe path")
        record = json.loads(path.read_text(encoding="utf-8"))
        entries.append({key: record.get(key) for key in ("id", "campaign_id", "name", "status", "created_at", "updated_at", "progress", "budget", "summary", "error")})
    return sorted(entries, key=lambda row: (row.get("created_at", ""), row["id"]), reverse=True)


def _progress(plan, runs, active_stage=None, active=None, elapsed=0):
    counts = Counter(row.get("status") for row in runs.values())
    finished = sum(counts.get(status, 0) for status in _FINAL | {"cancelled", "interrupted"})
    return {"total": plan["total_runs"], "finished": finished, "completed": counts.get("completed", 0),
            "invalid": counts.get("invalid", 0), "dnf": counts.get("dnf", 0), "failed": counts.get("failed", 0),
            "cancelled": counts.get("cancelled", 0), "interrupted": counts.get("interrupted", 0),
            "running": (active or {}).get("running", 0),
            "pending": max(0, plan["total_runs"] - finished - (active or {}).get("running", 0)),
            "stage_id": active_stage, "total_stages": len(plan["stages"]),
            "wall_elapsed_s": elapsed, "wall_remaining_s": max(0., plan["max_wall_time_s"] - elapsed)}


def build_report(plan, runs, stage_records=None, *, status=None):
    """Recompute actual evidence using every planned case; missing stays missing."""
    by_id = {row["id"]: row for row in runs}
    rows = [by_id[case["id"]] for case in plan["cases"] if case["id"] in by_id]
    # All public/archive responses share the persisted JSON representation;
    # tuple/list differences must not masquerade as changed resumed evidence.
    rows = json.loads(json_bytes(rows))
    by_id = {row["id"]: row for row in rows}
    summary = summarize_results(rows, cases=plan["cases"])
    comparisons = compare_runs(rows, cases=plan["cases"])
    stages = []
    for stage in plan["stages"]:
        cases = stage["experiment_plan"]["cases"]
        stage_runs = [by_id[case["id"]] for case in cases if case["id"] in by_id]
        record = deepcopy((stage_records or {}).get(stage["id"], {}))
        stages.append({"id": stage["id"], "name": stage["name"], "role": stage["role"],
                       "status": record.get("status", "pending"), "experiment_id": record.get("experiment_id"),
                       "summary": summarize_results(stage_runs, cases=cases),
                       "comparisons": compare_runs(stage_runs, cases=cases)})
    return {"schema_version": 1, "id": plan["campaign_id"], "campaign_id": plan["campaign_id"],
            "name": plan["name"], "status": status or ("completed" if summary["complete"] else "incomplete"),
            "plan_hash": plan["plan_hash"], "source_fingerprint": plan["source_fingerprint"],
            "summary": summary, "comparisons": comparisons, "stages": stages, "runs": rows,
            "scientific_notes": ["No failed/missing trial is discarded from requested denominators.",
                                 "Raw race seconds are never pooled across scenario cohorts.",
                                 "Predeclared holdout evaluation is distinct from tuning; no automatic model selection is performed here.",
                                 "Estimated model/track physics and surrogate residuals are not real telemetry validation."]}


def _write_reports(directory, report):
    atomic_write(checked_path(directory, "report.json"), json_bytes(report))
    summary = report["summary"]
    text = [f"# {report['name']}", "", f"Status: {report['status']}",
            f"Requested: {summary['requested_count']}; executed: {summary['executed_count']}; successful: {summary['successful_count']}; unsuccessful: {summary['unsuccessful_count']}.", "",
            "| Stage | Role | Successful / requested | Complete |", "|---|---|---:|---|"]
    for stage in report["stages"]:
        counts = stage["summary"]
        text.append(f"| {stage['name']} | {stage['role']} | {counts['successful_count']} / {counts['requested_count']} | {counts['complete']} |")
    text.extend(["", "## Scientific limitations", *["- " + note for note in report["scientific_notes"]],
                 "", "All run rows, configuration/manifests, uncertainty and paired-test non-test reasons are in report.json."])
    atomic_write(checked_path(directory, "report.md"), "\n".join(text).encode("utf-8"))
    return {"json": str(directory / "report.json"), "markdown": str(directory / "report.md")}


def run_campaign(spec, root, progress_callback=None, cancel_check=None, *, campaign_id=None, workers=2):
    plan = plan_campaign(spec)
    if campaign_id is not None and campaign_id != plan["campaign_id"]:
        raise ValueError("Campaign id/spec/source changed; cannot resume into different evidence")
    return _execute_plan(plan, root, progress_callback, cancel_check, workers=workers)


def _execute_plan(plan, root, progress_callback=None, cancel_check=None, *, workers=2):
    if isinstance(workers, bool) or not isinstance(workers, int) or not 1 <= workers <= plan["budget"]["max_workers"]:
        raise ValueError("workers must be an integer within campaign budget.max_workers")
    directory = _directory(root, plan["campaign_id"])
    directory.mkdir(parents=True, exist_ok=True)
    store = ExperimentStore(directory / "store")
    state_path = checked_path(directory, "campaign.json")
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if state["plan"]["plan_hash"] != plan["plan_hash"] or state["plan"]["source_fingerprint"] != plan["source_fingerprint"]:
            raise ValueError("Persisted campaign plan/source differs; collect separately or create a new study")
    else:
        state = {"schema_version": 1, "id": plan["campaign_id"], "campaign_id": plan["campaign_id"], "name": plan["name"],
                 "created_at": _now(), "status": "queued", "plan": plan, "budget": plan["budget"],
                 "active_elapsed_s": 0., "stages": {}, "error": None}
    # Campaign-level flock prevents duplicate concurrent calls even before stage creation.
    import fcntl
    with checked_path(directory, ".campaign.lock").open("a+b") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Campaign already has an active coordinator") from error
        try:
            # Re-read after locking: another coordinator might have just exited.
            if state_path.exists():
                state = json.loads(state_path.read_text(encoding="utf-8"))
            return _execute_locked(plan, directory, store, state, state_path, workers, progress_callback, cancel_check)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def _execute_locked(plan, directory, store, state, state_path, workers, progress_callback, cancel_check):
    prior_elapsed = float(state.get("active_elapsed_s", 0.))
    started = time.monotonic()
    stage_records = state.get("stages", {})
    runs = {}
    for record in stage_records.values():
        if record.get("experiment_id"):
            for row in store.list_runs(record["experiment_id"]):
                if row.get("status") in _FINAL:
                    runs[row["id"]] = row
    stop_reason = None

    def elapsed():
        return prior_elapsed + time.monotonic() - started

    def cancelled():
        nonlocal stop_reason
        if elapsed() >= plan["max_wall_time_s"]:
            stop_reason = "wall_budget_exhausted"
            return True
        if cancel_check and cancel_check():
            stop_reason = "user_cancelled"
            return True
        return False

    def persist(stage_id=None, active=None, stage_index=None):
        state.update(status="running", updated_at=_now(), active_elapsed_s=elapsed(), stages=stage_records,
                     progress={**_progress(plan, runs, stage_id, active, elapsed()), "stage_index": stage_index})
        atomic_write(state_path, json_bytes(state))
        if progress_callback:
            progress_callback({"campaign_id": plan["campaign_id"], **state["progress"]})

    try:
        persist()
        for index, stage in enumerate(plan["stages"]):
            if cancelled():
                break
            missing = [case for case in stage["experiment_plan"]["cases"] if case["id"] not in runs]
            record = stage_records.setdefault(stage["id"], {"status": "queued"})
            if not missing:
                record["status"] = "completed"
                persist(stage["id"], stage_index=index)
                continue
            if record.get("experiment_id"):
                experiment = store.get_experiment(record["experiment_id"])
                execution_plan = experiment["plan"]
            else:
                execution_plan = {**deepcopy(stage["experiment_plan"]), "cases": missing, "total_runs": len(missing)}
                # Reusing the real coordinator on a persisted validated subset avoids
                # duplicating shared measurements across stages and compute shards.
                experiment_id = store.create_experiment(stage["spec"], execution_plan)
                record.update(experiment_id=experiment_id, status="running")
            persist(stage["id"], stage_index=index)
            def progress(value):
                for row in store.list_runs(record["experiment_id"]):
                    runs[row["id"]] = row
                persist(stage["id"], value, index)
            runner = ExperimentRunner(store, workers=workers)
            with store.execution_lock(record["experiment_id"]):
                outcome = runner._run_locked(stage["spec"], execution_plan, record["experiment_id"], progress, cancelled)
            record["status"] = outcome["status"]
            for row in outcome["runs"]:
                runs[row["id"]] = row
            if outcome["status"] == "failed":
                stop_reason = "stage_coordinator_failed"
                break
            persist(stage["id"], stage_index=index)
            if stop_reason:
                break
        # Make all unstarted/missing cases auditable in the report (the stage
        # experiment store still contains queued/cancelled rows as appropriate).
        if stop_reason:
            for case in plan["cases"]:
                if case["id"] not in runs:
                    runs[case["id"]] = {**_case_metadata(case), "status": "cancelled", "error": stop_reason}
        source_changed = source_manifest()["source_fingerprint"] != plan["source_fingerprint"]
        if source_changed:
            stop_reason = "campaign_source_changed"
            for run_id, row in list(runs.items()):
                if row.get("status") == "completed":
                    runs[run_id] = {**row, "status": "failed", "error": "Campaign source changed; excluded from inference"}
            for record in stage_records.values():
                if record.get("experiment_id"):
                    for row in store.list_runs(record["experiment_id"]):
                        if row["id"] in runs and row.get("status") == "completed":
                            store.save_run(record["experiment_id"], runs[row["id"]])
                    store.update_experiment(record["experiment_id"], status="failed", error="Campaign source changed; excluded from inference")
        status = "budget_exhausted" if stop_reason == "wall_budget_exhausted" else "cancelled" if stop_reason == "user_cancelled" else "failed" if stop_reason else "completed"
        report = build_report(plan, list(runs.values()), stage_records, status=status)
        artifacts = _write_reports(directory, report)
        state.update(status=status, updated_at=_now(), active_elapsed_s=elapsed(), stop_reason=stop_reason,
                     stages=stage_records, summary=report["summary"], comparisons=report["comparisons"], artifacts=artifacts,
                     progress=_progress(plan, runs, elapsed=elapsed()), error=stop_reason)
        atomic_write(state_path, json_bytes(state))
        if progress_callback:
            progress_callback({"campaign_id": plan["campaign_id"], "status": status, **state["progress"]})
        return {**state, "stages": report["stages"], "runs": report["runs"]}
    except BaseException as error:
        state.update(status="interrupted", updated_at=_now(), active_elapsed_s=elapsed(), stages=stage_records,
                     error=f"{type(error).__name__}: {error}", progress=_progress(plan, runs, elapsed=elapsed()))
        atomic_write(state_path, json_bytes(state))
        raise


def run_campaign_shard(plan, shards, index, root, *, workers=2, progress_callback=None, cancel_check=None):
    if source_manifest()["source_fingerprint"] != plan["source_fingerprint"]:
        raise ValueError("Prepared campaign source fingerprint differs before execution; no compute was started")
    assignments = shard_plan(plan, shards)
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < shards:
        raise ValueError("Shard index is outside the prepared partition")
    assignment = assignments["shards"][index]
    wanted = set(assignment["case_ids"])
    local_plan = deepcopy(plan)
    local_plan["cases"] = [case for case in plan["cases"] if case["id"] in wanted]
    local_plan["total_runs"] = len(wanted)
    local_plan["campaign_id"] = plan["campaign_id"] + f"-shard-{index:03d}-" + assignment["shard_hash"][:12]
    local_plan["id"] = local_plan["campaign_id"]
    local_plan["plan_hash"] = assignment["shard_hash"]
    # Divide the campaign's active-wall allowance over all shards. Parallelizing
    # does not multiply the declared aggregate compute allowance.
    local_plan["max_wall_time_s"] = plan["max_wall_time_s"] / shards
    local_plan["budget"]["max_wall_time_s"] = local_plan["max_wall_time_s"]
    for stage in local_plan["stages"]:
        stage["experiment_plan"]["cases"] = [case for case in stage["experiment_plan"]["cases"] if case["id"] in wanted]
        stage["case_ids"] = [case["id"] for case in stage["experiment_plan"]["cases"]]
        stage["experiment_plan"]["total_runs"] = len(stage["case_ids"])
    outcome = _execute_plan(local_plan, root, progress_callback, cancel_check, workers=workers)
    payload = {"schema_version": 1, "campaign_id": plan["campaign_id"], "plan_hash": plan["plan_hash"],
               "source_fingerprint": plan["source_fingerprint"], "shard_count": shards, "shard_index": index,
               "shard_hash": assignment["shard_hash"], "case_ids": assignment["case_ids"],
               "status": outcome["status"], "active_elapsed_s": outcome["active_elapsed_s"], "runs": outcome["runs"]}
    payload["payload_hash"] = configuration_hash(payload)
    path = checked_path(Path(root).resolve(), f"shard-{index:03d}-results.json")
    atomic_write(path, json_bytes(payload))
    return {**payload, "output_path": str(path)}

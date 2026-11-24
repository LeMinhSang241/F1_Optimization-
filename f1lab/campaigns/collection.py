"""Strict, idempotent collection of prepared compute partitions (no remote IO)."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path

from ..config import configuration_hash
from ..storage import atomic_write, checked_path, json_bytes
from .planning import plan_campaign, shard_plan
from .runner import build_report, _write_reports
from .sources import source_manifest


def verify_prepared_plan(plan, *, strict_source=True):
    if not isinstance(plan, dict) or not isinstance(plan.get("spec"), dict):
        raise ValueError("A prepared campaign plan object is required")
    if strict_source and source_manifest()["source_fingerprint"] != plan.get("source_fingerprint"):
        raise ValueError("Source fingerprint mismatch: prepare/run/collect must use the same audited source snapshot")
    rebuilt = plan_campaign(plan["spec"])
    # Runtime Python/dependency versions may legitimately differ across Kaggle and
    # local. Scientific cases + actual source/config/map snapshot must not differ.
    for key in ("plan_hash", "campaign_id", "source_fingerprint", "cases", "case_stages"):
        if rebuilt.get(key) != plan.get(key):
            raise ValueError(f"Prepared plan {key} mismatch against deterministic re-expansion")
    if len(rebuilt["stages"]) != len(plan.get("stages", [])):
        raise ValueError("Prepared stage count mismatch")
    for expected_stage, observed_stage in zip(rebuilt["stages"], plan["stages"]):
        for key in ("id", "name", "role", "case_ids", "execution_case_ids", "spec"):
            if configuration_hash({"value": expected_stage[key]}) != configuration_hash({"value": observed_stage.get(key)}):
                raise ValueError("Prepared stage configuration mismatch")
        for key in ("cases", "implementation_fingerprint", "model_snapshots", "map_provenance"):
            if configuration_hash({"value": expected_stage["experiment_plan"].get(key)}) != configuration_hash({"value": observed_stage.get("experiment_plan", {}).get(key)}):
                raise ValueError("Prepared stage numerical evidence mismatch")
    if "partition" in plan:
        expected = shard_plan(rebuilt, plan["partition"].get("shard_count"))
        if expected != plan["partition"]:
            raise ValueError("Prepared shard assignments differ from deterministic partition")
    return rebuilt


def collect_campaign_outputs(spec, outputs, path, *, strict_source=True):
    """Validate actual JSON shard files and publish complete planned denominators.

    ``spec`` may be the prepared plan (preferred, includes partition) or a native
    campaign spec. Unknown/mismatched/conflicting results abort without changing
    previously collected output. Missing partitions remain explicitly incomplete.
    """
    plan = deepcopy(spec) if isinstance(spec, dict) and "plan_hash" in spec else plan_campaign(spec)
    verified_plan = verify_prepared_plan(plan, strict_source=strict_source)
    if not isinstance(outputs, (list, tuple)) or not outputs:
        raise ValueError("outputs must be a nonempty list of local shard result JSON paths")
    destination = Path(path).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    state_path = checked_path(destination, "collection.json")
    import fcntl
    with checked_path(destination, ".collect.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        previous = json.loads(state_path.read_text()) if state_path.exists() else None
        if previous and previous["plan_hash"] != plan["plan_hash"]:
            raise ValueError("Collection output already belongs to a different campaign")
        accepted = dict(previous.get("accepted_shards", {})) if previous else {}
        all_runs = {row["id"]: row for row in previous.get("runs", [])} if previous else {}
        expected_cases = {case["id"]: case for case in plan["cases"]}
        expected_implementations = {case["id"]: stage["experiment_plan"]["implementation_fingerprint"]
                                    for stage in verified_plan["stages"] for case in stage["experiment_plan"]["cases"]}
        known_partition_count = plan.get("partition", {}).get("shard_count") or (previous.get("shard_count") if previous else None)
        for output in outputs:
            output = Path(output).expanduser().resolve()
            if not output.is_file() or output.stat().st_size > 500000000:
                raise ValueError("Shard output must be a regular JSON file under500MB")
            payload = json.loads(output.read_text(encoding="utf-8"))
            if payload.get("schema_version") != 1:
                raise ValueError("Unsupported shard output schema")
            if any(payload.get(key) != plan[key] for key in ("campaign_id", "plan_hash", "source_fingerprint")):
                raise ValueError("Shard campaign/plan/source identity mismatch")
            claimed = payload.get("payload_hash")
            if configuration_hash({key: value for key, value in payload.items() if key != "payload_hash"}) != claimed:
                raise ValueError("Shard payload checksum mismatch")
            count = payload.get("shard_count")
            partition = shard_plan(plan, count)
            if known_partition_count is not None and count != known_partition_count:
                raise ValueError("Cannot mix different shard counts/assignments in one collection")
            known_partition_count = count
            index = payload.get("shard_index")
            if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < count:
                raise ValueError("Unknown shard index")
            assignment = partition["shards"][index]
            if payload.get("shard_hash") != assignment["shard_hash"] or payload.get("case_ids") != assignment["case_ids"]:
                raise ValueError("Shard assignment/hash differs from prepared partition")
            key = str(index)
            updating = key in accepted
            if updating and accepted[key]["payload_hash"] == claimed:
                continue  # Identical ingestion is a no-op, never another sample.
            rows = payload.get("runs")
            if not isinstance(rows, list):
                raise ValueError("Shard output runs must be a list")
            ids = [row.get("id") for row in rows if isinstance(row, dict)]
            if len(ids) != len(rows) or len(ids) != len(set(ids)) or set(ids) - set(assignment["case_ids"]):
                raise ValueError("Shard contains duplicate, malformed or foreign case IDs")
            if payload.get("status") == "completed" and set(ids) != set(assignment["case_ids"]):
                raise ValueError("Completed shard omits assigned trials")
            for row in rows:
                case = expected_cases[row["id"]]
                manifest_case = row.get("manifest", {}).get("case")
                if manifest_case != case or row.get("config_hash") != configuration_hash(case):
                    raise ValueError("Run resolved case/config hash differs from prepared case")
                manifest = row.get("manifest", {})
                if row.get("status") == "completed":
                    expected_implementation = expected_implementations[row["id"]]
                    if manifest.get("implementation_fingerprint") != expected_implementation or manifest.get("implementation_fingerprint_after") != expected_implementation:
                        raise ValueError("Measured run numerical implementation differs from prepared source evidence")
                    configuration = manifest.get("configuration")
                    if not isinstance(configuration, dict) or manifest.get("configuration_hash") != configuration_hash(configuration):
                        raise ValueError("Measured evaluator configuration snapshot/hash mismatch")
                    from ..strategy.adapters import build_evaluator
                    expected_configuration = build_evaluator(case["scenario"], pace=case["pace"], racing_line=case["racing_line"]).snapshot()
                    if configuration_hash(configuration) != configuration_hash(expected_configuration):
                        raise ValueError("Measured evaluator configuration differs from prepared model/map/vehicle/pace/rules")
                    from ..config import resolve_model
                    expected_model = resolve_model(case["scenario"]).snapshot()
                    if configuration_hash(configuration.get("model", {})) != configuration_hash(expected_model):
                        raise ValueError("Measured model coefficients/provenance differ from prepared scenario")
                    if case["scenario"]["model_mode"] != "analytical":
                        from ..tracks.catalog import track_from_scenario
                        expected_track = track_from_scenario(case["scenario"])
                        if configuration.get("track", {}).get("provenance") != expected_track.provenance:
                            # Non-center routes legitimately add derived-line metadata;
                            # validate canonical source checksum rather than erase it.
                            observed = configuration.get("track", {}).get("provenance", {})
                            if observed.get("geometry_sha256") != expected_track.provenance.get("geometry_sha256"):
                                raise ValueError("Measured map provenance differs from prepared track")
                for metadata_key in ("solver", "pace", "racing_line", "optimizer_seed", "environment_seed", "cohort_id"):
                    if row.get(metadata_key) != case.get(metadata_key):
                        raise ValueError(f"Run {metadata_key} mismatch")
                if row.get("status") not in {"completed", "invalid", "dnf", "failed", "cancelled", "interrupted", "queued", "running"}:
                    raise ValueError("Unknown run status in shard")
                if row["id"] in all_runs and all_runs[row["id"]] != row:
                    old = all_runs[row["id"]]
                    if not updating or old.get("status") in {"completed", "invalid", "dnf", "failed"}:
                        raise ValueError("Conflicting duplicate terminal run across shard outputs")
                    if row.get("status") in {"queued", "running", "cancelled", "interrupted"} and old.get("status") != row.get("status"):
                        raise ValueError("Shard update is not monotonic completion of a resumable case")
                all_runs[row["id"]] = row
            if updating:
                previous_ids = {run_id for run_id in all_runs if run_id in assignment["case_ids"]}
                if previous_ids - set(ids):
                    raise ValueError("Updated shard omits previously collected trials")
            versions = list(accepted.get(key, {}).get("previous_payload_hashes", []))
            if updating:
                versions.append(accepted[key]["payload_hash"])
            accepted[key] = {"payload_hash": claimed, "shard_hash": assignment["shard_hash"],
                             "previous_payload_hashes": versions, "case_count": len(ids), "status": payload.get("status")}
        rows = [all_runs[case["id"]] for case in plan["cases"] if case["id"] in all_runs]
        complete_partitions = len(accepted) == known_partition_count and all(entry["status"] == "completed" for entry in accepted.values())
        report = build_report(plan, rows, status="completed" if complete_partitions else "incomplete")
        report["collection"] = {"expected_shards": known_partition_count, "received_shards": len(accepted),
                                "missing_shards": [index for index in range(known_partition_count) if str(index) not in accepted],
                                "idempotent": True, "source_verified": strict_source}
        artifacts = _write_reports(destination, report)
        state = {"schema_version": 1, "plan_hash": plan["plan_hash"], "campaign_id": plan["campaign_id"],
                 "source_fingerprint": plan["source_fingerprint"], "shard_count": known_partition_count,
                 "accepted_shards": accepted, "runs": rows, "summary": report["summary"], "artifacts": artifacts}
        atomic_write(state_path, json_bytes(state))
        return {**report, "artifacts": artifacts}

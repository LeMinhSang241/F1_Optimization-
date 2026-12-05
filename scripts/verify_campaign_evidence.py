"""Verify terminal campaign identity, case membership and per-run provenance.

Read-only: does not run solvers, alter source, repair rows or drop failed trials.
Usage: python scripts/verify_campaign_evidence.py CAMPAIGN_DIRECTORY --output JSON
"""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from f1lab.config import configuration_hash

TERMINAL = {"completed", "failed", "cancelled", "interrupted", "budget_exhausted", "incomplete"}


def verify(directory):
    directory = Path(directory).resolve()
    state_path, report_path = directory / "campaign.json", directory / "report.json"
    state = json.loads(state_path.read_text())
    if state.get("status") not in TERMINAL:
        raise ValueError("Campaign is not terminal; final verification refused")
    report = json.loads(report_path.read_text())
    plan = state["plan"]
    cases = {case["id"]: case for case in plan["cases"]}
    if len(cases) != len(plan["cases"]):
        raise ValueError("Duplicate planned case IDs")
    observed = report["runs"]
    ids = [row["id"] for row in observed]
    if len(ids) != len(set(ids)) or set(ids) - set(cases):
        raise ValueError("Duplicate/foreign measured case IDs")
    missing = sorted(set(cases) - set(ids))
    fingerprints = {case["id"]: stage["experiment_plan"]["implementation_fingerprint"]
                    for stage in plan["stages"] for case in stage["experiment_plan"]["cases"]}
    violations = []
    statuses = Counter(row["status"] for row in observed)
    code_revisions = Counter()
    for row in observed:
        run_id = row["id"]
        case = cases[run_id]
        manifest = row.get("manifest", {})
        code_revisions[str(manifest.get("code_revision"))] += 1
        if manifest.get("case") != case or row.get("config_hash") != configuration_hash(case):
            violations.append({"run_id": run_id, "reason": "case_identity_mismatch"})
        if row["status"] == "completed":
            if manifest.get("implementation_fingerprint") != fingerprints[run_id] or manifest.get("implementation_fingerprint_after") != fingerprints[run_id]:
                violations.append({"run_id": run_id, "reason": "numerical_source_mismatch"})
            if manifest.get("configuration_hash") != configuration_hash(manifest.get("configuration", {})):
                violations.append({"run_id": run_id, "reason": "evaluator_snapshot_hash_mismatch"})
            if row.get("violations"):
                violations.append({"run_id": run_id, "reason": "completed_with_violations"})
    stages = []
    by_id = {row["id"]: row for row in observed}
    for stage in plan["stages"]:
        planned = stage["case_ids"]
        measured = [by_id[run_id] for run_id in planned if run_id in by_id]
        stages.append({"id": stage["id"], "role": stage["role"], "requested": len(planned),
                       "observed": len(measured), "statuses": dict(Counter(row["status"] for row in measured))})
    if report.get("campaign_id") != state["campaign_id"] or report.get("source_fingerprint") != plan["source_fingerprint"] or report.get("plan_hash") != plan["plan_hash"]:
        violations.append({"reason": "campaign_report_identity_mismatch"})
    summary = report["summary"]
    successful = sum(row["status"] == "completed" and not row.get("violations") for row in observed)
    if summary["requested_count"] != len(cases) or summary["successful_count"] != successful or summary["missing_count"] != len(missing):
        violations.append({"reason": "summary_denominator_mismatch"})
    result = {"campaign_id": state["campaign_id"], "status": state["status"],
              "requested": len(cases), "observed": len(observed), "successful": successful,
              "statuses": dict(statuses), "missing_case_ids": missing, "integrity_violations": violations,
              "verified": not violations, "all_trials_successful": not violations and successful == len(cases),
              "source_fingerprint": plan["source_fingerprint"], "plan_hash": plan["plan_hash"],
              "recorded_code_revisions": dict(code_revisions), "stages": stages,
              "inputs": [{"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                         for path in (state_path, report_path)],
              "scope": "Declared source/config consistency, not cryptographic attestation or external model validity"}
    if violations:
        raise ValueError(f"Campaign integrity violations: {len(violations)}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = verify(args.campaign)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
        print(json.dumps({key: result[key] for key in ("campaign_id", "verified", "requested", "observed", "successful")}))
    except (ValueError, KeyError, OSError) as error:
        parser.exit(2, f"error: {error}\n")


if __name__ == "__main__":
    main()

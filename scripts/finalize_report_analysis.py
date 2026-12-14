"""Verify terminal mass campaigns and build report-facing analysis before packaging.

No numerical source changes, simulations, polling or manuscript rewriting.
Produces a final-state ledger only after both source-consistent studies terminate.
"""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from verify_campaign_evidence import verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study-root", type=Path, default=ROOT / "output/mass_simulation/2026-12-04")
    parser.add_argument("--review-dir", type=Path, default=ROOT / "output/report_review/2026-12-04")
    parser.add_argument("--campaign-ids", nargs="+", default=None)
    parser.add_argument("--discover", action="store_true", help="Discover all campaign-* folders under study-root/campaigns")
    parser.add_argument("--timestep-audit", type=Path, default=None)
    parser.add_argument("--tyre-oos-summary", type=Path, default=None)
    parser.add_argument("--original-report", type=Path, default=None)
    args = parser.parse_args()
    root, review = args.study_root.resolve(), args.review_dir.resolve()
    if args.campaign_ids is not None:
        ids = list(args.campaign_ids)
    elif args.discover:
        campaigns_dir = root / "campaigns"
        ids = sorted(p.name for p in campaigns_dir.iterdir() if p.is_dir() and p.name.startswith("campaign-"))
        if not ids:
            parser.error(f"No campaign-* directories found under {campaigns_dir}")
    else:
        ids = ["campaign-3ae9c08dd48a536ffdedf3fb", "campaign-940778c81bae4f7dc552df0f"]
    verified = [verify(root / "campaigns" / campaign_id) for campaign_id in ids]
    if len({row["source_fingerprint"] for row in verified}) != 1:
        parser.error("The selected studies used different frozen sources; analyze separately")
    report_paths = [root / "campaigns" / campaign_id / "report.json" for campaign_id in ids]
    destination = review / "final_analysis"
    subprocess.run([sys.executable, "-B", str(ROOT / "scripts/analyze_mass_results.py"),
                    *map(str, report_paths), "--output", str(destination)], check=True)
    plot_cmd = [sys.executable, "-B", str(ROOT / "scripts/plot_mass_report.py"),
                str(destination), "--output", str(review / "final_primary_figures")]
    audit_path = args.timestep_audit.resolve() if args.timestep_audit is not None else (review / "timestep-audit.json")
    if args.timestep_audit is not None and not audit_path.is_file():
        parser.error(f"Timestep audit file not found: {audit_path}")
    if args.timestep_audit is not None:
        plot_cmd.extend(["--timestep-audit", str(audit_path)])
    subprocess.run(plot_cmd, check=True)
    for row in verified:
        path = review / "verification" / (row["campaign_id"] + "-integrity.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(row, indent=2, ensure_ascii=False))
    original = args.original_report.resolve() if args.original_report is not None else Path("/home/hexx/Bản tải về/DS106_F1.zip")
    tyre_oos = args.tyre_oos_summary.resolve() if args.tyre_oos_summary is not None else None
    ledger = {"scope": "Final terminal campaign evidence, not proof of real-world calibration",
              "requested_total": sum(row["requested"] for row in verified),
              "successful_total": sum(row["successful"] for row in verified),
              "all_trials_successful": all(row["all_trials_successful"] for row in verified),
              "campaigns": verified, "analysis_dir": str(destination),
              "figures_dir": str(review / "final_primary_figures"),
              "original_report_sha256": hashlib.sha256(original.read_bytes()).hexdigest() if original.is_file() else None,
              "timestep_audit": str(audit_path),
              "timestep_audit_sha256": hashlib.sha256(audit_path.read_bytes()).hexdigest() if audit_path.is_file() else None,
              "tyre_oos_summary": str(tyre_oos) if tyre_oos is not None else None,
              "tyre_oos_summary_sha256": hashlib.sha256(tyre_oos.read_bytes()).hexdigest() if (tyre_oos is not None and tyre_oos.is_file()) else None,
              "limitations": ["No pooled cross-map winner", "No real-data calibration claim",
                              "Timestep audit is a selected-cell diagnostic, not a universal bound"]}
    path = review / "FINAL_EVIDENCE_LEDGER.json"
    path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2, allow_nan=False))
    print(path)


if __name__ == "__main__":
    main()

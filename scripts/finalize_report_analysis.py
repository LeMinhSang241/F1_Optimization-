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
    args = parser.parse_args()
    root, review = args.study_root.resolve(), args.review_dir.resolve()
    ids = ["campaign-3ae9c08dd48a536ffdedf3fb", "campaign-940778c81bae4f7dc552df0f"]
    verified = [verify(root / "campaigns" / campaign_id) for campaign_id in ids]
    if len({row["source_fingerprint"] for row in verified}) != 1:
        parser.error("The two studies used different frozen sources; analyze separately")
    report_paths = [root / "campaigns" / campaign_id / "report.json" for campaign_id in ids]
    destination = review / "final_analysis"
    subprocess.run([sys.executable, "-B", str(ROOT / "scripts/analyze_mass_results.py"),
                    *map(str, report_paths), "--output", str(destination)], check=True)
    subprocess.run([sys.executable, "-B", str(ROOT / "scripts/plot_mass_report.py"),
                    str(destination), "--output", str(review / "final_primary_figures")], check=True)
    for row in verified:
        path = review / "verification" / (row["campaign_id"] + "-integrity.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(row, indent=2, ensure_ascii=False))
    original = Path("/home/hexx/Bản tải về/DS106_F1.zip")
    ledger = {"scope": "Final terminal campaign evidence, not proof of real-world calibration",
              "requested_total": sum(row["requested"] for row in verified),
              "successful_total": sum(row["successful"] for row in verified),
              "all_trials_successful": all(row["all_trials_successful"] for row in verified),
              "campaigns": verified, "analysis_dir": str(destination),
              "figures_dir": str(review / "final_primary_figures"),
              "original_report_sha256": hashlib.sha256(original.read_bytes()).hexdigest() if original.is_file() else None,
              "timestep_audit": str(review / "timestep-audit.json"),
              "limitations": ["No pooled cross-map winner", "No real-data calibration claim",
                              "Timestep audit is a selected-cell diagnostic, not a universal bound"]}
    path = review / "FINAL_EVIDENCE_LEDGER.json"
    path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2, allow_nan=False))
    print(path)


if __name__ == "__main__":
    main()

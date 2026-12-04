"""One-shot mass-study progress snapshot; no polling loop or source mutation."""

import argparse
import json
from pathlib import Path
import sqlite3
from collections import Counter


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path, nargs="?", default=Path("output/mass_simulation/2026-12-04"))
    args = parser.parse_args()
    values = []
    for path in sorted((args.root / "campaigns").glob("*/campaign.json")):
        state = json.loads(path.read_text())
        stages = state.get("stage_records", state.get("stages", {}))
        database = path.parent / "store/experiments.sqlite3"
        status = Counter()
        if database.is_file():
            connection = sqlite3.connect(f"file:{database.resolve()}?mode=ro", uri=True)
            try:
                status.update(dict(connection.execute("SELECT status, COUNT(*) FROM runs GROUP BY status").fetchall()))
            finally:
                connection.close()
        values.append({"campaign_id": state["id"], "name": state["name"], "status": state["status"],
                       "progress": state.get("progress"), "persisted_statuses": dict(status),
                       "stage_records": stages, "source_fingerprint": state["plan"]["source_fingerprint"]})
    print(json.dumps(values, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

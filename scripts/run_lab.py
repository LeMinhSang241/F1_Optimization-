#!/usr/bin/env python3
"""One same-origin local server for the lab (not the DSH GUI)."""

import argparse
import importlib.util
import os
from pathlib import Path
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description="Build and start the local F1 Optimization Lab")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--build", action="store_true", help="rebuild the React production assets")
    parser.add_argument("--output", type=Path, default=ROOT / "output" / "lab")
    parser.add_argument("--reload", action="store_true", help="API development reload (not for active batch jobs)")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("port must be 1024..65535")
    if not importlib.util.find_spec("fastapi") or not importlib.util.find_spec("uvicorn"):
        parser.error("Install web extras first: uv pip install --python .venv/bin/python -e '.[web,plots,data]'")
    frontend = ROOT / "frontend"
    if args.build or not (frontend / "dist" / "index.html").is_file():
        if not (frontend / "node_modules").is_dir():
            subprocess.run(["npm", "ci"], cwd=frontend, check=True)
        subprocess.run(["npm", "run", "build"], cwd=frontend, check=True)
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", args.port))
        except OSError:
            parser.error(f"127.0.0.1:{args.port} is already in use; choose --port explicitly")
    # One BLAS thread per bounded experiment worker avoids nested oversubscription.
    for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"
    os.environ["F1LAB_OUTPUT"] = str(args.output.resolve())
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "output" / ".matplotlib"))
    sys.path.insert(0, str(ROOT))
    import uvicorn
    print(f"F1 Optimization Lab: http://127.0.0.1:{args.port}", flush=True)
    print("Trusted local code/data only. Ctrl+C stops jobs cooperatively; persisted batches can resume.", flush=True)
    uvicorn.run("backend.main:app", host="127.0.0.1", port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()

"""Prepare a self-contained Kaggle CPU notebook kit; never authenticate/submit."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

from ..storage import atomic_write, json_bytes
from .planning import plan_campaign, shard_plan
from .sources import source_root, safe_archive_name


def _entry(archive, name, data):
    safe_archive_name(name)
    info = zipfile.ZipInfo(name, date_time=(2024, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    archive.writestr(info, data)


def export_kaggle_bundle(spec, path, shards=1, *, kernel_id="YOUR_USERNAME/f1lab-campaign"):
    """Create a deterministic ZIP of source, paired shard plans and notebook.

    No credential fields are accepted, no environment variables are copied, and
    no Kaggle SDK, HTTP request, authentication or remote launch occurs here.
    """
    if not isinstance(kernel_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}/[a-z0-9][a-z0-9-]{1,99}", kernel_id):
        raise ValueError("kernel_id must be username/lowercase-notebook-slug (metadata only)")
    plan = plan_campaign(spec)
    partition = shard_plan(plan, shards)
    root = source_root()
    source_stream = io.BytesIO()
    with zipfile.ZipFile(source_stream, "w") as archive:
        for name, checksum in plan["source_manifest"]["files"].items():
            resolved = root / name
            if resolved.is_symlink() or not resolved.resolve().is_relative_to(root):
                raise ValueError("Source path changed to an unsafe path during packaging")
            data = resolved.read_bytes()
            if hashlib.sha256(data).hexdigest() != checksum:
                raise ValueError("Source changed while bundle was being prepared; retry after edits stop")
            _entry(archive, name, data)
    source_zip = source_stream.getvalue()
    plan["bundle_source_archive_sha256"] = hashlib.sha256(source_zip).hexdigest()
    plan["partition"] = partition
    metadata = {"id": kernel_id, "title": "F1 Optimization Lab bounded CPU campaign",
                "code_file": "campaign.ipynb", "language": "python", "kernel_type": "notebook",
                "is_private": True, "enable_gpu": False, "enable_tpu": False, "enable_internet": False,
                "dataset_sources": [], "competition_sources": [], "kernel_sources": []}
    notebook = {"nbformat": 4, "nbformat_minor": 5, "metadata": {"kernelspec": {"display_name": "Python3", "language": "python", "name": "python3"},
                 "language_info": {"name": "python"}, "f1lab": {"plan_hash": plan["plan_hash"], "cpu_only": True}},
                "cells": [
                    {"cell_type": "markdown", "metadata": {}, "source": [
                        "# Bounded F1 study — CPU only\n", "This notebook does not submit jobs, authenticate, rotate accounts or bypass quotas.\n",
                        "Attach the unpacked kit as a private dataset (respect licenses), choose SHARD_INDEX, and run under your own permitted resources.\n",
                        "Internet is off; numpy/scipy must already exist or attach trusted dependency wheels. GPU/TPU is unused.\n",
                        "Source checksums are verified before extraction. Results preserve failed/missing denominators.\n"]},
                    {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": [
                        "from pathlib import Path\n", "import json, os, subprocess, sys\n",
                        "SHARD_INDEX = 0  # choose 0.." + str(shards - 1) + "; one permitted independent partition\n",
                        "WORKERS = " + str(min(2, plan["budget"]["max_workers"])) + "\n",
                        "candidates = sorted(Path('/kaggle/input').glob('**/campaign-plan.json')) if Path('/kaggle/input').exists() else [Path('campaign-plan.json')]\n",
                        "if len(candidates) != 1: raise ValueError('Attach exactly one prepared campaign kit or set KIT explicitly')\n",
                        "KIT = candidates[0].parent\n", "OUT = Path('/kaggle/working/f1lab-results') if Path('/kaggle/working').exists() else Path('f1lab-results')\n",
                        "OUT.mkdir(parents=True, exist_ok=True)\n",
                        "env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', PYTHONDONTWRITEBYTECODE='1')\n",
                        "subprocess.run([sys.executable, str(KIT/'run_campaign.py'), '--plan', str(KIT/'campaign-plan.json'), '--shard-index', str(SHARD_INDEX), '--workers', str(WORKERS), '--output', str(OUT)], check=True, env=env)\n"]},
                    {"cell_type": "markdown", "metadata": {}, "source": [
                        "Download `f1lab-results/shard-XXX-results.json` from notebook output. Collect all expected shards with the local CLI; repeat collection is idempotent.\n",
                        "A wall-budget stop is incomplete evidence, not success; resume does not reset consumed active time. No automatic holdout tuning or physical-validation claim is made.\n"]}]}
    script = '''"""Checksum-first portable campaign launcher. No remote operations."""
from pathlib import Path, PurePosixPath
import argparse, hashlib, json, os, stat, sys, tempfile, zipfile

parser=argparse.ArgumentParser()
parser.add_argument('--plan',type=Path,required=True)
parser.add_argument('--shard-index',type=int,default=0)
parser.add_argument('--workers',type=int,default=2)
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args()
plan=json.loads(args.plan.read_text())
archive=args.plan.parent/'source.zip'
if hashlib.sha256(archive.read_bytes()).hexdigest()!=plan['bundle_source_archive_sha256']:
    raise ValueError('Source archive checksum mismatch')
args.output.mkdir(parents=True,exist_ok=True)
source=Path(tempfile.mkdtemp(prefix='verified-source-',dir=args.output)).resolve()
expected=plan['source_manifest']['files']
with zipfile.ZipFile(archive) as z:
    if len(z.infolist())!=len(expected) or set(z.namelist())!=set(expected):
        raise ValueError('Source archive entries differ from prepared manifest')
    for info in z.infolist():
        name=PurePosixPath(info.filename)
        mode=info.external_attr>>16
        if name.is_absolute() or '..' in name.parts or '\\\\' in info.filename or stat.S_ISLNK(mode):
            raise ValueError('Unsafe source archive entry')
        data=z.read(info)
        if hashlib.sha256(data).hexdigest()!=expected[info.filename]:
            raise ValueError('Source file checksum mismatch: '+info.filename)
        target=(source/info.filename).resolve()
        if not target.is_relative_to(source): raise ValueError('Source extraction escapes root')
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(data)
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'
sys.path.insert(0,str(source))
try:
    import numpy, scipy
except ImportError as error:
    raise RuntimeError('numpy/scipy required; use preinstalled Kaggle CPU runtime or attach audited wheels offline') from error
from f1lab.campaigns import verify_prepared_plan, run_campaign_shard
if __name__=='__main__':
    verify_prepared_plan(plan)
    result=run_campaign_shard(plan,plan['partition']['shard_count'],args.shard_index,args.output,workers=args.workers)
    print(json.dumps({key:result[key] for key in ('campaign_id','status','shard_index','output_path')}))
'''
    # Spawn imports the launcher as __mp_main__. Import-safe script definitions
    # must never parse arguments, extract files or write source in child imports.
    header, body = script.split("parser=argparse.ArgumentParser()", 1)
    body = "parser=argparse.ArgumentParser()" + body
    body = body.replace("if __name__=='__main__':\n    verify_prepared_plan(plan)\n    result=run_campaign_shard(plan,plan['partition']['shard_count'],args.shard_index,args.output,workers=args.workers)\n    print(json.dumps({key:result[key] for key in ('campaign_id','status','shard_index','output_path')}))", "verify_prepared_plan(plan)\nresult=run_campaign_shard(plan,plan['partition']['shard_count'],args.shard_index,args.output,workers=args.workers)\nprint(json.dumps({key:result[key] for key in ('campaign_id','status','shard_index','output_path')}))")
    script = header + "def main():\n" + "\n".join("    " + line if line else "" for line in body.splitlines()) + "\n\nif __name__ == '__main__':\n    main()\n"
    readme = f"""F1 Optimization Lab prepared campaign kit

Campaign {plan['campaign_id']}; plan SHA256 {plan['plan_hash']}
CPU only. {plan['total_runs']} unique cases; {shards} paired-block partitions.
Budget {plan['max_wall_time_s']} aggregate active seconds, divided equally across {shards} shards; aggregate potential CPU allocation is explicit in shard-plan.json. No guarantee every case will complete.

1. Unzip this kit locally. It contains no credentials or account configuration.
2. Attach the kit files as a private Kaggle input dataset; follow platform policies and third-party notices.
3. Import campaign.ipynb, select SHARD_INDEX for the permitted partition and CPU workers, keep GPU/TPU off.
4. Internet is disabled. numpy/scipy are normally preinstalled; otherwise attach compatible trusted wheels offline. requirements-lab.lock documents the local environment, not a portable guarantee for Kaggle's Python version.
5. Execute the notebook manually. No authentication, submission or account rotation is automated.
6. Download each shard-XXX-results.json. Keep its hashes/manifests unmodified. Collect locally using:
   python -m f1lab.campaigns collect --plan campaign-plan.json --output collected shard-*-results.json

Fresh external credentials, if ever needed for your own platform actions, must be configured outside this app/chat/source tree. Never embed secrets in notebook cells, metadata, configs or outputs. Respect all resource quotas; shards are compute partitions, not instructions to evade limits.
"""
    outer = io.BytesIO()
    with zipfile.ZipFile(outer, "w") as archive:
        _entry(archive, "source.zip", source_zip)
        _entry(archive, "campaign-plan.json", json_bytes(plan))
        _entry(archive, "shard-plan.json", json_bytes(partition))
        _entry(archive, "campaign.ipynb", json_bytes(notebook))
        _entry(archive, "kernel-metadata.json", json_bytes(metadata))
        _entry(archive, "run_campaign.py", script.encode())
        _entry(archive, "README.txt", readme.encode())
    return atomic_write(Path(path).expanduser().resolve(), outer.getvalue())

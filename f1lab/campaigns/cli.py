"""Standalone campaign CLI, including strict local output collection."""
import argparse
import json
from pathlib import Path

from . import (plan_campaign, run_campaign, export_kaggle_bundle, collect_campaign_outputs,
               run_campaign_shard, verify_prepared_plan)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Bounded F1 campaign and offline Kaggle kit (never submits)")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("preview", "run", "bundle"):
        command = commands.add_parser(name)
        command.add_argument("--spec", type=Path)
        command.add_argument("--preset", choices=("smoke", "research", "extended"), default="smoke")
        if name != "preview":
            command.add_argument("--output", type=Path, required=True)
        if name == "run":
            command.add_argument("--workers", type=int, default=2)
        if name == "bundle":
            command.add_argument("--shards", type=int, default=1)
    collect = commands.add_parser("collect")
    collect.add_argument("--plan", type=Path, required=True)
    collect.add_argument("--output", type=Path, required=True)
    collect.add_argument("outputs", nargs="+", type=Path)
    shard = commands.add_parser("shard")
    shard.add_argument("--plan", type=Path, required=True)
    shard.add_argument("--output", type=Path, required=True)
    shard.add_argument("--shard-index", type=int, default=0)
    shard.add_argument("--workers", type=int, default=2)
    args = parser.parse_args(argv)
    try:
        if args.command in {"collect", "shard"}:
            plan = json.loads(args.plan.read_text())
            verify_prepared_plan(plan)
            if args.command == "collect":
                result = collect_campaign_outputs(plan, args.outputs, args.output)
                print(json.dumps({"campaign_id": result["campaign_id"], "status": result["status"], "summary": result["summary"], "artifacts": result["artifacts"]}, allow_nan=False))
            else:
                result = run_campaign_shard(plan, plan["partition"]["shard_count"], args.shard_index, args.output, workers=args.workers)
                print(json.dumps({key: result[key] for key in ("campaign_id", "status", "shard_index", "output_path")}))
        else:
            spec = json.loads(args.spec.read_text()) if args.spec else {"preset": args.preset}
            if args.command == "preview":
                plan = plan_campaign(spec)
                public = {key: value for key, value in plan.items() if key not in {"cases", "source_manifest", "spec", "case_stages"}}
                public["stages"] = [{key: value for key, value in stage.items() if key not in {"case_ids", "execution_case_ids", "experiment_plan", "spec"}} for stage in plan["stages"]]
                print(json.dumps(public, allow_nan=False, indent=2))
            elif args.command == "bundle":
                print(export_kaggle_bundle(spec, args.output, args.shards))
            else:
                result = run_campaign(spec, args.output, workers=args.workers)
                print(json.dumps({key: result[key] for key in ("campaign_id", "status", "summary", "artifacts")}, allow_nan=False))
    except (ValueError, OSError, KeyError) as error:
        parser.exit(2, f"error: {error}\n")


if __name__ == "__main__":
    main()

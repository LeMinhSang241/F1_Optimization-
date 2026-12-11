"""Headless numerical experiments, physical races and persisted local lab jobs."""

import argparse
import json
from pathlib import Path

from .config import list_model_profiles, load_model_artifact, load_model_profile
from .models.tyre import AnalyticalTyreModel
from .schemas import RuleConfig
from .strategy.dp import AnalyticalDPSolver
from .strategy.evaluators import AnalyticalEvaluator


def main(argv=None):
    parser = argparse.ArgumentParser(description="F1 Optimization Lab — reproducible strategy and physical simulation")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("profiles", help="list explicit nominal/artifact model profiles")
    commands.add_parser("tracks", help="list cached, offline-capable circuit geometry")
    batch = commands.add_parser("experiment", help="preview/run/resume a persisted matrix JSON")
    batch.add_argument("spec", type=Path)
    batch.add_argument("--preview", action="store_true")
    batch.add_argument("--workers", type=int, default=2)
    batch.add_argument("--resume", help="existing experiment ID")
    batch.add_argument("--store", type=Path, default=Path("output/lab"))
    batch.add_argument("--output", type=Path)
    race = commands.add_parser("race", help="run a Ghost/Arena JSON setup and record physical telemetry")
    race.add_argument("setup", type=Path)
    race.add_argument("--output", type=Path, required=True)
    export = commands.add_parser("export", help="export a persisted experiment")
    export.add_argument("experiment_id")
    export.add_argument("--store", type=Path, default=Path("output/lab"))
    export.add_argument("--format", choices=("csv", "json", "parquet"), default="csv")
    campaign = commands.add_parser("campaign", help="preview/run a bounded complete study or prepare Kaggle bundle")
    campaign.add_argument("--preset", choices=("smoke", "research", "extended"), default="smoke")
    campaign.add_argument("--spec", type=Path)
    campaign.add_argument("--preview", action="store_true")
    campaign.add_argument("--workers", type=int, default=2)
    campaign.add_argument("--store", type=Path, default=Path("output/lab"))
    campaign.add_argument("--resume", help="campaign ID; matching configuration/source required")
    campaign.add_argument("--kaggle-bundle", type=Path, help="prepare zip only; never submits remotely")
    campaign.add_argument("--shards", type=int, default=1)
    campaign.add_argument("--output", type=Path)
    for name in ("solve", "benchmark"):
        command = commands.add_parser(name)
        command.add_argument("--profile", choices=list_model_profiles(), default="legacy_monza")
        command.add_argument("--temperature", type=float)
        command.add_argument("--laps", type=int)
        command.add_argument("--pit-loss", type=float)
        command.add_argument("--min-stint", type=int, default=4)
        command.add_argument("--min-stops", type=int, default=1)
        command.add_argument("--max-stops", type=int, default=3)
        command.add_argument("--cliff", choices=("hard", "soft"), default="soft")
        command.add_argument("--no-same-compound", action="store_true")
        command.add_argument("--output", type=Path)
        command.add_argument("--population", type=int, default=60)
        command.add_argument("--generations", type=int, default=50)
    solve = commands.choices["solve"]
    solve.add_argument("--solver", choices=("dp", "daga", "daga_v2", "sga", "beam", "greedy"), default="dp")
    solve.add_argument("--seed", type=int, default=42)
    solve.add_argument("--artifact", type=Path, help="custom fitted artifact, overrides --profile")
    solve.add_argument("--reference-temperature", type=float)
    solve.add_argument("--detailed", action="store_true")
    commands.choices["benchmark"].add_argument("--seeds", type=int, default=5)
    args = parser.parse_args(argv)
    try:
        if args.command == "profiles":
            result = [load_model_profile(name).snapshot() for name in list_model_profiles()]
        elif args.command == "tracks":
            from .tracks.catalog import TrackCatalog
            result = TrackCatalog().list_tracks()
        elif args.command == "export":
            from .storage import ExperimentStore
            print(ExperimentStore(args.store).export_experiment(args.experiment_id, args.format))
            return
        elif args.command == "experiment":
            from .experiments.runner import ExperimentRunner, expand_experiment
            from .storage import ExperimentStore
            spec = json.loads(args.spec.read_text(encoding="utf-8"))
            if args.preview:
                plan = expand_experiment(spec)
                result = {**{k: v for k, v in plan.items() if k != "cases"}, "preview": plan["cases"][:8]}
            else:
                result = ExperimentRunner(ExperimentStore(args.store), workers=args.workers).run(
                    spec, experiment_id=args.resume)
        elif args.command == "campaign":
            from .campaigns import plan_campaign, run_campaign, export_kaggle_bundle
            spec = json.loads(args.spec.read_text(encoding="utf-8")) if args.spec else {"preset": args.preset}
            if args.kaggle_bundle:
                path = export_kaggle_bundle(spec, args.kaggle_bundle, shards=args.shards)
                result = {"bundle": str(path), "submitted": False, "shards": args.shards,
                          "note": "No remote jobs were submitted; review quota and use new private credentials outside source/chat."}
            elif args.preview:
                result = plan_campaign(spec)
            else:
                result = run_campaign(spec, args.store, campaign_id=args.resume, workers=args.workers)
        elif args.command == "race":
            from .simulation.engine import RaceEngine
            from .strategy.adapters import optimize_strategy
            setup = json.loads(args.setup.read_text(encoding="utf-8"))
            scenario, cars = setup["scenario"], setup["cars"]
            for car in cars:
                if not car.get("strategy"):
                    car["strategy"] = optimize_strategy(
                        scenario, solver=car.get("solver", "daga"), pace=car.get("pace", "balanced"),
                        racing_line=car.get("racing_line", "center"), optimizer_seed=car.get("optimizer_seed", 42),
                        optimizer=car.get("optimizer", setup.get("optimizer")))['strategy']
            result = RaceEngine(scenario).run(cars)
        else:
            rules = RuleConfig(min_stops=args.min_stops, max_stops=args.max_stops,
                               min_stint_length=args.min_stint, cliff_mode=args.cliff,
                               allow_same_compound=not args.no_same_compound)
            if args.command == "benchmark":
                from thanh_vien_1_algorithm_ga.src.benchmark.run_comparison import run_full_benchmark
                result = run_full_benchmark(profile_id=args.profile, num_seeds=args.seeds,
                                             pop_size=args.population, generations=args.generations,
                                             t_track=args.temperature, pit_loss=args.pit_loss,
                                             total_laps=args.laps, rules=rules)
            else:
                profile = (load_model_artifact(args.artifact, t_ref=args.reference_temperature)
                           if args.artifact else load_model_profile(args.profile))
                model = AnalyticalTyreModel(profile, t_track=args.temperature)
                evaluator = AnalyticalEvaluator(total_laps=args.laps, pit_loss=args.pit_loss,
                                                tyre_model=model, rules=rules)
                optimizer_details = None
                if args.solver == "dp":
                    _, strategy = AnalyticalDPSolver(evaluator).solve()
                else:
                    from thanh_vien_1_algorithm_ga.src.benchmark.run_comparison import StandardGAOptimizer, greedy_strategy
                    from thanh_vien_1_algorithm_ga.src.ga_strategy.optimizer import AdaptiveGAOptimizer
                    if args.solver == "greedy":
                        strategy = greedy_strategy(evaluator)
                    else:
                        if args.solver == "beam":
                            from .strategy.beam_search import SurrogateBeamSearch
                            optimizer = SurrogateBeamSearch(evaluator)
                        elif args.solver == "daga_v2":
                            optimizer = AdaptiveGAOptimizer(evaluator, pop_size=args.population,
                                                            generations=args.generations, variant="v2")
                        else:
                            cls = AdaptiveGAOptimizer if args.solver == "daga" else StandardGAOptimizer
                            optimizer = cls(evaluator, pop_size=args.population, generations=args.generations)
                        strategy = optimizer.optimize(seed=args.seed)[0]
                        optimizer_details = optimizer.best_details
                score, details = evaluator.evaluate_strategy(strategy, detailed=args.detailed)
                result = {"solver": args.solver, "strategy": strategy, "score": score, "details": details,
                          "configuration": evaluator.snapshot(), "configuration_hash": evaluator.configuration_hash,
                          "optimizer_details": optimizer_details,
                          "reference_type": "exact_analytical" if args.solver == "dp" else None}
        encoded = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        if getattr(args, "output", None):
            path = args.output.resolve()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(encoded + "\n", encoding="utf-8")
            print(f"Saved {path}")
        else:
            print(encoded)
    except (ValueError, OSError, KeyError, ImportError) as error:
        parser.exit(2, f"error: {error}\n")


if __name__ == "__main__":
    main()
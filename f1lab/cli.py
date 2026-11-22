"""Headless analytical experiments; later lab phases build on these contracts."""

import argparse
import json
from pathlib import Path

from .config import list_model_profiles, load_model_artifact, load_model_profile
from .models.tyre import AnalyticalTyreModel
from .schemas import RuleConfig
from .strategy.dp import AnalyticalDPSolver
from .strategy.evaluators import AnalyticalEvaluator


def main(argv=None):
    parser = argparse.ArgumentParser(description="F1 Optimization Lab — analytical foundation")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("profiles", help="list explicit nominal/artifact model profiles")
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
    solve.add_argument("--solver", choices=("dp", "daga", "sga", "greedy"), default="dp")
    solve.add_argument("--seed", type=int, default=42)
    solve.add_argument("--artifact", type=Path, help="custom fitted artifact, overrides --profile")
    solve.add_argument("--reference-temperature", type=float)
    solve.add_argument("--detailed", action="store_true")
    commands.choices["benchmark"].add_argument("--seeds", type=int, default=5)
    args = parser.parse_args(argv)
    try:
        if args.command == "profiles":
            result = [load_model_profile(name).snapshot() for name in list_model_profiles()]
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
    except (ValueError, OSError) as error:
        parser.exit(2, f"error: {error}\n")


if __name__ == "__main__":
    main()
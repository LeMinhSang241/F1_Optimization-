"""Shared web/CLI solver resolution with explicit evaluator scope."""

from time import perf_counter

from ..config import resolve_model, resolve_rules
from ..schemas import integer
from .evaluators import AnalyticalEvaluator


def build_evaluator(scenario, *, pace="balanced", racing_line="center"):
    model = resolve_model(scenario)
    rules = resolve_rules(scenario)
    mode = scenario.get("model_mode", "full_2d")
    if mode == "analytical":
        if pace != "balanced" or racing_line != "center":
            raise ValueError("analytical mode has no physical pace/racing-line effects; use balanced/center")
        return AnalyticalEvaluator(tyre_model=model, total_laps=model.total_laps,
                                   pit_loss=model.pit_loss, rules=rules,
                                   traffic_penalty=scenario.get("traffic_penalty_s", 0))
    if mode not in ("track_based", "full_2d"):
        raise ValueError("model_mode must be analytical, track_based or full_2d")
    from ..tracks.catalog import TrackCatalog
    from .track_evaluator import TrackBasedEvaluator
    from ..simulation.pit import estimate_pit_loss

    if scenario.get("track_geometry") is not None:
        from ..tracks.catalog import track_from_scenario
        track = track_from_scenario(scenario)
    else:
        track = TrackCatalog().get_track(scenario.get("track_id", "monza"))
    pit_loss = model.pit_loss
    if mode == "full_2d":
        pit_loss = estimate_pit_loss(track, vehicle=scenario.get("vehicle"),
                                     service_s=scenario.get("pit_service_s", scenario.get("pit_loss_s")), pace=pace)
    evaluator = TrackBasedEvaluator(track=track, tyre_model=model, total_laps=model.total_laps,
                                    pit_loss=pit_loss, rules=rules, pace=pace,
                                    racing_line=racing_line, vehicle=scenario.get("vehicle") or None)
    return evaluator


def optimize_strategy(scenario, *, solver="daga", pace="balanced", racing_line="center",
                      optimizer_seed=42, optimizer=None, progress_callback=None, cancel_check=None):
    from thanh_vien_1_algorithm_ga.src.benchmark.run_comparison import StandardGAOptimizer, greedy_strategy
    from thanh_vien_1_algorithm_ga.src.ga_strategy.optimizer import AdaptiveGAOptimizer
    from .beam_search import SurrogateBeamSearch
    from .dp import AnalyticalDPSolver

    integer("optimizer_seed", optimizer_seed)
    settings = dict(optimizer or {})
    allowed = {"population", "generations", "evaluation_budget", "adaptive", "chaos", "split_merge", "physics_repair",
               "initial_pc", "initial_pm", "min_pc", "min_pm", "elitism_rate", "diversity_threshold",
               "variant", "init_prior", "beam_width", "length_candidates"}
    if set(settings) - allowed:
        raise ValueError(f"unknown optimizer settings: {sorted(set(settings) - allowed)}")
    population = integer("population", settings.pop("population", 20), 2)
    generations = integer("generations", settings.pop("generations", 15), 1)
    if population > 500 or generations > 2000 or population * generations > 1000000:
        raise ValueError("optimizer exceeds local budget (population<=500, generations<=2000, evaluations<=1000000)")
    evaluator = build_evaluator(scenario, pace=pace, racing_line=racing_line)

    def progress(value):
        if cancel_check and cancel_check():
            raise InterruptedError("optimization cancelled")
        if progress_callback:
            progress_callback({"phase": "optimizing", **value})

    progress({"generation": 0, "evaluations": 0})
    started = perf_counter()
    history = {}
    evaluations = 0
    reference_type = None
    if solver == "dp":
        if scenario.get("model_mode", "full_2d") != "analytical":
            raise ValueError("DP is exact only for analytical mode; use daga/sga/greedy for physical races")
        dp = AnalyticalDPSolver(evaluator)
        _, strategy = dp.solve()
        evaluations = getattr(dp, "states_evaluated", 0)
        reference_type = "exact_analytical"
    elif solver == "greedy":
        strategy = greedy_strategy(evaluator)
        evaluations = 1
    elif solver == "beam":
        beam_settings = {key: value for key, value in settings.items()
                         if key in ("beam_width", "length_candidates", "evaluation_budget")}
        opt = SurrogateBeamSearch(evaluator, **beam_settings)
        strategy = opt.optimize(progress_callback=progress, cancel_check=cancel_check)[0]
        history = opt.history
        evaluations = opt.evaluations
    elif solver in ("daga", "daga_v2", "sga"):
        if solver == "sga":
            sga_settings = {key: value for key, value in settings.items() if key == "evaluation_budget"}
            opt = StandardGAOptimizer(evaluator, pop_size=population, generations=generations, **sga_settings)
        else:
            ga_settings = {key: value for key, value in settings.items() if key not in ("beam_width", "length_candidates")}
            if solver == "daga_v2":
                if ga_settings.setdefault("variant", "v2") != "v2":
                    raise ValueError("solver daga_v2 requires variant v2")
            opt = AdaptiveGAOptimizer(evaluator, pop_size=population, generations=generations, **ga_settings)
        strategy = opt.optimize(seed=optimizer_seed, progress_callback=progress)[0]
        history = opt.history
        evaluations = opt.best_details["evaluation_count"]
    else:
        raise ValueError("solver must be daga, daga_v2, sga, beam, greedy or dp")
    runtime = perf_counter() - started
    score, details = evaluator.evaluate_strategy(strategy, detailed=True)
    if not details["is_valid"]:
        raise ValueError(f"solver produced invalid strategy: {details['violations']}")
    return {"strategy": strategy, "score": score, "details": details, "history": history,
            "evaluation_count": evaluations, "runtime_s": runtime, "reference_type": reference_type,
            "configuration": evaluator.snapshot(), "configuration_hash": evaluator.configuration_hash}

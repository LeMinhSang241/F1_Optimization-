"""F1 Optimization Lab API: trusted local use, no arbitrary code execution."""

from contextlib import asynccontextmanager
from copy import deepcopy
import ipaddress
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.staticfiles import StaticFiles

from f1lab.config import list_model_profiles, load_model_profile, resolve_model, resolve_rules
from f1lab.schemas import integer
from f1lab.strategy.adapters import optimize_strategy
from f1lab.strategy.evaluators import validate_strategy
from .jobs import JobManager
from .lab_store import LabStore, safe_id

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SCENARIO = {
    "model_profile": "synthetic_generic", "model_mode": "full_2d", "race_mode": "ghost",
    "track_id": "monza", "total_laps": 5, "temperature_c": 30, "environment_seed": 42,
    "pit_loss_s": None, "timestep_s": .05, "sample_interval_s": .5,
    "dirty_air": True, "collisions": False, "off_track": False, "random_sc": False,
    "events": [], "vehicle": {},
    "rules": {"min_stops": 1, "max_stops": 3, "min_stint_length": 1, "min_compounds": 2},
}


def _is_loopback(host):
    if host in ("localhost", "testserver", "testclient"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except (ValueError, TypeError):
        return False


def _validate_scenario(value):
    if not isinstance(value, dict):
        raise ValueError("scenario must be an object")
    scenario = deepcopy(value)
    model = resolve_model(scenario)
    resolve_rules(scenario)
    scenario["total_laps"] = model.total_laps
    if model.total_laps > 100:
        raise ValueError("total_laps must be <=100 for the local lab")
    if scenario.get("model_mode", "full_2d") not in ("analytical", "track_based", "full_2d"):
        raise ValueError("invalid model_mode")
    if scenario.get("race_mode", "ghost") not in ("ghost", "arena"):
        raise ValueError("race_mode must be ghost or arena")
    integer("environment_seed", scenario.get("environment_seed", 42))
    events = scenario.get("events", [])
    if not isinstance(events, list) or len(events) > 50:
        raise ValueError("events must be an array with <=50 entries")
    return scenario


def _validate_cars(cars, scenario):
    if not isinstance(cars, list) or not 1 <= len(cars) <= 12:
        raise ValueError("cars must contain between 1 and 12 entries")
    model, rules = resolve_model(scenario), resolve_rules(scenario)
    seen = set()
    for car in cars:
        if not isinstance(car, dict):
            raise ValueError("each car must be an object")
        safe_id(car.get("id"))
        if car["id"] in seen:
            raise ValueError("car IDs must be unique")
        seen.add(car["id"])
        if car.get("pace", "balanced") not in ("balanced", "push", "save"):
            raise ValueError("pace must be balanced, push or save")
        if car.get("racing_line", "center") not in ("center", "balanced", "late_apex"):
            raise ValueError("unknown racing_line")
        if not isinstance(car.get("name", car["id"]), str) or len(car.get("name", car["id"])) > 120:
            raise ValueError("car name must be <=120 characters")
        if car.get("strategy") is not None:
            report = validate_strategy(car["strategy"], rules, model.total_laps, model.safe_limits)
            if not report["is_valid"]:
                raise ValueError(f"invalid strategy for {car['id']}: {report['violations']}")
        elif car.get("solver", "daga") not in ("daga", "daga_v2", "sga", "beam", "greedy", "dp"):
            raise ValueError("unknown solver")
        if car.get("solver") == "dp" and scenario.get("model_mode", "full_2d") != "analytical":
            raise ValueError("DP is only an exact reference in analytical mode")
    return deepcopy(cars)


def create_app(output_root=None):
    from f1lab.storage import ExperimentStore

    output = Path(output_root or os.environ.get("F1LAB_OUTPUT", ROOT / "output" / "lab")).resolve()
    jobs = JobManager(max_jobs=2)
    store = ExperimentStore(output)
    lab_store = LabStore(output)

    @asynccontextmanager
    async def lifespan(app):
        yield
        jobs.shutdown()

    app = FastAPI(title="F1 Optimization Lab", version="0.2.0", lifespan=lifespan)
    app.state.jobs, app.state.store, app.state.lab_store = jobs, store, lab_store
    app.state.output = output

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        host = request.url.hostname
        client = request.client.host if request.client else "127.0.0.1"
        if not _is_loopback(host) or not _is_loopback(client):
            return JSONResponse({"detail": "This lab accepts loopback requests only."}, status_code=403)
        origin = request.headers.get("origin")
        if origin:
            try:
                parsed = urlsplit(origin)
                origin_port = parsed.port
            except ValueError:
                return JSONResponse({"detail": "Malformed Origin header."}, status_code=403)
            if parsed.scheme not in ("http", "https") or not _is_loopback(parsed.hostname):
                return JSONResponse({"detail": "External origins are not allowed."}, status_code=403)
            # Vite dev proxy shares the browser's local host, otherwise use same origin.
            if parsed.netloc != request.url.netloc and origin_port != 5173:
                return JSONResponse({"detail": "Use the same local origin or the Vite dev proxy."}, status_code=403)
        size = request.headers.get("content-length")
        if size and (not size.isdigit() or int(size) > 2_000_000):
            return JSONResponse({"detail": "Request body exceeds 2 MB."}, status_code=413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    @app.exception_handler(ValueError)
    async def value_error(request, error):
        return JSONResponse({"detail": str(error)}, status_code=422)

    @app.exception_handler(KeyError)
    async def missing(request, error):
        return JSONResponse({"detail": f"Resource not found: {error}"}, status_code=404)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, error):
        return JSONResponse({"detail": json.loads(json.dumps(error.errors(), default=str))}, status_code=422)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "version": "0.2.0", "trusted_local_only": True}

    @app.get("/api/catalog")
    def catalog():
        from f1lab.tracks.catalog import TrackCatalog
        presets_path = ROOT / "configs" / "pace_presets.json"
        vehicle_path = ROOT / "configs" / "vehicle_presets.json"
        return {"tracks": TrackCatalog().list_tracks(),
                "models": [load_model_profile(name).snapshot() for name in list_model_profiles()],
                "pace_presets": json.loads(presets_path.read_text()) if presets_path.is_file() else {},
                "vehicle_presets": json.loads(vehicle_path.read_text()) if vehicle_path.is_file() else {},
                "racing_lines": ["center", "balanced", "late_apex"],
                "defaults": deepcopy(DEFAULT_SCENARIO),
                "capabilities": {"model_modes": ["analytical", "track_based", "full_2d"],
                                 "race_modes": ["ghost", "arena"], "solvers": ["daga", "daga_v2", "sga", "beam", "greedy", "dp"],
                                 "dp_scope": "exact_analytical_only", "dry_weather_only": True,
                                 "physics_quality": "estimated_reduced_order_not_calibrated", "max_cars": 12}}

    @app.get("/api/tracks/{track_id}")
    def track(track_id: str):
        from f1lab.tracks.catalog import TrackCatalog
        return TrackCatalog().get_track(safe_id(track_id)).to_dict()

    @app.post("/api/tracks/validate")
    def validate_track(payload: dict):
        from f1lab.tracks.geometry import TrackGeometry, normalize_geojson
        if payload.get("type") == "Feature":
            result = normalize_geojson(payload, {"id": "custom_preview"})
        else:
            result = TrackGeometry(id="custom_preview", name=payload.get("name", "Custom sandbox"),
                                   points=tuple(tuple(p) for p in payload.get("points", [])),
                                   width_m=payload.get("width_m", 12),
                                   provenance={"quality": "synthetic", "source": "user JSON import"})
        return result.to_dict()

    @app.get("/api/jobs")
    def list_jobs():
        return {"jobs": jobs.list()}

    @app.get("/api/jobs/{job_id}")
    def job_status(job_id: str):
        return jobs.status(safe_id(job_id))

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str):
        return jobs.cancel(safe_id(job_id))

    @app.post("/api/lab/run", status_code=202)
    def run_lab(payload: dict):
        scenario = _validate_scenario(payload.get("scenario", {}))
        if scenario.get("model_mode", "full_2d") != "full_2d":
            raise ValueError("Replay Lab runs full_2d dynamics; analytical/track_based belong in Experiments")
        cars = _validate_cars(payload.get("cars"), scenario)
        settings = payload.get("optimizer") or {}
        if not isinstance(settings, dict):
            raise ValueError("optimizer must be an object")
        # Validate geometry, physical bounds and maximum workload before queuing.
        from f1lab.simulation.engine import RaceEngine
        from f1lab.experiments.runner import _validate_optimizer
        _validate_optimizer(settings)
        for car in cars:
            _validate_optimizer(car.get("optimizer", settings))
        validation_engine = RaceEngine(scenario)
        if len(cars) * int(validation_engine.max_time / validation_engine.dt + 1) > 3_000_000:
            raise ValueError("scenario exceeds 3,000,000 car-step bound; reduce laps/roster/max_time")

        def work(progress, cancelled):
            from f1lab.simulation.engine import RaceEngine
            resolved = []
            optimizer_results = {}
            for index, car in enumerate(cars):
                if cancelled():
                    raise InterruptedError("lab cancelled")
                progress({"phase": "preparing", "car": index + 1, "total_cars": len(cars)})
                if car.get("strategy") is None:
                    outcome = optimize_strategy(scenario, solver=car.get("solver", "daga"),
                                                pace=car.get("pace", "balanced"),
                                                racing_line=car.get("racing_line", "center"),
                                                optimizer_seed=car.get("optimizer_seed", 42),
                                                optimizer=car.get("optimizer", settings),
                                                progress_callback=progress, cancel_check=cancelled)
                    car["strategy"] = outcome["strategy"]
                    optimizer_results[car["id"]] = outcome
                resolved.append(car)
            result = RaceEngine(scenario).run(resolved, progress_callback=progress, cancel_check=cancelled)
            if cancelled():
                raise InterruptedError("lab cancelled before publication")
            result["optimization"] = optimizer_results
            saved = lab_store.save(result)
            return saved

        return {"job_id": jobs.submit("lab", work)}

    @app.get("/api/lab/runs")
    def lab_runs():
        return {"runs": lab_store.list()}

    @app.get("/api/lab/runs/{run_id}")
    def lab_run(run_id: str, frames: bool = True):
        return lab_store.get(run_id, frames=frames)

    @app.get("/api/lab/runs/{run_id}/export")
    def lab_export(run_id: str):
        payload = lab_store.get(run_id)
        return Response(json.dumps(payload, ensure_ascii=False, allow_nan=False), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="race-{safe_id(run_id)}.json"'})

    @app.get("/api/lab/runs/{run_id}/chunks/{index}")
    def lab_chunk(run_id: str, index: int):
        return lab_store.chunk(run_id, index)

    def parse_spec(payload):
        from f1lab.experiments.runner import expand_experiment
        spec = payload.get("spec", payload)
        if not isinstance(spec, dict):
            raise ValueError("spec must be an object")
        plan = expand_experiment(spec)
        return deepcopy(spec), plan

    @app.post("/api/experiments/preview")
    def preview(payload: dict):
        _, plan = parse_spec(payload)
        return {**{k: v for k, v in plan.items() if k != "cases"}, "preview": plan["cases"][:8]}

    def start_experiment(spec, experiment_id, workers):
        from f1lab.experiments.runner import ExperimentRunner
        workers = integer("workers", workers, 1)
        if workers > 4:
            raise ValueError("workers must be <=4 for this local service")

        def work(progress, cancelled):
            return ExperimentRunner(store, workers=workers).run(
                spec, experiment_id=experiment_id, progress_callback=progress, cancel_check=cancelled)

        return {"job_id": jobs.submit("experiment", work, experiment_id=experiment_id),
                "experiment_id": experiment_id}

    @app.post("/api/experiments", status_code=202)
    def run_experiment(payload: dict):
        spec, plan = parse_spec(payload)
        workers = integer("workers", payload.get("workers", 2), 1)
        if workers > 4:
            raise ValueError("workers must be <=4")
        experiment_id = store.create_experiment(spec, plan)
        return start_experiment(spec, experiment_id, workers)

    def campaign_stores():
        """Discover only contained, locally persisted campaign stage stores."""
        base = output / "campaigns"
        if not base.is_dir():
            return []
        values = []
        for directory in base.iterdir():
            if directory.is_symlink() or not directory.is_dir() or directory.resolve().parent != base.resolve():
                continue
            stage_root = directory / "store"
            if (directory / "campaign.json").is_file() and (stage_root / "experiments.sqlite3").is_file():
                values.append((directory.name, ExperimentStore(stage_root)))
        return values

    def experiment_store(experiment_id):
        safe_id(experiment_id)
        try:
            store.get_experiment(experiment_id)
            return store, None
        except KeyError:
            for campaign_id, candidate in campaign_stores():
                try:
                    candidate.get_experiment(experiment_id)
                    return candidate, campaign_id
                except KeyError:
                    continue
            raise KeyError(experiment_id)

    @app.get("/api/experiments")
    def experiments():
        records = store.list_experiments()
        for campaign_id, candidate in campaign_stores():
            records.extend({**row, "campaign_id": campaign_id} for row in candidate.list_experiments())
        return {"experiments": sorted(records, key=lambda row: row.get("created_at", ""), reverse=True)}

    @app.get("/api/experiments/{experiment_id}")
    def experiment(experiment_id: str):
        from f1lab.experiments.statistics import summarize_results, compare_runs
        selected_store, campaign_id = experiment_store(experiment_id)
        resource = selected_store.get_experiment(experiment_id)
        if campaign_id:
            resource["campaign_id"] = campaign_id
        runs = selected_store.list_runs(experiment_id)
        cases = resource["plan"]["cases"]
        return {"experiment": resource, "runs": runs,
                "summary": summarize_results(runs, cases=cases),
                "comparisons": compare_runs(runs, cases=cases)}

    @app.post("/api/experiments/{experiment_id}/resume", status_code=202)
    def resume(experiment_id: str, payload: dict | None = None):
        selected_store, campaign_id = experiment_store(experiment_id)
        if campaign_id:
            raise ValueError("Resume a campaign stage through Full Experiments so campaign budgets and source checks remain enforced")
        resource = selected_store.get_experiment(experiment_id)
        for job in jobs.list():
            if job.get("experiment_id") == experiment_id and job["status"] in ("running", "queued", "cancelling"):
                raise ValueError("this experiment already has an active job")
        return start_experiment(resource["spec"], experiment_id, (payload or {}).get("workers", 2))

    @app.get("/api/experiments/{experiment_id}/runs/{run_id}")
    def experiment_run(experiment_id: str, run_id: str):
        safe_id(experiment_id), safe_id(run_id)
        selected_store, _ = experiment_store(experiment_id)
        for run in selected_store.list_runs(experiment_id):
            if run["id"] == run_id:
                return run
        raise KeyError(run_id)

    @app.get("/api/experiments/{experiment_id}/export")
    def export(experiment_id: str, format: str = "csv"):
        if format not in ("csv", "json", "parquet"):
            raise ValueError("format must be csv, json or parquet")
        selected_store, _ = experiment_store(experiment_id)
        path = selected_store.export_experiment(experiment_id, format)
        return FileResponse(path, filename=Path(path).name)

    @app.get("/api/experiments/{experiment_id}/plot")
    def plot(experiment_id: str, kind: str = "distribution", format: str = "svg", cohort_id: str | None = None):
        from f1lab.experiments.plots import render_plot
        if format not in ("svg", "png"):
            raise ValueError("plot format must be svg or png")
        selected_store, _ = experiment_store(experiment_id)
        resource = selected_store.get_experiment(experiment_id)
        rows, cases = selected_store.list_runs(experiment_id), resource["plan"]["cases"]
        if cohort_id is not None:
            if cohort_id not in {case.get("cohort_id") for case in cases}:
                raise ValueError("unknown plot cohort_id")
            rows = [row for row in rows if row.get("cohort_id") == cohort_id]
            cases = [case for case in cases if case.get("cohort_id") == cohort_id]
        if kind != "sensitivity" and len({case.get("cohort_id") for case in cases}) > 48:
            raise ValueError("Select cohort_id to plot at most 48 comparable cohorts at once")
        payload = render_plot(rows, kind=kind, format=format, cases=cases)
        return Response(payload, media_type="image/svg+xml" if format == "svg" else "image/png")

    @app.get("/api/campaigns/presets")
    def campaign_presets():
        from f1lab.campaigns import list_campaign_presets, load_campaign_preset
        entries = list_campaign_presets()
        return {"presets": [{**(entry if isinstance(entry, dict) else {"id": entry}),
                              "spec": load_campaign_preset(entry["id"] if isinstance(entry, dict) else entry)}
                             for entry in entries],
                "remote_submission_enabled": False,
                "security_note": "Configure new private credentials outside chat/source; exported kits contain no tokens."}

    @app.post("/api/campaigns/preview")
    def campaign_preview(payload: dict):
        from f1lab.campaigns import plan_campaign
        return plan_campaign(payload.get("spec", payload))

    @app.post("/api/campaigns", status_code=202)
    def campaign_start(payload: dict):
        from f1lab.campaigns import plan_campaign, run_campaign
        spec = payload.get("spec", payload)
        plan = plan_campaign(spec)
        workers = integer("workers", payload.get("workers", 2), 1)
        if workers > 4 or workers > plan["budget"]["max_workers"]:
            raise ValueError("Local campaign workers must be <=4 and within budget.max_workers")
        campaign_id = plan["campaign_id"]
        for job in jobs.list():
            if job.get("campaign_id") == campaign_id and job["status"] in ("queued", "running", "cancelling"):
                raise ValueError("This campaign is already active")

        def work(progress, cancelled):
            return run_campaign(spec, output, progress_callback=progress, cancel_check=cancelled,
                                campaign_id=campaign_id, workers=workers)

        job_id = jobs.submit("campaign", work, campaign_id=campaign_id)
        return {"job_id": job_id, "campaign_id": campaign_id}

    @app.get("/api/campaigns")
    def campaigns():
        from f1lab.campaigns import list_campaigns
        return {"campaigns": list_campaigns(output)}

    @app.post("/api/campaigns/kaggle/prepare")
    def kaggle_prepare(payload: dict):
        from f1lab.campaigns import export_kaggle_bundle, plan_campaign
        from uuid import uuid4
        spec = payload.get("spec", {"preset": "smoke"})
        plan = plan_campaign(spec)
        shards = integer("shards", payload.get("shards", 1), 1)
        if shards > 16:
            raise ValueError("Prepare at most 16 bounded shards per bundle")
        bundle_id = uuid4().hex
        path = output / "kaggle_bundles" / f"{bundle_id}.zip"
        path.parent.mkdir(parents=True, exist_ok=True)
        export_kaggle_bundle(spec, path, shards=shards)
        return {"bundle_id": bundle_id, "download_url": f"/api/campaigns/kaggle/bundles/{bundle_id}",
                "campaign_id": plan["campaign_id"], "shards": shards,
                "submitted": False, "remote_submission_enabled": False,
                "note": "Prepared only. Review budget and platform quota before running with newly configured private credentials."}

    @app.get("/api/campaigns/kaggle/bundles/{bundle_id}")
    def kaggle_bundle(bundle_id: str):
        path = output / "kaggle_bundles" / f"{safe_id(bundle_id)}.zip"
        if not path.is_file():
            raise KeyError(bundle_id)
        return FileResponse(path, filename="f1lab-kaggle-campaign.zip", media_type="application/zip")

    @app.get("/api/campaigns/{campaign_id}")
    def campaign_detail(campaign_id: str):
        from f1lab.campaigns import load_campaign
        return load_campaign(output, safe_id(campaign_id))

    # Serve the built frontend from the same origin. No replacement for the DSH GUI.
    dist = ROOT / "frontend" / "dist"
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
    if (dist / "images").is_dir():
        app.mount("/images", StaticFiles(directory=dist / "images"), name="images")

    @app.get("/THIRD_PARTY_NOTICES.txt")
    def third_party_notices():
        return FileResponse(ROOT / "THIRD_PARTY_NOTICES.md", media_type="text/plain")

    @app.get("/")
    def index():
        if (dist / "index.html").is_file():
            return FileResponse(dist / "index.html")
        return JSONResponse({"detail": "Frontend not built. Run npm ci && npm run build in frontend, then restart the lab.",
                             "api": "/docs"}, status_code=503)

    return app


# uvicorn backend.main:app, with runtime-only store initialization.
app = create_app()

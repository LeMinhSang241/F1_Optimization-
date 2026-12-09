# Bounded campaigns and prepared Kaggle CPU kits

## What this implements

A campaign is a finite, predeclared sequence of real experiment matrices. The runner executes actual analytical/surrogate/full-2D calculations, writes durable stage experiment stores and produces JSON/Markdown reports. There are no artificial sleeps, fake training loops or automatic claims of useful significance. More runtime is obtained by scientifically meaningful seed/map/budget/ablation/event factors, not by looping forever.

This implementation **prepares local downloadable Kaggle notebook/source kits only**. It never authenticates, submits, uploads, opens a remote notebook, rotates accounts or bypasses platform quotas. It accepts no credential fields. Keep all credentials outside chat, configs, notebooks, source trees and downloadable results. Revoke any credentials exposed elsewhere and provision replacements through the platform's normal secure mechanism. Source snapshot files must themselves be trusted and secret-free; the exact file allowlist is not a magic detector for secrets deliberately inserted into scientific code or free-text descriptions.

## Stable Python API

```python
from f1lab.campaigns import (
    plan_campaign, run_campaign, load_campaign, list_campaigns,
    load_campaign_preset, list_campaign_presets,
    export_kaggle_bundle, shard_plan, run_campaign_shard,
    verify_prepared_plan, collect_campaign_outputs,
)

plan_campaign(spec: dict) -> dict
run_campaign(spec, root, progress_callback=None, cancel_check=None,
             *, campaign_id=None, workers=2) -> dict
load_campaign(root, campaign_id) -> dict
list_campaigns(root) -> list[dict]
load_campaign_preset(name) -> dict
list_campaign_presets() -> list[dict]
export_kaggle_bundle(spec, path, shards=1,
                     *, kernel_id="YOUR_USERNAME/f1lab-campaign") -> Path
shard_plan(plan, shards=1) -> dict
run_campaign_shard(plan, shards, index, root,
                   *, workers=2, progress_callback=None, cancel_check=None) -> dict
verify_prepared_plan(plan, *, strict_source=True) -> dict
collect_campaign_outputs(spec_or_prepared_plan, outputs, path,
                         *, strict_source=True) -> dict
```

`list_campaign_presets` returns metadata objects with `id`, `name`, `description`, `budget`, `stage_count` and `cpu_only`. Campaign `plan.spec` is the complete resolved spec for safe resume; do not resume using whichever different editor preset happens to be selected. `load_campaign` and `run_campaign` expose a stage **list** with `experiment_id` references; persisted internal records remain available separately as `stage_records` on load. All JSON uses snake_case.

Native spec:

```json
{
  "name": "Declared study",
  "budget": {"max_cases": 2000, "max_evaluations": 5000000,
             "max_wall_time_s": 3600, "max_workers": 2},
  "stages": [
    {"id": "reference", "name": "Exact subset", "role": "reference",
     "spec": {"scenarios": [{"model_mode": "analytical", "model_profile": "legacy_monza"}],
              "solvers": ["dp", "greedy"], "optimizer_seeds": [11], "environment_seeds": [101]}}
  ]
}
```

Or select `{"preset":"smoke"}` / `research` / `extended`; optional budget overrides are merged and validated. Other unknown fields are rejected. Stage roles are reference/tuning/ablation/sensitivity/validation/holdout/arena/replanning. Stage specs use the normal validated experiment schema. Hard campaign caps are10,000 unique cases,100,000,000 work units,86,400 aggregate active seconds and32workers. Actual OS CPU limits and each engine's car-step/frame bounds still apply.

## Presets and preview cost

At this implementation checkpoint, presets expand as follows (preview again after changing scientific configuration):

| Preset | Unique cases | Estimated optimizer/DP work | Conservative full-2D car-step bound | Aggregate active wall cap |
|---|---:|---:|---:|---:|
| smoke | 14 | 6,229 | 12,500 | 300s |
| research | 612 | 218,210 | 9,248,000 | 14,400s |
| extended | 3,172 | 886,370 | 33,856,000 | 43,200s |

The smoke preset executes real analytical reference, paired optimizer runs, neutral physics-repair ablation, numerical sensitivity, multiple track-surrogate maps, physical force integration and an unseen-map/seed holdout. Small smoke samples validate the pipeline, not statistical power. Research/extended add replicated optimizer budgets, five component ablations, multi-map temperature/pit sensitivity, independent full-2D evaluation, balanced Arena grid rotations, stochastic SC replanning and truly disjoint held-out optimizer/environment seeds/maps.

`plan_campaign` returns stages, case memberships, total unique runs, requested stage memberships, estimated work/car steps, budget, warnings and SHA256 plan/source identity. Identical cases referenced by multiple stages execute once and are reused explicitly, not counted as extra independent samples. Every holdout optimizer seed **and** environment seed must individually be disjoint from tuning/ablation/sensitivity. Reused maps are warned as seed holdout, not unseen-map validation. The pipeline is predeclared, not an automatic search choosing configurations using holdout outcomes.

Estimated work combines GA strategy evaluations with the explicitly labelled conservative DP work bound; these are not equivalent units of scientific computation. Car-step bounds are separate, and neither estimate predicts wall time. GPU/TPU offers no acceleration for these NumPy/Python CPU solvers; requesting one wastes limited resources.

## Execution, cancellation and resume

```bash
python -m f1lab.campaigns preview --preset smoke
python -m f1lab.campaigns run --preset smoke --workers 2 --output output/studies
```

Use a normal `if __name__ == '__main__':` guard when embedding the runner in Python scripts; process workers use spawn. Campaign state lives under `<root>/campaigns/<campaign_id>/campaign.json`, stage SQLite/artifacts under its store, and report JSON/Markdown alongside. API integration can expose stage experiments to Analysis, but individual stages must not be resumed outside the campaign because that bypasses campaign wall accounting.

The campaign uses the existing real `ExperimentRunner` coordinator on validated stage subsets; workers do not write SQLite. A process lock prevents duplicate campaign coordinators. The campaign polls combined cancellation/deadline while workers are running, not merely between stages; unstarted cases become cancelled and interrupted workers remain resumable. `active_elapsed_s` is durably updated during progress and **does not reset on resume**. A budget-exhausted campaign remains budget-exhausted unless the user deliberately creates a newly declared campaign with a larger budget. Status completed means execution reached the end, not that every scientific trial succeeded; `summary.complete` and failure denominators remain authoritative.

Source/config/map/dependency identity from numerical runs is retained. The campaign exact-source manifest also covers the preparation/orchestration modules and named presets/licenses. Changing prepared source mid-run fails and persistently excludes formerly completed stage rows from inference, not merely hides a rank in one report. Reports retain missing/failed/cancelled trials, signed exact-reference errors, route-validity failures, uncertainty and non-test reasons. The numerical/statistical limitations documented in the experiment protocol still apply.

## Deterministic compute shards

Shards are independent compute partitions, **not accounts**. The partitioner keeps an entire cohort + optimizer-seed + environment-seed paired block together, including solver/ablation/budget/policy treatments. It balances descending deterministic cost with hash/index tie breaks. Every case has exactly one shard owner. Too many shards for the number of indivisible paired blocks are rejected.

The campaign wall budget is **aggregate active time divided equally across shards**; choosing Nshards does not multiply the declared compute allowance byN. Each shard's persisted directory includes its exact assignment hash, preventing evidence from a changed shard count from mixing into an old directory. Resume retains consumed time for that shard. The full plan's scientific denominators remain the same; a partial shard is incomplete evidence.

```bash
python -m f1lab.campaigns bundle --preset research --shards 4 --output campaign-kit.zip
```

The deterministic ZIP contains:

- `campaign-plan.json` and `shard-plan.json` with complete cases, budgets and checksums;
- `source.zip` containing only audited exact Python module names, named scientific JSON files, catalog-listed map caches, upstream map source/license/README, project metadata/lock and notices;
- `campaign.ipynb`, `kernel-metadata.json`, guarded `run_campaign.py` and setup instructions.

The source snapshot explicitly excludes `.git`, virtualenvs, outputs, home configuration, hidden files, frontend/backend, arbitrary future private files and symlinks/parent-symlink escapes. Archive paths and every source byte are checksum-verified before importing. Each launch extracts into a fresh private directory, so stale unverified modules cannot shadow NumPy or scientific code. Launcher argument parsing/extraction/execution is under a main guard; spawn children do not rewrite source.

The notebook is private CPU metadata with GPU/TPU/internet disabled. Attach the kit as a private Kaggle dataset and manually import/run the notebook under your own permitted resources. Set `SHARD_INDEX` and a bounded CPU worker count. NumPy/SciPy must be present in the selected runtime, or compatible audited wheels must be attached offline. The included local lock documents the local environment, **not** a promise that a Python3.14 lock installs on a different Kaggle runtime. Source and scientific configurations must match; runtime Python/dependency versions are retained per run and must be considered when comparing cross-runtime floating-point results. No silent dependency download, credential handling or remote launch is performed.

## Strict local result collection

Notebook output is `f1lab-results/shard-XXX-results.json`. Download result files and collect with the same prepared kit/source:

```bash
python -m f1lab.campaigns collect --plan campaign-plan.json \
  --output output/collected shard-000-results.json shard-001-results.json
```

Collection validates source/plan/shard assignment hashes, deterministic re-expansion including nested stages, unique assigned caseIDs, each complete resolved case/config hash, actual numerical implementation before/after, and expected full evaluator snapshot (model/map/vehicle/pace/rules). Canonical JSON comparison handles tuple/list serialization correctly. Unknown/foreign/conflicting evidence is rejected before committing. Self-checksums detect corruption/inconsistency; they are **not cryptographic authenticity or proof that somebody really ran the program**. The source-verified flag means declared source/config evidence matches, not externally attested computation.

Identical files may be collected repeatedly without additional rows/samples. A resumed shard may monotonically replace missing/cancelled/interrupted measurements, but existing completed/invalid/DNF/failed terminal measurements are immutable; previous payload hashes are retained. Missing shards/trials remain in the full requested denominator and make ranking ineligible. Collection produces JSON/Markdown reports and a durable idempotent collection state. Keep old output folders or collect a changed declared study into a different folder; never rewrite historical evidence to manufacture significance.

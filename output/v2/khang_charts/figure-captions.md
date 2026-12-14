Figure settings and label mapping

Figures were regenerated from the existing stored runs; no optimizer or simulation was rerun.

Condition 1 - Monza - analytical - 30 laps

Cohort reference: 2ec0377ef8fd88e1efb01f9a

DAGA

{
  "ablation": "baseline",
  "optimizer": {
    "adaptive": true,
    "chaos": true,
    "evaluation_budget": null,
    "generations": 25,
    "physics_repair": true,
    "population": 20,
    "split_merge": true
  },
  "pace": "balanced",
  "racing_line": "center",
  "replan": false,
  "solver": "daga"
}

SGA

{
  "ablation": "baseline",
  "optimizer": {
    "adaptive": true,
    "chaos": true,
    "evaluation_budget": null,
    "generations": 25,
    "physics_repair": true,
    "population": 20,
    "split_merge": true
  },
  "pace": "balanced",
  "racing_line": "center",
  "replan": false,
  "solver": "sga"
}

Fan chart: Median, IQR (p25–p75), and p5–p95 use the available samples at each recorded generation/lap.

ECDF: one final recorded objective or mean recorded lap duration per completed run. Dashed lines mark p5, p50, and p95. n denotes recorded series / planned runs in backend figures; UI n uses persisted runs.

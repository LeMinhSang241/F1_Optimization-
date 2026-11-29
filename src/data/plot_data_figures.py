"""
    fig01_cleaning_before_after   raw vs cleaned lap times, coloured by compound
    fig02_filter_funnel           laps surviving each cleaning step
    fig03_fuel_track_correction   observed vs fuel/rubber-corrected lap time vs tyre age
                                  (+ quadratic preview of TV3's d1*a + d2*a^2 model)
    fig04_pit_lane_delta          pit-lane time and estimated pit-lane delta vs 23.2 s
    fig05_weather_telemetry       track/air temperature, rainfall, humidity, wind

    fig06_stint_timeline          stint bars for VER / SAI / PER (+ optional AGA row)
    fig07_laptime_progression     observed and corrected lap times per driver

Examples
    python plot_data_figures.py
    python plot_data_figures.py --circuit silverstone --drivers HAM NOR
    python plot_data_figures.py --formats png pdf
    python plot_data_figures.py --strategy "AGA=M:20,H:33" --strategy "AGA-2stop=M:18,H:20,S:15"

Strategy spec: comma-separated COMPOUND:LAPS pairs (S/M/H or SOFT/MEDIUM/HARD).

Note on out-laps: cleaner.py only drops laps whose PitDuration is set (in-laps).
Out-laps are NOT removed because collector.py does not save PitOutTime. This script
flags them (IsOutLap) and, by default, excludes them from the degradation analysis
(fig03, fig07). Use --keep-outlaps to disable that.
"""
from __future__ import annotations

import argparse
import sys
import traceback
import warnings
from pathlib import Path
from types import SimpleNamespace

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

warnings.filterwarnings("ignore", category=FutureWarning)

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
CIRCUITS = {
    "monza": {
        "title": "Italian GP (Monza 2023)",
        "n_laps": 53,
        "pit_delta": 23.2,
        "alpha_fuel": 0.058,
        "gamma_track": 0.022,
        "lmax": {"SOFT": 22, "MEDIUM": 35, "HARD": 48},
    },
    "silverstone": {
        "title": "British GP (Silverstone 2023)",
        "n_laps": 52,
        "pit_delta": 21.5,
        "alpha_fuel": 0.062,
        "gamma_track": 0.025,
        "lmax": {"SOFT": 18, "MEDIUM": 30, "HARD": 42},
    },
}

COMPOUNDS = ["SOFT", "MEDIUM", "HARD"]
COMPOUND_FILL = {"SOFT": "#e8002d", "MEDIUM": "#ffd12e", "HARD": "#ffffff", "OTHER": "#9e9e9e"}
FIT_COLOR = {"SOFT": "#a00018", "MEDIUM": "#b07d00", "HARD": "#333333", "OTHER": "#555555"}

DRIVER_STYLE = {
    "VER": ("#1b3a8a", "-"),
    "PER": ("#6fa8dc", "--"),
    "SAI": ("#d62728", "-."),
}
DRIVER_NAME = {
    "VER": "Verstappen",
    "SAI": "Sainz",
    "PER": "Perez",
    "HAM": "Hamilton",
    "NOR": "Norris",
    "LEC": "Leclerc",
    "RUS": "Russell",
}

plt.rcParams.update(
    {
        "font.size": 8,
        "axes.titlesize": 9,
        "axes.labelsize": 8,
        "legend.fontsize": 7,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "grid.linewidth": 0.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.dpi": 120,
        "savefig.dpi": 300,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    }
)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def to_seconds(s: pd.Series) -> pd.Series:
    """Timedelta / numeric / string -> float seconds."""
    if pd.api.types.is_timedelta64_dtype(s.dtype):
        return s.dt.total_seconds()
    if pd.api.types.is_numeric_dtype(s.dtype):
        return pd.to_numeric(s, errors="coerce")
    return pd.to_timedelta(s, errors="coerce").dt.total_seconds()


def norm_compound(s: pd.Series) -> pd.Series:
    c = s.astype("string").str.upper().str.strip()
    c = c.where(c.isin(COMPOUNDS), "OTHER").fillna("OTHER")
    return c.astype(str)


def prepare_raw(raw: pd.DataFrame) -> pd.DataFrame:
    raw = raw.copy()
    raw["LapNumber"] = pd.to_numeric(raw["LapNumber"], errors="coerce")
    raw["LapTimeSeconds"] = to_seconds(raw["LapTime"])
    if "PitDuration" in raw.columns:
        raw["PitSeconds"] = to_seconds(raw["PitDuration"])
    else:
        raw["PitSeconds"] = np.nan
    raw["CompoundN"] = norm_compound(raw["Compound"]) if "Compound" in raw.columns else "OTHER"
    raw["TrackStatusS"] = raw["TrackStatus"].astype("string").str.strip()
    return raw.sort_values(["Driver", "LapNumber"]).reset_index(drop=True)


def prepare_clean(clean: pd.DataFrame, raw: pd.DataFrame, cfg: dict, n_laps: int) -> pd.DataFrame:
    clean = clean.copy()
    clean["LapNumber"] = pd.to_numeric(clean["LapNumber"], errors="coerce")
    if "LapTimeSeconds" not in clean.columns:
        clean["LapTimeSeconds"] = to_seconds(clean["LapTime"])
    if "LapTimeIsolatedSeconds" not in clean.columns:
        if "LapTimeCorrectedSeconds" in clean.columns:
            clean["LapTimeIsolatedSeconds"] = clean["LapTimeCorrectedSeconds"]
        else:
            clean["LapTimeIsolatedSeconds"] = (
                clean["LapTimeSeconds"]
                - cfg["alpha_fuel"] * (n_laps - clean["LapNumber"])
                + cfg["gamma_track"] * clean["LapNumber"]
            )
    clean["CompoundN"] = norm_compound(clean["Compound"]) if "Compound" in clean.columns else "OTHER"

    # Flag out-laps (lap right after an in-lap) - these are not removed by cleaner.py
    pit_in = raw.loc[raw["PitSeconds"].notna(), ["Driver", "LapNumber"]]
    keys = set(zip(pit_in["Driver"], pit_in["LapNumber"] + 1))
    clean["IsOutLap"] = [(d, l) in keys for d, l in zip(clean["Driver"], clean["LapNumber"])]
    return clean


def scatter_by_compound(ax, df, x, y, s=6, alpha=0.6):
    for comp in COMPOUNDS + ["OTHER"]:
        sub = df[df["CompoundN"] == comp]
        if sub.empty:
            continue
        ax.scatter(
            sub[x],
            sub[y],
            s=s,
            alpha=alpha,
            facecolors=COMPOUND_FILL[comp],
            edgecolors="black",
            linewidths=0.25,
            label=comp.title() if comp != "OTHER" else "Other / unknown",
            zorder=3,
        )


def compound_legend_handles(compounds=COMPOUNDS):
    return [
        Patch(facecolor=COMPOUND_FILL[c], edgecolor="black", linewidth=0.8, label=c.title())
        for c in compounds
    ]


def quad_fit(x, y):
    """Fit y = c0 + d1*a + d2*a^2. Returns dict or None if data are insufficient."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    m = np.isfinite(x) & np.isfinite(y)
    x, y = x[m], y[m]
    if len(x) < 8 or len(np.unique(x)) < 4:
        return None
    d2, d1, c0 = np.polyfit(x, y, 2)
    pred = c0 + d1 * x + d2 * x**2
    ss_res = float(((y - pred) ** 2).sum())
    ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else np.nan
    return {"c0": c0, "d1": d1, "d2": d2, "r2": r2, "n": int(len(x))}


def filter_funnel(raw: pd.DataFrame):
    """Replicates the cleaner.py steps and counts the laps surviving each one."""
    steps = [("Raw laps", len(raw))]
    d = raw[raw["TrackStatusS"] == "1"]
    steps.append(("Green flag (TrackStatus = 1)", len(d)))
    if "PitDuration" in d.columns:
        d = d[d["PitSeconds"].isna()]
        steps.append(("Excl. in-laps (pit entry)", len(d)))
    d = d[d["LapNumber"] > 1]
    steps.append(("Excl. lap 1 (standing start)", len(d)))
    d = d.dropna(subset=["LapTimeSeconds", "LapNumber"])
    steps.append(("Valid lap time", len(d)))
    if "Compound" in d.columns:
        parts = [
            g[g["LapTimeSeconds"] <= 1.07 * g["LapTimeSeconds"].median()]
            for _, g in d.groupby("Compound")
        ]
        if parts:
            d = pd.concat(parts)
    steps.append(("107 % outlier filter", len(d)))
    return steps


def derive_stints(raw: pd.DataFrame, driver: str):
    g = raw[(raw["Driver"] == driver)].dropna(subset=["LapNumber"]).sort_values("LapNumber")
    if g.empty:
        return []
    stints, cur, prev = [], None, None
    for _, r in g.iterrows():
        new = prev is None
        if prev is not None:
            tl_r, tl_p = r.get("TyreLife"), prev.get("TyreLife")
            if (
                pd.notna(prev["PitSeconds"])
                or r["CompoundN"] != prev["CompoundN"]
                or (pd.notna(tl_r) and pd.notna(tl_p) and tl_r < tl_p)
            ):
                new = True
        lap = int(r["LapNumber"])
        if new:
            if cur:
                stints.append(cur)
            cur = {"compound": r["CompoundN"], "start": lap, "end": lap}
        else:
            cur["end"] = lap
        prev = r
    stints.append(cur)
    return stints


def parse_strategy(spec: str):
    stints, lap = [], 0
    for tok in spec.split(","):
        comp, n = tok.split(":")
        key = comp.strip().upper()[:1]
        compound = {"S": "SOFT", "M": "MEDIUM", "H": "HARD"}.get(key, "OTHER")
        n = int(n)
        stints.append({"compound": compound, "start": lap + 1, "end": lap + n})
        lap += n
    return stints


def pit_stop_table(raw: pd.DataFrame) -> pd.DataFrame:
    """One row per pit stop: pit-lane transit time and an estimated pit-lane delta.

    delta = (in-lap + out-lap) - 2 * median(neighbouring green-flag laps)
    """
    rows = []
    for drv, g in raw.groupby("Driver"):
        g = g.dropna(subset=["LapNumber"]).drop_duplicates("LapNumber").copy()
        g["LapNumber"] = g["LapNumber"].astype(int)
        g = g.set_index("LapNumber").sort_index()
        for lap in g.index[g["PitSeconds"].notna()]:
            out = lap + 1
            in_t = g.at[lap, "LapTimeSeconds"]
            out_t = g.at[out, "LapTimeSeconds"] if out in g.index else np.nan
            green = g.at[lap, "TrackStatusS"] == "1" and (
                out in g.index and g.at[out, "TrackStatusS"] == "1"
            )
            neigh = list(range(lap - 3, lap)) + list(range(lap + 2, lap + 5))
            ref_times = [
                g.at[l, "LapTimeSeconds"]
                for l in neigh
                if l in g.index
                and g.at[l, "TrackStatusS"] == "1"
                and pd.isna(g.at[l, "PitSeconds"])
                and pd.notna(g.at[l, "LapTimeSeconds"])
            ]
            ref = np.median(ref_times) if len(ref_times) >= 3 else np.nan
            delta = in_t + out_t - 2 * ref
            rows.append(
                {
                    "Driver": drv,
                    "Lap": lap,
                    "PitSeconds": g.at[lap, "PitSeconds"],
                    "Delta": delta,
                    "Green": bool(green),
                }
            )
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- #
# Figures
# --------------------------------------------------------------------------- #
def fig_cleaning_before_after(ctx):
    raw, clean = ctx.raw, ctx.clean
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.4), sharex=True)

    ax = axes[0]
    scatter_by_compound(ax, raw, "LapNumber", "LapTimeSeconds", s=5, alpha=0.5)
    vals = raw["LapTimeSeconds"].dropna()
    lo, hi = vals.quantile(0.001), 1.30 * vals.median()
    ax.set_ylim(lo - 1, hi)
    hidden = int((vals > hi).sum())
    ax.set_title(f"(a) Raw telemetry (n = {len(raw)})")
    xlabel = "Lap number"
    if hidden:
        xlabel += (f"\n({hidden} {'lap' if hidden == 1 else 'laps'} above {hi:.0f} s "
                   "not shown: SC / VSC / pit)")
    ax.set_xlabel(xlabel)
    ax.set_ylabel("Lap time [s]")

    ax = axes[1]
    scatter_by_compound(ax, clean, "LapNumber", "LapTimeSeconds", s=6, alpha=0.7)
    oc = clean[clean["IsOutLap"]]
    if not oc.empty:
        ax.scatter(oc["LapNumber"], oc["LapTimeSeconds"], marker="x", s=14, c="black",
                   linewidths=0.7, zorder=4)
    ax.set_title(f"(b) After cleaning (n = {len(clean)})")
    ax.set_xlabel("Lap number")
    handles = compound_legend_handles()
    if not oc.empty:
        handles.append(Line2D([], [], marker="x", color="black", ls="", markersize=4,
                              label=f"Out-lap not filtered ({len(oc)})"))

    fig.suptitle(f"{ctx.cfg['title']} - effect of the cleaning pipeline", fontsize=9)
    fig.tight_layout(rect=(0, 0.08, 1, 0.95))
    fig.legend(handles=handles, loc="lower center", ncol=len(handles), frameon=False,
               bbox_to_anchor=(0.5, 0.0))
    return fig


def fig_filter_funnel(ctx):
    steps = filter_funnel(ctx.raw)
    labels = [s[0] for s in steps]
    counts = [s[1] for s in steps]
    fig, ax = plt.subplots(figsize=(7.2, 2.9))
    y = np.arange(len(steps))
    ax.barh(y, counts, color="#4c72b0", edgecolor="black", linewidth=0.5, height=0.65)
    for i, c in enumerate(counts):
        drop = "" if i == 0 else f"  (-{counts[i-1] - c})"
        ax.text(c, i, f" {c}  [{c / counts[0] * 100:.1f}%]{drop}", va="center", fontsize=7)
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.invert_yaxis()
    ax.set_xlim(0, counts[0] * 1.35)
    ax.set_xlabel("Number of laps")
    ax.grid(axis="y", visible=False)
    ax.set_title(f"{ctx.cfg['title']} - laps retained after each cleaning step")

    n_out = int(ctx.clean["IsOutLap"].sum())
    note = f"Out-laps still present in clean set: {n_out}"
    if counts[-1] != len(ctx.clean):
        note += f"\n(replicated count {counts[-1]} != clean_laps.parquet rows {len(ctx.clean)})"
    ax.text(0.99, 0.04, note, transform=ax.transAxes, ha="right", va="bottom", fontsize=6.5)
    fig.tight_layout()
    return fig


def fig_correction_effect(ctx):
    df = ctx.clean_an
    if "TyreLife" not in df.columns:
        print("  ! TyreLife column missing - skipping fig03")
        return None
    comps = [c for c in COMPOUNDS if (df["CompoundN"] == c).sum() >= 5]
    if not comps:
        return None
    rows = [
        ("LapTimeSeconds", "Observed lap time [s]"),
        ("LapTimeIsolatedSeconds", "Fuel- and rubber-corrected [s]"),
    ]
    fig, axes = plt.subplots(
        2, len(comps), figsize=(2.5 * len(comps) + 0.8, 5.2), sharey="row", squeeze=False
    )
    fits = []
    for j, comp in enumerate(comps):
        sub = df[df["CompoundN"] == comp]
        for i, (col, ylabel) in enumerate(rows):
            ax = axes[i, j]
            ax.scatter(sub["TyreLife"], sub[col], s=6, alpha=0.35,
                       facecolors=COMPOUND_FILL[comp], edgecolors="black", linewidths=0.2)
            med = sub.groupby("TyreLife")[col].median()
            ax.plot(med.index, med.values, "k.-", ms=3, lw=0.6, alpha=0.8, label="Median per age")
            fit = quad_fit(sub["TyreLife"], sub[col])
            if fit:
                xs = np.linspace(sub["TyreLife"].min(), sub["TyreLife"].max(), 120)
                ys = fit["c0"] + fit["d1"] * xs + fit["d2"] * xs**2
                ax.plot(xs, ys, color=FIT_COLOR[comp], lw=1.6,
                        label=f"Quadratic fit\n$d_1$={fit['d1']:+.3f}, $d_2$={fit['d2']:+.4f}")
                fits.append({"compound": comp, "series": col, **fit})
            lmax = ctx.cfg["lmax"].get(comp)
            if lmax and lmax <= sub["TyreLife"].max() + 3:
                ax.axvline(lmax, color="grey", ls=":", lw=1)
                ax.text(lmax, ax.get_ylim()[1], " $L_{max}$", fontsize=6.5, va="top", color="grey")
            if i == 0:
                ax.set_title(f"{comp.title()} (n = {len(sub)})")
            if j == 0:
                ax.set_ylabel(ylabel)
            if i == 1:
                ax.set_xlabel("Tyre age [laps]")
            ax.legend(loc="best", frameon=False, fontsize=6)
    fig.suptitle(f"{ctx.cfg['title']} - tyre degradation before / after correction", y=1.0, fontsize=9)
    fig.tight_layout()

    if fits:
        fit_df = pd.DataFrame(fits)
        fit_df.to_csv(ctx.out_dir / "fig03_quadratic_fit_preview.csv", index=False)
        print("  Quadratic fit preview (t = c0 + d1*a + d2*a^2):")
        print(fit_df.round(4).to_string(index=False))
    return fig


def fig_pit_lane_delta(ctx):
    pits = pit_stop_table(ctx.raw)
    if pits.empty:
        print("  ! no pit stops found - skipping fig04")
        return None
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0))

    ax = axes[0]
    all_t = pits["PitSeconds"].dropna()
    bins = np.linspace(all_t.min() - 0.5, all_t.max() + 0.5, 25)
    ax.hist(all_t, bins=bins, color="#9ecae1", edgecolor="black", linewidth=0.4, label=f"All stops ({len(all_t)})")
    g_t = pits.loc[pits["Green"], "PitSeconds"].dropna()
    ax.hist(g_t, bins=bins, color="#3182bd", edgecolor="black", linewidth=0.4, label=f"Green-flag stops ({len(g_t)})")
    ax.axvline(all_t.median(), color="k", ls="--", lw=1)
    ax.text(all_t.median(), ax.get_ylim()[1] * 0.95, f" median {all_t.median():.1f} s", fontsize=7, va="top")
    ax.set_xlabel("Pit-lane transit time, PitIn to PitOut [s]")
    ax.set_ylabel("Number of stops")
    ax.set_title("(a) Measured pit-lane time")
    ax.legend(frameon=False, loc="upper right", bbox_to_anchor=(1.0, 0.85))

    ax = axes[1]
    d = pits.loc[pits["Green"], "Delta"].replace([np.inf, -np.inf], np.nan).dropna()
    nominal = ctx.cfg["pit_delta"]
    if len(d) >= 2:
        bins = np.linspace(min(d.min(), nominal) - 1, max(d.max(), nominal) + 1, 20)
        ax.hist(d, bins=bins, color="#fdae6b", edgecolor="black", linewidth=0.4)
        ax.axvline(d.median(), color="k", ls="--", lw=1, label=f"Estimated median {d.median():.1f} s")
    ax.axvline(nominal, color="#d62728", lw=1.6, label=f"Nominal $T_{{pit}}$ = {nominal} s")
    ax.set_xlabel("Estimated pit-lane delta [s]")
    ax.set_title(f"(b) Delta vs. neighbouring laps (green-flag, n = {len(d)})")
    ax.legend(frameon=False, loc="upper right")
    fig.suptitle(f"{ctx.cfg['title']} - pit-lane loss", y=1.0, fontsize=9)
    fig.tight_layout()
    pits.to_csv(ctx.out_dir / "fig04_pit_stops.csv", index=False)
    return fig


def fig_weather(ctx):
    w = ctx.weather
    if w is None or w.empty:
        print("  ! no weather data - skipping fig05")
        return None
    t = to_seconds(w["Time"]) / 60.0
    fig, axes = plt.subplots(2, 1, figsize=(7.2, 4.6), sharex=True,
                             gridspec_kw={"height_ratios": [2, 1]})

    ax = axes[0]
    ax.plot(t, w["TrackTemp"], color="#d95f02", lw=1.5, label="Track temperature")
    ax.plot(t, w["AirTemp"], color="#1f78b4", lw=1.3, label="Air temperature")
    med = float(w["TrackTemp"].median())
    ax.axhspan(med - 5, med + 5, color="#d95f02", alpha=0.10,
               label=f"$\\pm$5 °C scenario band (median {med:.1f} °C)")
    if "Rainfall" in w.columns and w["Rainfall"].astype(bool).any():
        ax.fill_between(t, 0, 1, where=w["Rainfall"].astype(bool).values,
                        transform=ax.get_xaxis_transform(), color="#6baed6", alpha=0.3,
                        step="pre", label="Rainfall")
    ax.set_ylabel("Temperature [°C]")
    ax.set_title(
        f"{ctx.cfg['title']} - track {w['TrackTemp'].min():.1f}-{w['TrackTemp'].max():.1f} °C, "
        f"air {w['AirTemp'].min():.1f}-{w['AirTemp'].max():.1f} °C"
    )
    ax.legend(frameon=False, loc="best")

    ax = axes[1]
    l1 = ax.plot(t, w["Humidity"], color="#33a02c", lw=1.2, label="Humidity [%]")
    ax.set_ylabel("Humidity [%]")
    ax.set_xlabel("Session time [min]")
    ax2 = ax.twinx()
    ax2.spines["right"].set_visible(True)
    ax2.grid(False)
    l2 = ax2.plot(t, w["WindSpeed"], color="#6a3d9a", lw=1.0, ls="--", label="Wind speed [m/s]")
    ax2.set_ylabel("Wind speed [m/s]")
    lines = l1 + l2
    ax.legend(lines, [l.get_label() for l in lines], frameon=False, loc="best")
    fig.tight_layout()
    return fig


def fig_stint_timeline(ctx):
    raw, n = ctx.raw, ctx.n_laps
    rows = []
    for d in ctx.args.drivers:
        st = derive_stints(raw, d)
        if st:
            rows.append((f"{d} ({DRIVER_NAME.get(d, d)})", st, False))
        else:
            print(f"  ! driver {d} not found in raw laps")
    for label, st in ctx.extra_strategies:
        total = st[-1]["end"] if st else 0
        if total != n:
            print(f"  ! strategy '{label}' covers {total} laps, expected {n}")
        rows.append((label, st, True))
    if not rows:
        return None

    fig, ax = plt.subplots(figsize=(7.2, 0.62 * len(rows) + 1.5))
    for i, (label, stints, _) in enumerate(rows):
        for k, s in enumerate(stints):
            width = s["end"] - s["start"] + 1
            ax.barh(i, width, left=s["start"] - 1, height=0.6,
                    color=COMPOUND_FILL[s["compound"]], edgecolor="black", linewidth=0.8, zorder=3)
            txt_color = "white" if s["compound"] == "SOFT" else "black"
            ax.text(s["start"] - 1 + width / 2, i, f"{s['compound'][0]} {width}",
                    ha="center", va="center", fontsize=7, color=txt_color, zorder=4)
            if k < len(stints) - 1:
                ax.plot(s["end"], i - 0.42, marker="v", color="black", ms=4, zorder=5)
                ax.text(s["end"], i - 0.52, f"L{s['end']}", ha="center", va="bottom", fontsize=6)
    n_real = sum(1 for r in rows if not r[2])
    if n_real < len(rows):
        ax.axhline(n_real - 0.5, color="grey", ls=":", lw=1)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows])
    ax.set_ylim(len(rows) - 0.4, -0.9)
    ax.set_xlim(0, n)
    ax.set_xticks(range(0, n + 1, 5))
    ax.set_xlabel("Lap")
    ax.grid(axis="y", visible=False)
    ax.set_title(f"{ctx.cfg['title']} - stint timeline (v = pit-in lap)")
    ax.legend(handles=compound_legend_handles(), loc="upper center",
              bbox_to_anchor=(0.5, -0.22), ncol=3, frameon=False)
    fig.tight_layout()
    return fig


def fig_laptime_progression(ctx):
    df, raw, n = ctx.clean_an, ctx.raw, ctx.n_laps
    drivers = [d for d in ctx.args.drivers if d in set(df["Driver"])]
    if not drivers:
        print("  ! none of the requested drivers have clean laps - skipping fig07")
        return None
    fig, axes = plt.subplots(2, 1, figsize=(7.2, 5.2), sharex=True)

    share = raw.groupby("LapNumber")["TrackStatusS"].apply(lambda s: (s != "1").mean())
    bad_laps = share[share > 0.5].index
    for ax in axes:
        for lap in bad_laps:
            ax.axvspan(lap - 0.5, lap + 0.5, color="grey", alpha=0.15, lw=0)

    cmap = plt.get_cmap("tab10")
    series = [
        ("LapTimeSeconds", "(a) Observed lap time, green-flag laps [s]"),
        ("LapTimeIsolatedSeconds", "(b) Corrected lap time (fuel + track rubber removed) [s]"),
    ]
    all_vals = []
    for k, drv in enumerate(drivers):
        color, ls = DRIVER_STYLE.get(drv, (cmap(k), "-"))
        d = df[df["Driver"] == drv].copy()
        d["LapNumber"] = d["LapNumber"].astype(int)
        pit_laps = [s["end"] for s in derive_stints(raw, drv)[:-1]]
        for ax, (col, _) in zip(axes, series):
            s = d.groupby("LapNumber")[col].mean().reindex(range(2, n + 1))
            ax.plot(s.index, s.values, color=color, ls=ls, lw=1.1, marker="o", ms=2.2,
                    label=f"{drv} ({DRIVER_NAME.get(drv, drv)})")
            for pl in pit_laps:
                ax.axvline(pl, color=color, ls=":", lw=0.9, alpha=0.7)
            all_vals.extend(s.dropna().tolist())

    if all_vals:
        lo, hi = np.percentile(all_vals, [0.5, 99.5])
        pad = 0.08 * (hi - lo)
        for ax in axes:
            ax.set_ylim(lo - pad, hi + pad)
    for ax, (_, title) in zip(axes, series):
        ax.set_title(title, loc="left")
        ax.set_ylabel("Lap time [s]")
    axes[1].set_xlabel("Lap number")
    axes[1].set_xlim(1, n)

    handles, labels = axes[0].get_legend_handles_labels()
    handles.append(Line2D([], [], color="black", ls=":", lw=0.9))
    labels.append("Pit-in lap")
    if len(bad_laps):
        handles.append(Patch(facecolor="grey", alpha=0.3))
        labels.append("Non-green laps (yellow / SC / VSC)")
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.legend(handles, labels, frameon=False, ncol=3, loc="lower center")
    return fig


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def parse_args():
    p = argparse.ArgumentParser(description="Generate TV2 data-visualization figures.")
    p.add_argument("--circuit", default="monza", choices=sorted(CIRCUITS))
    p.add_argument("--data-dir", default=str(Path(__file__).resolve().parent),
                   help="Folder that contains <circuit>_2023/ (default: this script's folder)")
    p.add_argument("--out-dir", default=None, help="Output folder (default: <data-dir>/figures/<circuit>)")
    p.add_argument("--formats", nargs="+", default=["png"], help="e.g. png pdf svg")
    p.add_argument("--drivers", nargs="+", default=["VER", "SAI", "PER"])
    p.add_argument("--strategy", action="append", default=[],
                   help='Extra row for fig06, e.g. "AGA=M:20,H:33" (repeatable)')
    p.add_argument("--keep-outlaps", action="store_true",
                   help="Do not exclude out-laps from fig03 / fig07")
    p.add_argument("--debug", action="store_true", help="Print full tracebacks")
    return p.parse_args()


def main():
    args = parse_args()
    circuit = args.circuit.lower()
    cfg = CIRCUITS[circuit]
    data_dir = Path(args.data_dir).resolve()
    folder = data_dir / f"{circuit}_2023"
    out_dir = Path(args.out_dir) if args.out_dir else data_dir / "figures" / circuit
    out_dir.mkdir(parents=True, exist_ok=True)

    raw_path = folder / "raw_laps.parquet"
    clean_path = folder / "clean_laps.parquet"
    weather_path = folder / "weather_telemetry.parquet"
    if not raw_path.exists():
        sys.exit(f"Missing {raw_path} - run collector.py for this circuit first.")
    if not clean_path.exists():
        sys.exit(f"Missing {clean_path} - run cleaner.py first.")

    raw = pd.read_parquet(raw_path)
    for col in ("Driver", "LapNumber", "LapTime", "TrackStatus"):
        if col not in raw.columns:
            sys.exit(f"raw_laps.parquet is missing required column '{col}'")
    raw = prepare_raw(raw)
    n_laps = cfg["n_laps"] or int(raw["LapNumber"].max())
    clean = prepare_clean(pd.read_parquet(clean_path), raw, cfg, n_laps)
    clean_an = clean if args.keep_outlaps else clean[~clean["IsOutLap"]].copy()

    weather = None
    if weather_path.exists():
        weather = pd.read_parquet(weather_path)
    else:
        print(f"[info] {weather_path.name} not found - fig05 will be skipped")

    extra = []
    for spec in args.strategy:
        label, _, body = spec.partition("=")
        if not body:
            sys.exit(f'Bad --strategy "{spec}" (expected LABEL=M:20,H:33)')
        extra.append((label.strip(), parse_strategy(body)))

    ctx = SimpleNamespace(
        args=args, cfg=cfg, raw=raw, clean=clean, clean_an=clean_an,
        weather=weather, out_dir=out_dir, n_laps=n_laps, extra_strategies=extra,
    )

    print(f"{cfg['title']}: {len(raw)} raw laps, {len(clean)} clean laps "
          f"({int(clean['IsOutLap'].sum())} out-laps flagged)")

    figures = [
        ("fig01_cleaning_before_after", fig_cleaning_before_after),
        ("fig02_filter_funnel", fig_filter_funnel),
        ("fig03_fuel_track_correction", fig_correction_effect),
        ("fig04_pit_lane_delta", fig_pit_lane_delta),
        ("fig05_weather_telemetry", fig_weather),
        ("fig06_stint_timeline", fig_stint_timeline),
        ("fig07_laptime_progression", fig_laptime_progression),
    ]
    saved = []
    for name, fn in figures:
        print(f"[{name}]")
        try:
            fig = fn(ctx)
            if fig is None:
                print("  skipped")
                continue
            for fmt in args.formats:
                path = out_dir / f"{name}.{fmt}"
                fig.savefig(path, dpi=300, bbox_inches="tight")
                saved.append(path)
            plt.close(fig)
        except Exception as exc:  # keep going so one bad figure does not block the rest
            print(f"  FAILED: {type(exc).__name__}: {exc}")
            if args.debug:
                traceback.print_exc()

    print(f"\nSaved {len(saved)} files to {out_dir}")
    for p in saved:
        print("  ", p.name)


if __name__ == "__main__":
    main()
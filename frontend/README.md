# APEX frontend

React 19 + TypeScript + Vite, with no chart library and no accounts or submitted-code execution. All API requests use the same origin and snake_case JSON.

## Build and validate

```sh
cd frontend
npm ci
npm test
npm run typecheck
npm run build
```

The Python launcher serves `dist/` from its reported loopback URL. Do not run a replacement server to update an already running GUI. A Vite development proxy is available with `npm run dev` when explicitly needed; it targets backend port 8000.

## UI styling

The interface uses a **Swiss Technical Instrument** palette (`#F6F6F3` warm off-white shell, `#FFFFFF` panels/controls, `#E2E2DC` 1px hairline borders, `#141413` primary carbon ink, restrained `#D63A24` vermilion signal accent, and `#16181C` matte 2D track viewport). `src/styles.css` owns shared tokens, controls, forms, tables and charts. `src/viewer.css` owns the 44px shell, 2-pane Race Viewer workbench, unified 370px inspector rail, session drawers and campaign layouts. Keep page styles in these sections rather than adding another override stylesheet.

UI motion is limited to short opacity fades and color transitions. The `prefers-reduced-motion` setting disables these effects. The F1 logo is bundled under `public/images/`, and fonts gracefully fall back to system sans/monospace when offline. See the bundled third-party notices for attribution.

## Three primary pages

- **Race Viewer:** a 44px session sub-header with one primary **Run simulation** action, a full-viewport matte `#16181C` 2D Track Canvas with flush 48px playback bar, and a unified 370px right inspector rail switching cleanly between **Setup** (1-click presets, circuit, laps, temperature, Ghost/Arena, Safety Car toggle, inline candidates) and **Timing & Telemetry** (live classification, Pirelli tyre indicators, stint breakdown bars, and car inspector). Completed simulations play automatically; saved replay headers and bounded nearby frame chunks load on demand. Advanced optimizer/physics parameters, model/map configuration, custom geometry imports, presets and raw recorded tables live in a modal drawer. Recorded car settings are read-only; the explicit **Next run** tab edits future inputs only.
- **Analysis:** run/cohort/treatment-safe plots, configurable raw tables, lap/stint/event/generation records, model provenance, JSON/CSV/Parquet exports and server SVG/PNG plots. Raw-time comparisons are restricted to one comparable cohort, with distinct treatments never pooled just by solver. Failed/missing/invalid records remain visible. Total runtime and optimizer runtime have separate labels.
- **Full Experiments:** bounded end-to-end campaign presets, stage/cost preview, local execution/cancel/resume, stage links into Analysis, report JSON, and downloadable offline Kaggle kits. A custom experiment matrix remains available as a secondary tab. Kaggle preparation does **not** authenticate, connect accounts, submit jobs, store credentials, or rotate accounts; no credential fields exist.

## Replay and scientific limits

The browser only interpolates continuous recorded states using actual timestamps and shortest heading arcs. Discrete lap/status/compound transitions remain recorded. Finished/DNF cars freeze. Wrapped `progress_m` is held over lap boundaries because the pure sampler does not receive track length; continuous `total_progress_m` and positions interpolate. Race outcomes are engine-owned. Live estimated gaps are marked `≈`; same-checkpoint deltas use `CP`.

Circuit outlines have source provenance but exact centerlines, start location and direction remain unverified. Widths, pit paths, racing lines and reduced-order dynamics are estimates, not a calibrated F1 digital twin. Analytical time coefficients are not silently treated as physical grip parameters. No placeholder measurements are used when APIs are offline.

The rounded vehicle drawing is adapted from the inspected MIT TrafficJudge `drawVehicleBody`; full attribution is in `public/THIRD_PARTY_NOTICES.txt` and a source comment. No authentication, contest, Supabase, or monolithic application subsystem is copied.

## Tests and browser checks

Pure tests cover timestamp interpolation, clock boundaries/end/reset, heading/lap wrap, terminal freezes, ID matching, bounded trail windows, safe portable setup imports, cohort/treatment isolation, metric units, lap duration semantics and vehicle heading orientation. Browser integration is exercised by the Lead against the managed backend (desktop/mobile, actual simulations, batches, drawer interactions, archived lazy seeking, and campaign controls as the backend becomes available).

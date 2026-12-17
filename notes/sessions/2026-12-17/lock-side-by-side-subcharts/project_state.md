# Project State - lock-side-by-side-subcharts

- `ACTIVE_SESSION`: `notes/sessions/2026-12-17/lock-side-by-side-subcharts`
- `BASE_COMMIT`: `ee7c698 feat: upgrade incremental chart kernel, readability, and remove alert bar`

## Completed in Current Session
1. Updated `.sub-charts-grid` in `static/app.css` to permanently use `grid-template-columns: minmax(0, 1fr) minmax(0, 1fr)` (always 2 side-by-side sub-charts below the main chart), set `.top-grid` side-by-side breakpoint back to `900px`, and tightened chart heights (`320px`/`235px`) to preserve single-screen cockpit ergonomics.
2. Added `hideOverlap: true` and `margin: 8` on `xAxis.axisLabel` inside `static/js/chart_line_kernel.js` (`grid: { left: 54, right: 32, top: 34, bottom: 28 }`) so `12px` labels fit cleanly inside narrow side-by-side sub-charts, and bumped `?v=20261217c/d` cache tags.
3. Replaced fixed pixel chart heights with `min-height: 100vh` flex-fill viewport layout (`flex: 1.55 1 0px` vs `1 1 0px`, `height: 0` + proportional `min-height` floors `318px`/`226px` and `262px`/`160px`, `grid-template-rows: minmax(0, 1fr)`) so Main/Sub charts maintain a fixed proportional height ratio across portrait and desktop viewports with zero bottom dead space or header overflow.
4. Compacted `.top-grid` (`760px` side-by-side `3.2fr:8.8fr`, tight single-line `.ctrl-row`/`.ctrl-bottom`) and extracted replay calendar rules into `static/calendar.css` (keeping `static/app.css` at `~318` lines `< 400`). Elevated KPI card height (`clamp(92px, 10vh, 114px)`), increased values to `18.5-29px` bold (`kpi-val-pair` `15.5-25px`), boosted chart X/Y labels to `13.5px` semi-bold sans-serif (`#f4f4f5` / `#fde047`), and bumped `?v=20261217g` cache tags.
5. Synced `docs/SOP/L4_FRONTEND.md` and updated regression assertions in `tests/test_api_and_sse.py`.

## Pending Work
- Run V2 non-empty-run check, final `pytest`, `ruff`, `validate_session.ps1 -Strict`, and live Chromium verification at desktop (`1280x800`), quadrant look (`920x950`), and narrow portrait (`680x1100`) viewports.
- Transcribe full Tencent Cloud Redis AOF history into `data/archive/YYYY-MM-DD.json.gz` once downloaded.

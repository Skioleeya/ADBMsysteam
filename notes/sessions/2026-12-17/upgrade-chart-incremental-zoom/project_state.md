# Project State - upgrade-chart-incremental-zoom

- `ACTIVE_SESSION`: `notes/sessions/2026-12-17/upgrade-chart-incremental-zoom`
- `BASE_COMMIT`: `ad950c1 feat: add dark replay calendar date picker`

## Completed in Current Session
1. Created shared incremental line-chart module `static/js/chart_line_kernel.js`, inside-only horizontal `dataZoom` lock, hover-freeze buffer across charts, and fixed main-chart bidirectional minute bar stacking (`stack: "breadth"`, `z: 10`).
2. Upgraded readability and secondary-monitor layout (`static/app.css`, `static/js/kpi_panel.js`, `static/js/chart_structure.js`, `static/js/chart_line_kernel.js`): raised UI/control baseline to `13px`, ECharts axes/legends to `12px` (tooltip `13px`), kept single-row `8`-card KPI layout with enlarged typography (`11.5–13.5px` / `16–23px` / `11–13px`), directional top-accent tones (`kpi-tone-up` / `kpi-tone-down` / `kpi-tone-warn`) & change flash (`kpi-cell-changed`), `1240px`/`1280px` stacking breakpoints, and `GRID_TOP = 58` legend clearance.
3. Removed the `#alertBar` (`最近告警`) banner & tag list across `static/index.html`, `static/app.css`, `static/js/kpi_panel.js`, and `static/js/state_store.js` while retaining `BM 阈值` chart lines and sound alert beep.
4. Synced `docs/SOP/L4_FRONTEND.md`, added regression checks in `tests/test_api_and_sse.py`, and kept all repository files `< 400` lines.

## Pending Work
- Run final pytest, ruff, `validate_session.ps1 -Strict`, and refresh live preview browser check.
- Transcribe full Tencent Cloud Redis AOF history into `data/archive/YYYY-MM-DD.json.gz` once downloaded.

# Session Handoff - lock-side-by-side-subcharts

VALIDATION-COMMAND: powershell -ExecutionPolicy Bypass -File scripts/validate_session.ps1 -Strict
VALIDATION-RESULT: PASS

## Technical Debt Summary
DEBT-NEW: 0
DEBT-CLOSED: 0
DEBT-DELTA: 0

## SOP Sync
Updated:
- `docs/SOP/L4_FRONTEND.md`

## Scope Summary
- Locked `.sub-charts-grid` in `static/app.css` to permanent 2-column side-by-side layout with `grid-template-rows: minmax(0, 1fr)`, restored `900px` `.top-grid` breakpoint, and enforced `flex: 1.55 1 0px` vs `1 1 0px` (`0px` flex-basis + `height: 0` + proportional `min-height` floors) inside `.page-shell` (`min-height: 100vh`) so main and sub-charts keep a fixed ratio without bottom dead zone.
- Compacted `.top-grid` (`760px` breakpoint, `3.2fr:8.8fr`, tight 2-line `.ctrl-card`), extracted `static/calendar.css` for R1/R2 hygiene, raised single-row `8` KPI card heights (`92-114px`) with `18.5-29px` bold values (`15.5-25px` pair) and `13.5px` semi-bold chart axis labels, and bumped `?v=20261217g` cache tags.

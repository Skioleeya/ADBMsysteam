# Session Project State
SESSION_PATH: notes/sessions/2026-12-24/kpi-cqi-scaling
OWNER: platform/frontend
CREATED_AT: 2026-12-24T12:29:07.7154464-05:00
SUMMARY:
- Replaced KPI horizontal-scroll grid (`minmax(68px, 1fr)` + `overflow-x: auto` + `vw` clamps) with CSS Container Query proportional scaling (`container-type: inline-size`, `repeat(8, minmax(0, 1fr))`, `overflow: hidden`, `cqi` typography/padding) in `static/app.css`.
- Switched `.page-shell` to `height: 100dvh; overflow-x: clip;` with `@media (max-height: 620px)` fallback and lowered chart min-heights (`170px`/`120px` main, `125px`/`80px` sub).
- Compacted `.brand-card` into a single row and hid `.brand-subtitle` under `@media (max-width: 759px)` (keeping desktop `>= 760px` unchanged).
- Bumped cache-busting query string in `static/index.html` to `/static/app.css?v=20261224c`, synced `docs/SOP/L4_FRONTEND.md`, and updated `tests/test_api_and_sse.py`.

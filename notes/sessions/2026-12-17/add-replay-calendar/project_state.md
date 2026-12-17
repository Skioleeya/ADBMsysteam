# Project State - add-replay-calendar

- `ACTIVE_SESSION`: `notes/sessions/2026-12-17/add-replay-calendar`
- `BASE_COMMIT`: `8d046c1 chore: remove non-business planning and c3 research files`

## Completed in Current Session
1. Created native zero-dependency ES module `static/js/archive_calendar.js` rendering a dark-theme monthly grid popover (`日–六`, month prev/next arrows, outside-click & Escape close, latest-date quick jump) that only enables and highlights archived trading days returned by `GET /api/archives`.
2. Replaced `<select id="archiveSelect">` in `static/index.html` with `#archiveDateBtn` / `#archiveDateLabel` / `#archiveCalendarPopover`, added matching styles in `static/app.css`, and wired `createArchiveCalendar` inside `static/js/boot.js`.
3. Updated `docs/SOP/L4_FRONTEND.md` and added calendar/archives endpoint assertions in `tests/test_api_and_sse.py` without modifying any backend `app/` or `config/` files.

## Pending Work
- Complete `pytest`, `ruff`, V2 non-empty-run verification, `validate_session.ps1 -Strict`, and live local browser check of the replay calendar UI.
- Transcribe full Tencent Cloud Redis AOF history into `data/archive/YYYY-MM-DD.json.gz` once downloaded.

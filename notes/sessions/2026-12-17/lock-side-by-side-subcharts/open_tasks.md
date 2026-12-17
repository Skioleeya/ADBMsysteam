# Open Tasks - lock-side-by-side-subcharts

- [x] Lock `.sub-charts-grid` to permanent 2 side-by-side columns and compact `.top-grid` (`900px`) in `static/app.css`.
- [x] Add `hideOverlap` X-axis protection in `chart_line_kernel.js` and bump `?v=20261217b` tags.
- [x] Update `docs/SOP/L4_FRONTEND.md` and `tests/test_api_and_sse.py`.
- [x] Enforce `1.55:1` fixed main/sub-chart flex/min-height proportion (`0px` basis + `grid-template-rows: minmax(0, 1fr)`), enlarge single-row KPI fonts, and upgrade chart axes to `13.5px` semi-bold labels.
- [ ] Run V2 non-empty-run check, final pytest, ruff, `validate_session.ps1 -Strict`, and browser verification across desktop/portrait viewports.
- [ ] Transcribe full Tencent Cloud Redis AOF history into `data/archive/YYYY-MM-DD.json.gz` once downloaded.

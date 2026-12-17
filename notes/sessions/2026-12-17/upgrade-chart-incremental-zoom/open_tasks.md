# Open Tasks - upgrade-chart-incremental-zoom

- [x] Extract shared incremental line-chart kernel `static/js/chart_line_kernel.js` and slim down `chart_bm.js` / `chart_advdec.js`.
- [x] Implement inside-only horizontal `dataZoom` lock, `state_store.js` delta kinds, `stack: "breadth"` bar alignment, and hover-freeze flush.
- [x] Update `docs/SOP/L4_FRONTEND.md` and `tests/test_api_and_sse.py`.
- [x] Run live browser interactive & visual checks (zoom lock, hover freeze, slider removed, aligned minute bars).
- [x] Run V2 non-empty-run check, final pytest, ruff, and `validate_session.ps1 -Strict`.
- [ ] Transcribe full Tencent Cloud Redis AOF history into `data/archive/YYYY-MM-DD.json.gz` once downloaded.

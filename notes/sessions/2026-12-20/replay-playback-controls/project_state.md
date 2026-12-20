# Session Project State
SESSION_PATH: notes/sessions/2026-12-20/replay-playback-controls
OWNER: platform/frontend
CREATED_AT: 2026-12-20T01:42:16.4595424-05:00
SUMMARY:
- Added replay-only dynamic playback strip (`#replayControlBar` in `static/index.html`, `.replay-bar` styles in `static/app.css`), hidden in live mode and revealed upon clicking `回测`.
- Implemented dedicated `static/js/replay_player.js` (`▶ 播放/⏸ 暂停`, `⏭ +1`, `↺ 从头`, `全天`, range time scrubber, `1x/5x/20x/60x` speed presets) paired with `applyReplaySlice` & `appendReplayTicks` in `static/js/state_store.js` and `boot.js` (`?v=20261220a`).
- Synced `docs/SOP/L4_FRONTEND.md` and added replay control assertions in `tests/test_api_and_sse.py`.

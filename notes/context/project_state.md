# Project State
ACTIVE_SESSION: notes/sessions/2026-12-20/replay-playback-controls
LAST_UPDATED: 2026-12-20T01:45:00-05:00
SUMMARY:
- Local history up to `9c0d310` (`d2dad14` on remote `adbm`) includes v2 1C1G runtime, replay calendar, incremental chart kernel, `1.55:1` cockpit layout, compact topbar, enlarged KPI strip, and `auth_enabled: true`.
- Implemented `app/L1_infra/redis_resp_reader.py`, `app/L1_infra/redis_rdb_reader.py`, `scripts/transcribe_redis_history.py`, and `tests/test_redis_transcriber.py`; transcribed 1,930,726 records across 245 trading days (`2025-12-30`..`2026-12-18`, 1,143,967 5s ticks, 13.07 MB) into `data/archive/*.json.gz`.
- Added replay-only dynamic playback bar (`#replayControlBar`, `static/js/replay_player.js`, play/pause/+1/restart/scrubber/`1x-60x`, hidden in live mode) wired cleanly to `state_store.js` & `boot.js` (`?v=20261220a`).




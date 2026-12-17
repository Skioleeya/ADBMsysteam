# L2 SERVICE & STATE MACHINE SOP

- `SessionStateMachine` manages `IDLE`, `WAKING`, `LIVE`, `STALE`, `CLOSING`, `CLOSED`, `HOLIDAY`, and `HALTED` anchored to `America/New_York`.
- `DayBuffer` holds only the active trading day's `5s` base ticks in memory for `O(1)` `Δ5M` (`300s`) lookup and `5s/30s/60s` window aggregation.
- `CollectOrchestrator` communicates upward strictly through injected `on_tick` and `on_status` callbacks (R4).
- Admin credential hot-update (`hot_update_credentials`) MUST probe upstream before persisting secrets and transitioning `HALTED` back to active state.

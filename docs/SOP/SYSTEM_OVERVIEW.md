# SYSTEM OVERVIEW (v2 1C 1G Single-Process Architecture)

## Goal
Operate US equity intraday market breadth monitoring (`5s` base grid, `5s/30s/60s` tiers) reliably inside a `1C 1G` Linux host using a single `FastAPI + Uvicorn (--workers 1)` process without Redis, Dash, Plotly, or pandas.

## Layer Map (`L3_api -> L2_service -> L1_infra -> L0_domain`)
- `L0_domain` (`app/L0_domain/*`): Pure dataclasses (`RawTick`, `WindowTick`), BM/ratio/`Δ5M` formulas, normalized ratio `Regime` (`(adv-dec)/(adv+dec)`), snapshot-reset filter, and `5s/30s/60s` aggregation.
- `L1_infra` (`app/L1_infra/*`): Strict independent YAML `config_loader`, `secrets_store` (`longbridge.secret.json` & `auth.secret.json`), `LongbridgeClient`, `UsTradingCalendar` (`holidays.US`), `SqliteTickRepository` (WAL), and `.json.gz` archive I/O.
- `L2_service` (`app/L2_service/*`): `SessionStateMachine`, `CollectOrchestrator`, `DayBuffer`, `Broadcaster`, and `ArchiveJob`.
- `L3_api` (`app/L3_api/*`) + `static/`: FastAPI composition root, REST endpoints (`/api/health`, `/api/archives`, `/api/archive/{date}`, `/api/admin/credentials`), SSE `/api/stream?tier=`, PBKDF2+HMAC session cookie auth, and vanilla ES Module + local ECharts UI.

## Mandatory Flow
1. Initialize session via `scripts/new_session.ps1`.
2. Enforce `L3 -> L2 -> L1 -> L0` boundaries in `scripts/policy/layer_boundary_rules.json`.
3. Run `scripts/test/run_pytest.ps1` and `ruff check app tests`.
4. Run `scripts/validate_session.ps1 -Strict` before handoff.

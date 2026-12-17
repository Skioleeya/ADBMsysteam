# Session Handoff - hard-cutover-v2

VALIDATION-COMMAND: powershell -ExecutionPolicy Bypass -File scripts/validate_session.ps1 -Strict
VALIDATION-RESULT: PASS

## Technical Debt Summary
DEBT-NEW: 0
DEBT-CLOSED: 23
DEBT-DELTA: -23

## SOP Sync
Updated all 6 SOP documents for the `v2` hard cutover:
- `docs/SOP/SYSTEM_OVERVIEW.md`
- `docs/SOP/L0_DATA_FEED.md`
- `docs/SOP/L1_LOCAL_COMPUTATION.md`
- `docs/SOP/L2_DECISION_ANALYSIS.md`
- `docs/SOP/L3_OUTPUT_ASSEMBLY.md`
- `docs/SOP/L4_FRONTEND.md`

## Scope Summary
- Savepoint commit prior to deletion: `e5c2d07`
- Credentials extracted to gitignored `config/longbridge.secret.json` (15 header keys; excluded from Git).
- Legacy `get_data/`, `monitor/`, `Redis/` (both `.aof` files deleted), `systemd/`, and legacy root scripts/docs removed.
- Policy rules switched to `app/L0_domain` -> `app/L1_infra` -> `app/L2_service` -> `app/L3_api`; `scripts/policy/known_policy_violations.json` cleared (`[]`, closing 23 legacy entries).
- Deferred: Tencent Cloud Redis AOF transcription into `data/archive/YYYY-MM-DD.json.gz` after user downloads complete history.

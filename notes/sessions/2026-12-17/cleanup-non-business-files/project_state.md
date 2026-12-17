# Project State - cleanup-non-business-files

- `ACTIVE_SESSION`: `notes/sessions/2026-12-17/cleanup-non-business-files`
- `SAVEPOINT_COMMIT`: `75d8136 chore: hard cutover legacy code and update v2 governance`

## Completed in Current Session
1. Created local Git savepoint commit `75d8136` preserving the `hard-cutover-v2` state prior to deleting additional files (keeping `config/longbridge.secret.json` gitignored).
2. Removed user-approved Group A paths: `.cursor/`, `.sisyphus/`, `.agent/`, `openspec/` (and removed the obsolete `OPENSPEC` header block from `AGENTS.md`).
3. Removed user-approved Group B paths: `notes/migration/`, `scripts/analyze_c3_aof_range.py`, `scripts/compute_c3_normalization_from_aof.py`.
4. Preserved `app/*`, `config/*`, `static/*`, `deploy/*`, `tests/*`, `docs/SOP/*`, `notes/context/*`, `notes/sessions/*`, and `v2` governance/ops scripts.

## Pending Work
- Run `scripts/test/run_pytest.ps1`, `ruff check`, V2 non-empty-run check, and `scripts/validate_session.ps1 -Strict`.
- Transcribe full Tencent Cloud Redis AOF history into `data/archive/YYYY-MM-DD.json.gz` once downloaded.

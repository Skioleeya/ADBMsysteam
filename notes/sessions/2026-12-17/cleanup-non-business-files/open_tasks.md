# Open Tasks - cleanup-non-business-files

- [x] Commit local Git savepoint `75d8136` before removing Group A and Group B files.
- [x] Delete Group A (`.cursor/`, `.sisyphus/`, `.agent/`, `openspec/`) and clean `AGENTS.md` OpenSpec header.
- [x] Delete Group B (`notes/migration/`, `scripts/analyze_c3_aof_range.py`, `scripts/compute_c3_normalization_from_aof.py`).
- [x] Run pytest, ruff, V2 non-empty-run check, and `scripts/validate_session.ps1 -Strict`.
- [ ] Transcribe full Tencent Cloud Redis AOF history into `data/archive/YYYY-MM-DD.json.gz` once downloaded.

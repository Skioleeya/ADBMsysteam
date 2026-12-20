# Session Open Tasks
- [x] Implement `app/L1_infra/redis_resp_reader.py`, `app/L1_infra/redis_rdb_reader.py`, `scripts/transcribe_redis_history.py`, and `tests/test_redis_transcriber.py`.
- [x] Run full parity transcription (`dump.rdb` vs `appendonly.aof`) and verify all 245 `data/archive/YYYY-MM-DD.json.gz` archives across `5s/30s/60s`.
- [x] Sync `docs/SOP/L1_LOCAL_COMPUTATION.md`, run V2 non-empty-run check, pytest, ruff, and `validate_session.ps1 -Strict`.
- [ ] User will manually remove root `appendonly.aof` and `dump.rdb`.
- [ ] Follow-up candidate (out of scope here): exclude US bank-only holidays (`Columbus Day`, `Veterans Day`) in `UsTradingCalendar`.

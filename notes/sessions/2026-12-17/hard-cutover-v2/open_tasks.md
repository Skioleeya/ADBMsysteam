# Open Tasks - hard-cutover-v2

- [x] Extract Longbridge credentials from `get_data/get_data.env` into gitignored `config/longbridge.secret.json` (non-committed).
- [x] Create local Git `v2` savepoint commit (`e5c2d07`).
- [x] Permanently remove legacy `get_data/`, `monitor/`, `Redis/` (with both `.aof` files), `systemd/`, and legacy root scripts/docs while preserving `notes/migration/c3_aof/*` and `scripts/*c3*`.
- [x] Update `scripts/policy/layer_boundary_rules.json`, `scripts/policy/known_policy_violations.json` (`[]`), `scripts/test/run_pytest.ps1`, `scripts/validate_session.ps1`, and all 6 `docs/SOP/*.md` files.
- [x] Run pytest, ruff, V2 non-empty-run check, and `scripts/validate_session.ps1 -Strict`.
- [ ] Transcribe full Tencent Cloud Redis AOF history into `data/archive/YYYY-MM-DD.json.gz` once downloaded.

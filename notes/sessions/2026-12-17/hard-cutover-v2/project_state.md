# Project State - hard-cutover-v2

- `ACTIVE_SESSION`: `notes/sessions/2026-12-17/hard-cutover-v2`
- `SAVEPOINT_COMMIT`: `e5c2d07 chore: savepoint v2 1c1g runtime before hard cutover`
- `ARCHITECTURE`: `v2` 1C 1G runtime (`app/L0_domain` -> `app/L1_infra` -> `app/L2_service` -> `app/L3_api`, `config/*.yaml`, `static/`, `deploy/`, `tests/`, `scripts/`), zero Redis dependency.

## Completed in Current Session
1. Extracted 15 Longbridge auth header keys (`account-channel`, `authorization`, `cookie`, `x-api-key`, `x-api-signature`, `x-app-id`, `x-application-build`, `x-application-version`, `x-bundle-id`, `x-device-id`, `x-engine-version`, `x-platform`, `x-request-id`, `x-target-aaid`, `x-timestamp`) from `get_data/get_data.env` into gitignored `config/longbridge.secret.json` (no raw secret values committed or logged).
2. Committed local `v2` savepoint `e5c2d07` prior to legacy removal.
3. Permanently removed legacy runtime directories (`get_data/`, `monitor/`, `Redis/` including both `.aof` files and `redis-server.exe`, `systemd/`, `__pycache__/`) and legacy root scripts/docs (`start_system_cloud.py`, `deploy.sh`, `cloud_deploy_oneclick.sh`, `cloud_setup.sh`, `verify_cloud_deployment.sh`, `verify_local_cloud_files.py`, `systemdmarket_auto_starter.service`, `environment.env`, `README_启动方式.md`, `DEPLOYMENT.md`, `implementation_plan.md`, `操作流程.txt`).
4. Retained C3 historical research workspace artifacts (`notes/migration/c3_aof/*`, `scripts/analyze_c3_aof_range.py`, `scripts/compute_c3_normalization_from_aof.py`).
5. Rewrote `scripts/policy/layer_boundary_rules.json` for `app/` strict layering, cleared `scripts/policy/known_policy_violations.json` to `[]` (23 legacy violations closed), updated `scripts/test/run_pytest.ps1` and `scripts/validate_session.ps1`, and synced all 6 `docs/SOP/*.md` files.

## Pending Work
- Transcribe full Tencent Cloud Redis AOF history into `data/archive/YYYY-MM-DD.json.gz` once the user downloads complete history.
- Complete strict validation, test suite, lint, and V2 non-empty-run verification for `hard-cutover-v2`.

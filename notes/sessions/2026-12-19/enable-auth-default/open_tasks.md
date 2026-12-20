# Session Open Tasks
- [x] Update `config/server.yaml` (`auth_enabled: true`) and initialize local gitignored `config/auth.secret.json`.
- [x] Add regression assertion in `tests/test_config_loader.py` and sync `docs/SOP/L3_OUTPUT_ASSEMBLY.md`.
- [x] Run V2 non-empty-run check, real-config login verification, pytest, ruff, and `validate_session.ps1 -Strict`.
- [ ] On each cloud host after clone/pull, run `python scripts/init_secrets.py auth` once before starting service.

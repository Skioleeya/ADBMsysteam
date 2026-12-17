# L1 INFRASTRUCTURE & STORAGE SOP

- `config/*.yaml` files MUST remain independent and self-contained (R5); missing or invalid keys fail fast with `ConfigError`.
- SQLite WAL (`data/us_breadth.db`) is the single intraday hot store for `5s` `RawTick` records (`up5`, `up3_5`, `up0_3`, `down0_3`, `down3_5`, `down5`, `flat`).
- Completed trading days are atomically exported to `data/archive/YYYY-MM-DD.json.gz` before pruning older hot rows beyond `retain_hot_days`.
- Longbridge and auth secrets are isolated in `*.secret.json` (`0600`, gitignored) via `secrets_store.py`.

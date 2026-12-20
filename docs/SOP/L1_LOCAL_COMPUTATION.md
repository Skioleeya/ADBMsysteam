# L1 INFRASTRUCTURE & STORAGE SOP

- `config/*.yaml` files MUST remain independent and self-contained (R5); missing or invalid keys fail fast with `ConfigError`.
- SQLite WAL (`data/us_breadth.db`) is the single intraday hot store for `5s` `RawTick` records (`up5`, `up3_5`, `up0_3`, `down0_3`, `down3_5`, `down5`, `flat`).
- Completed trading days are atomically exported to `data/archive/YYYY-MM-DD.json.gz` before pruning older hot rows beyond `retain_hot_days`.
- Legacy Redis RDB (`dump.rdb`) and hybrid RDB+RESP (`appendonly.aof`) history can be losslessly transcribed into 5s-aligned `YYYY-MM-DD.json.gz` archives via `app/L1_infra/redis_rdb_reader.py` and `scripts/transcribe_redis_history.py`.
- `UsTradingCalendar` uses `holidays.financial_holidays("NYSE")` (no `pandas` dependency) plus standard 13:00 ET early-close rules, so Columbus Day and Veterans Day remain trading sessions while observed exchange closures are respected.
- Longbridge and auth secrets are isolated in `*.secret.json` (`0600`, gitignored) via `secrets_store.py`.

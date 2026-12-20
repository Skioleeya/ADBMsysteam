# Session Handoff
ACTIVE-SESSION: notes/sessions/2026-12-20/align-nyse-calendar
VALIDATION-COMMAND: powershell -ExecutionPolicy Bypass -File scripts/validate_session.ps1 -Strict
VALIDATION-RESULT: PASS
SOP-SYNC:
- `docs/SOP/L1_LOCAL_COMPUTATION.md`
DEBT-NEW: 0
DEBT-CLOSED: 0
DEBT-DELTA: 0

## Latest Summary
- Aligned `UsTradingCalendar` (`app/L1_infra/trading_calendar.py`) to `holidays.financial_holidays("NYSE")` with zero new dependencies.
- Verified with `pytest` (19 passed), `ruff`, V2 non-empty break check (`BROKEN_RC=1`), and `validate_session.ps1 -Strict`.

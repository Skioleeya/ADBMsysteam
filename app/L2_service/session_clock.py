from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.L1_infra.trading_calendar import CalendarDaySchedule

SessionState = Literal[
    "IDLE",
    "WAKING",
    "LIVE",
    "STALE",
    "CLOSING",
    "CLOSED",
    "HOLIDAY",
    "HALTED",
]

CLOSING_STALL_GRACE_SEC = 300


@dataclass(frozen=True)
class ClockTimingPolicy:
    base_interval_sec: int
    wake_lead_sec: int
    close_final_delay_sec: int
    stale_after_failures: int


def next_aligned_slot_ts(now_ts: float, *, base_interval_sec: int) -> int:
    """Return the smallest grid slot strictly >= ceil(now_ts) aligned to base_interval_sec."""
    if base_interval_sec <= 0:
        raise ValueError(f"base_interval_sec must be > 0, got {base_interval_sec}")
    floor_slot = (int(now_ts) // base_interval_sec) * base_interval_sec
    if floor_slot < now_ts:
        return floor_slot + base_interval_sec
    return floor_slot


class SessionStateMachine:
    """
    Deterministic US market session state machine.
    Transitions to HALTED ONLY on upstream HTTP 401/403 authentication errors.
    """

    def __init__(self, policy: ClockTimingPolicy) -> None:
        self._policy = policy
        self._state: SessionState = "IDLE"
        self._trade_date: str | None = None
        self._halt_reason: str | None = None
        self._consecutive_failures: int = 0

    @property
    def state(self) -> SessionState:
        return self._state

    @property
    def trade_date(self) -> str | None:
        return self._trade_date

    @property
    def halt_reason(self) -> str | None:
        return self._halt_reason

    @property
    def consecutive_failures(self) -> int:
        return self._consecutive_failures

    def on_new_et_day_if_needed(self, current_et_date: str) -> bool:
        """Reset terminal daily states when Eastern Time crosses midnight."""
        if self._trade_date is None:
            self._trade_date = current_et_date
            return False
        if self._trade_date == current_et_date:
            return False
        if self._state in ("CLOSED", "HOLIDAY", "HALTED", "IDLE"):
            self._state = "IDLE"
            self._trade_date = current_et_date
            self._halt_reason = None
            self._consecutive_failures = 0
            return True
        return False

    def evaluate_idle(
        self, now_ts: int, day_schedule: CalendarDaySchedule
    ) -> Literal["STAY_IDLE", "ENTER_HOLIDAY", "ENTER_WAKING"]:
        if self._state != "IDLE":
            return "STAY_IDLE"
        if not day_schedule.is_session or day_schedule.open_ts is None or day_schedule.close_ts is None:
            return "ENTER_HOLIDAY"

        wake_ts = day_schedule.open_ts - self._policy.wake_lead_sec
        final_end_ts = day_schedule.close_ts + self._policy.close_final_delay_sec
        if wake_ts <= now_ts <= final_end_ts:
            return "ENTER_WAKING"
        return "STAY_IDLE"

    def enter_holiday(self, trade_date: str) -> SessionState:
        self._trade_date = trade_date
        self._halt_reason = None
        self._consecutive_failures = 0
        self._state = "HOLIDAY"
        return self._state

    def enter_waking(self, trade_date: str) -> SessionState:
        self._trade_date = trade_date
        self._halt_reason = None
        self._consecutive_failures = 0
        self._state = "WAKING"
        return self._state

    def apply_waking_probe_success(
        self, *, now_ts: int, open_ts: int, close_ts: int
    ) -> SessionState:
        if self._state != "WAKING":
            raise RuntimeError(f"apply_waking_probe_success invalid in state {self._state}")
        self._consecutive_failures = 0
        if now_ts < open_ts:
            self._state = "WAKING"
        elif now_ts >= close_ts:
            self._state = "CLOSING"
        else:
            self._state = "LIVE"
        return self._state

    def apply_waking_transient_failure(self) -> SessionState:
        if self._state != "WAKING":
            raise RuntimeError(f"apply_waking_transient_failure invalid in state {self._state}")
        self._consecutive_failures += 1
        return self._state

    def apply_auth_failure(self, reason: str) -> SessionState:
        """Transition immediately to HALTED on HTTP 401/403 authentication errors."""
        self._state = "HALTED"
        self._halt_reason = reason
        return self._state

    def apply_active_poll_success(
        self,
        *,
        slot_ts: int,
        close_ts: int,
    ) -> tuple[SessionState, bool]:
        """
        Process a successful 5s poll during LIVE / STALE / CLOSING.
        Returns `(new_state, is_close_final_tick)`.
        """
        if self._state not in ("LIVE", "STALE", "CLOSING"):
            raise RuntimeError(f"apply_active_poll_success invalid in state {self._state}")

        self._consecutive_failures = 0
        final_ts = close_ts + self._policy.close_final_delay_sec
        if slot_ts >= final_ts:
            self._state = "CLOSED"
            return self._state, True
        if slot_ts >= close_ts:
            self._state = "CLOSING"
            return self._state, False

        self._state = "LIVE"
        return self._state, False

    def apply_active_transient_failure(
        self, *, now_ts: int, close_ts: int | None
    ) -> SessionState:
        """Record timeout/5xx/429 failure; mark STALE after threshold (never HALTED)."""
        self._consecutive_failures += 1
        if (
            self._state == "CLOSING"
            and close_ts is not None
            and now_ts > close_ts + self._policy.close_final_delay_sec + CLOSING_STALL_GRACE_SEC
        ):
            # Allow archiving collected intraday ticks instead of stalling indefinitely past close
            self._state = "CLOSED"
            return self._state

        if (
            self._state == "LIVE"
            and self._consecutive_failures >= self._policy.stale_after_failures
        ):
            self._state = "STALE"
        return self._state

    def mark_archived_to_idle(self) -> SessionState:
        if self._state != "CLOSED":
            raise RuntimeError(f"mark_archived_to_idle requires CLOSED, got {self._state}")
        self._state = "IDLE"
        return self._state

    def resume_from_halted(
        self, *, now_ts: int, day_schedule: CalendarDaySchedule
    ) -> SessionState:
        """Recover from HALTED after admin hot-updated Longbridge credentials pass probe."""
        self._trade_date = day_schedule.trade_date
        self._halt_reason = None
        self._consecutive_failures = 0
        if (
            not day_schedule.is_session
            or day_schedule.open_ts is None
            or day_schedule.close_ts is None
        ):
            self._state = "HOLIDAY"
            return self._state

        wake_ts = day_schedule.open_ts - self._policy.wake_lead_sec
        final_end_ts = day_schedule.close_ts + self._policy.close_final_delay_sec
        if now_ts < wake_ts or now_ts > final_end_ts:
            self._state = "IDLE"
        elif now_ts < day_schedule.open_ts:
            self._state = "WAKING"
        elif now_ts >= day_schedule.close_ts:
            self._state = "CLOSING"
        else:
            self._state = "LIVE"
        return self._state

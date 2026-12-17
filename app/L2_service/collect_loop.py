from __future__ import annotations

import asyncio
import logging
import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.L0_domain.snapshot_filter import is_snapshot_reset_anomaly
from app.L0_domain.tick import RawTick
from app.L1_infra.config_loader import ScheduleConfig, UpstreamConfig
from app.L1_infra.longbridge_client import LongbridgeClient, UpstreamPollResult
from app.L1_infra.longbridge_parser import UpstreamAuthError, UpstreamTransientError
from app.L1_infra.secrets_store import save_longbridge_secrets
from app.L1_infra.sqlite_repo import SqliteTickRepository
from app.L1_infra.trading_calendar import CalendarDaySchedule, UsTradingCalendar
from app.L2_service.archive_job import ArchiveJob
from app.L2_service.day_buffer import DayBuffer
from app.L2_service.session_clock import (
    SessionState,
    SessionStateMachine,
    next_aligned_slot_ts,
)

logger = logging.getLogger(__name__)

OnTickCallback = Callable[[RawTick], None]
OnStatusCallback = Callable[[SessionState, str | None, int | None, int | None], None]


@dataclass(frozen=True)
class CollectorHealthSnapshot:
    session_status: SessionState
    halt_reason: str | None
    trade_date: str | None
    tick_count_today: int
    last_slot_ts: int | None
    next_slot_ts: int | None
    consecutive_failures: int
    last_latency_ms: int | None
    has_credentials: bool
    credential_keys: list[str]


class CollectOrchestrator:
    """
    Coordinates US calendar wake-up, 5s grid-aligned collection, snapshot-reset filtering,
    SQLite persistence, archiving, credential hot-update, and callback emission.
    """

    def __init__(
        self,
        *,
        schedule_cfg: ScheduleConfig,
        upstream_cfg: UpstreamConfig,
        secrets_file_path: Path,
        calendar: UsTradingCalendar,
        client: LongbridgeClient,
        repo: SqliteTickRepository,
        day_buffer: DayBuffer,
        clock: SessionStateMachine,
        archive_job: ArchiveJob,
        on_tick: OnTickCallback,
        on_status: OnStatusCallback,
        now_fn: Callable[[], float] = time.time,
    ) -> None:
        self._cfg = schedule_cfg
        self._upstream_cfg = upstream_cfg
        self._secrets_file_path = secrets_file_path
        self._tz = ZoneInfo(schedule_cfg.timezone)
        self._calendar = calendar
        self._client = client
        self._repo = repo
        self._buffer = day_buffer
        self._clock = clock
        self._archive_job = archive_job
        self._on_tick = on_tick
        self._on_status = on_status
        self._now_fn = now_fn
        self._last_latency_ms: int | None = None
        self._next_slot_ts: int | None = None
        self._wake_event = asyncio.Event()

    def _now_et_dt(self) -> datetime:
        return datetime.fromtimestamp(self._now_fn(), tz=self._tz)

    def bootstrap_from_storage(self) -> None:
        """Restore today's ticks from SQLite into DayBuffer and backfill unarchived past days."""
        today_str = self._now_et_dt().date().isoformat()
        self._archive_job.backfill_unarchived_past_days(current_et_date=today_str)
        existing_ticks = self._repo.fetch_ticks_by_date(today_str)
        self._buffer.reset_for_date(today_str, existing_ticks)
        if existing_ticks:
            self._last_latency_ms = existing_ticks[-1].latency_ms

    def get_health_snapshot(self) -> CollectorHealthSnapshot:
        return CollectorHealthSnapshot(
            session_status=self._clock.state,
            halt_reason=self._clock.halt_reason,
            trade_date=self._buffer.trade_date or self._clock.trade_date,
            tick_count_today=self._buffer.tick_count,
            last_slot_ts=self._buffer.last_slot_ts,
            next_slot_ts=self._next_slot_ts,
            consecutive_failures=self._clock.consecutive_failures,
            last_latency_ms=self._last_latency_ms,
            has_credentials=self._client.has_credentials,
            credential_keys=self._client.current_header_keys(),
        )

    def _emit_status_if_changed(self, prev: SessionState, reason: str | None = None) -> None:
        cur = self._clock.state
        if cur != prev or reason is not None:
            self._on_status(
                cur,
                reason or self._clock.halt_reason,
                self._buffer.last_slot_ts,
                self._next_slot_ts,
            )

    @staticmethod
    def _build_raw_tick(
        poll: UpstreamPollResult,
        *,
        slot_ts: int,
        fetched_at_ms: int,
        trade_date: str,
        is_close_final: bool,
    ) -> RawTick:
        c = poll.counts
        return RawTick(
            slot_ts=slot_ts,
            fetched_at_ms=fetched_at_ms,
            trade_date=trade_date,
            is_close_final=is_close_final,
            up5=c.up5,
            up3_5=c.up3_5,
            up0_3=c.up0_3,
            down0_3=c.down0_3,
            down3_5=c.down3_5,
            down5=c.down5,
            flat=c.flat,
            latency_ms=poll.latency_ms,
        )

    async def hot_update_credentials(
        self,
        new_headers: dict[str, str],
        *,
        replace: bool = False,
        skip_probe: bool = False,
    ) -> CollectorHealthSnapshot:
        """
        Validate candidate credentials against upstream, persist atomically, and resume
        collector state machine if it was HALTED due to 401/403.
        """
        probe_res = await self._client.probe_and_apply_credentials(
            new_headers,
            replace=replace,
            skip_probe=skip_probe,
        )
        save_longbridge_secrets(
            self._secrets_file_path,
            self._client.get_active_headers_copy(),
            allowed_headers=self._upstream_cfg.allowed_auth_headers,
        )
        if probe_res is not None:
            self._last_latency_ms = probe_res.latency_ms

        now_dt = self._now_et_dt()
        now_ts = int(now_dt.timestamp())
        day_sched = self._calendar.get_day_schedule(now_dt.date())
        prev_state = self._clock.state
        if prev_state == "HALTED":
            new_state = self._clock.resume_from_halted(now_ts=now_ts, day_schedule=day_sched)
            if new_state in ("LIVE", "CLOSING"):
                self._next_slot_ts = next_aligned_slot_ts(
                    self._now_fn(), base_interval_sec=self._cfg.base_interval_sec
                )
            else:
                self._next_slot_ts = None
            self._emit_status_if_changed(prev_state, "凭证热更新成功，采集恢复")
            self._wake_event.set()
        return self.get_health_snapshot()

    async def step_once(self) -> float:
        """Execute one state-machine step and return seconds to sleep before the next step."""
        now_dt = self._now_et_dt()
        now_ts = int(now_dt.timestamp())
        today_str = now_dt.date().isoformat()

        prev_state = self._clock.state
        if self._clock.on_new_et_day_if_needed(today_str):
            if self._buffer.trade_date != today_str:
                self._buffer.reset_for_date(today_str)
            self._emit_status_if_changed(prev_state)

        day_sched = self._calendar.get_day_schedule(now_dt.date())
        state = self._clock.state

        if state in ("HOLIDAY", "HALTED"):
            self._next_slot_ts = None
            return float(self._cfg.idle_check_sec)

        if state == "IDLE":
            return self._step_idle(now_ts, day_sched)

        if state == "WAKING":
            return await self._step_waking(now_ts, day_sched)

        if state in ("LIVE", "STALE", "CLOSING"):
            return await self._step_active_slot(day_sched)

        if state == "CLOSED":
            self._next_slot_ts = None
            trade_date = self._buffer.trade_date or today_str
            self._archive_job.archive_trade_date(trade_date)
            prev = self._clock.state
            self._clock.mark_archived_to_idle()
            self._emit_status_if_changed(prev)
            return float(self._cfg.idle_check_sec)

        return float(self._cfg.idle_check_sec)

    def _step_idle(self, now_ts: int, day_sched: CalendarDaySchedule) -> float:
        self._next_slot_ts = None
        action = self._clock.evaluate_idle(now_ts, day_sched)
        prev = self._clock.state
        if action == "ENTER_HOLIDAY":
            self._clock.enter_holiday(day_sched.trade_date)
            self._emit_status_if_changed(prev)
            return float(self._cfg.idle_check_sec)
        if action == "ENTER_WAKING":
            self._clock.enter_waking(day_sched.trade_date)
            if self._buffer.trade_date != day_sched.trade_date:
                self._buffer.reset_for_date(
                    day_sched.trade_date, self._repo.fetch_ticks_by_date(day_sched.trade_date)
                )
            self._emit_status_if_changed(prev)
            return 0.0
        return float(self._cfg.idle_check_sec)

    async def _step_waking(self, now_ts: int, day_sched: CalendarDaySchedule) -> float:
        assert day_sched.open_ts is not None and day_sched.close_ts is not None
        prev = self._clock.state
        try:
            self._repo.verify_writable()
            poll = await self._client.fetch_snapshot()
            self._last_latency_ms = poll.latency_ms
        except UpstreamAuthError as exc:
            logger.error("WAKING 触发上游 401/403 鉴权熔断: %s", exc)
            self._next_slot_ts = None
            self._clock.apply_auth_failure(str(exc))
            self._emit_status_if_changed(prev, str(exc))
            return float(self._cfg.idle_check_sec)
        except (UpstreamTransientError, sqlite3.Error, OSError) as exc:
            logger.warning("WAKING 自检瞬态失败，继续轮询: %s", exc)
            self._clock.apply_waking_transient_failure()
            return float(self._cfg.waking_poll_sec)

        new_state = self._clock.apply_waking_probe_success(
            now_ts=now_ts,
            open_ts=day_sched.open_ts,
            close_ts=day_sched.close_ts,
        )
        if new_state in ("LIVE", "CLOSING"):
            self._next_slot_ts = next_aligned_slot_ts(
                self._now_fn(), base_interval_sec=self._cfg.base_interval_sec
            )
            self._emit_status_if_changed(prev)
            return max(0.0, self._next_slot_ts - self._now_fn())
        self._next_slot_ts = None
        return float(self._cfg.waking_poll_sec)

    async def _step_active_slot(self, day_sched: CalendarDaySchedule) -> float:
        assert day_sched.close_ts is not None
        now_val = self._now_fn()
        target_slot = self._next_slot_ts or next_aligned_slot_ts(
            now_val, base_interval_sec=self._cfg.base_interval_sec
        )
        if now_val < target_slot:
            self._next_slot_ts = target_slot
            return target_slot - now_val

        slot_ts = (int(now_val) // self._cfg.base_interval_sec) * self._cfg.base_interval_sec
        self._next_slot_ts = slot_ts + self._cfg.base_interval_sec
        prev_state = self._clock.state

        try:
            poll = await self._client.fetch_snapshot()
            self._last_latency_ms = poll.latency_ms
            probe_tick = self._build_raw_tick(
                poll,
                slot_ts=slot_ts,
                fetched_at_ms=int(self._now_fn() * 1000),
                trade_date=day_sched.trade_date,
                is_close_final=False,
            )
            if is_snapshot_reset_anomaly(
                probe_tick,
                market_open_ts=day_sched.open_ts,
                min_count=self._upstream_cfg.snapshot_reset_min_count,
                grace_sec=self._upstream_cfg.snapshot_reset_grace_sec,
            ):
                raise UpstreamTransientError("检测到 Longbridge 快照重置异常 (up5/down5 低于阈值)")
        except UpstreamAuthError as exc:
            logger.error("时隙 %s 触发上游 401/403 鉴权停采: %s", slot_ts, exc)
            self._next_slot_ts = None
            self._clock.apply_auth_failure(str(exc))
            self._emit_status_if_changed(prev_state, str(exc))
            return float(self._cfg.idle_check_sec)
        except UpstreamTransientError as exc:
            logger.warning("时隙 %s 抓取瞬态失败: %s", slot_ts, exc)
            new_state = self._clock.apply_active_transient_failure(
                now_ts=slot_ts, close_ts=day_sched.close_ts
            )
            if new_state == "CLOSED":
                self._next_slot_ts = None
                self._emit_status_if_changed(prev_state, str(exc))
                return 0.0
            if new_state != prev_state:
                self._emit_status_if_changed(prev_state, str(exc))
            return max(0.0, self._next_slot_ts - self._now_fn())

        new_state, is_close_final = self._clock.apply_active_poll_success(
            slot_ts=slot_ts,
            close_ts=day_sched.close_ts,
        )
        final_tick = (
            self._build_raw_tick(
                poll,
                slot_ts=slot_ts,
                fetched_at_ms=probe_tick.fetched_at_ms,
                trade_date=day_sched.trade_date,
                is_close_final=True,
            )
            if is_close_final
            else probe_tick
        )
        self._repo.upsert_tick(final_tick)
        self._buffer.append_tick(final_tick)
        self._on_tick(final_tick)

        if new_state == "CLOSED":
            self._next_slot_ts = None
            self._emit_status_if_changed(prev_state)
            return 0.0
        if new_state != prev_state:
            self._emit_status_if_changed(prev_state)
        return max(0.0, self._next_slot_ts - self._now_fn())

    async def run_forever(self, stop_event: asyncio.Event) -> None:
        while not stop_event.is_set():
            self._wake_event.clear()
            delay = await self.step_once()
            if delay <= 0:
                await asyncio.sleep(0)
                continue
            stop_task = asyncio.create_task(stop_event.wait())
            wake_task = asyncio.create_task(self._wake_event.wait())
            try:
                await asyncio.wait(
                    {stop_task, wake_task},
                    timeout=delay,
                    return_when=asyncio.FIRST_COMPLETED,
                )
            finally:
                stop_task.cancel()
                wake_task.cancel()
                await asyncio.gather(stop_task, wake_task, return_exceptions=True)

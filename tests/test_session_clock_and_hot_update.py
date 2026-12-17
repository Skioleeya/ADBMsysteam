from __future__ import annotations

import asyncio
from datetime import date
from pathlib import Path

import httpx
import pytest

from app.L0_domain.indicators import SegmentWeights
from app.L0_domain.tier_view import TierAggregationRule
from app.L1_infra.archive_reader import read_day_archive_gz
from app.L1_infra.config_loader import ScheduleConfig, UpstreamConfig
from app.L1_infra.longbridge_client import LongbridgeClient
from app.L1_infra.longbridge_parser import UpstreamAuthError
from app.L1_infra.secrets_store import load_longbridge_secrets
from app.L1_infra.sqlite_repo import SqliteTickRepository
from app.L1_infra.trading_calendar import UsTradingCalendar
from app.L2_service.archive_job import ArchiveJob
from app.L2_service.broadcaster import Broadcaster
from app.L2_service.collect_loop import CollectOrchestrator
from app.L2_service.day_buffer import DayBuffer
from app.L2_service.session_clock import ClockTimingPolicy, SessionStateMachine

OPEN_TS = 1797517800  # 2026-12-17 09:30:00 EST
CLOSE_TS = 1797541200  # 2026-12-17 16:00:00 EST

RULE = TierAggregationRule(
    base_interval_sec=5,
    weights=SegmentWeights(up0=0, up0_3=1, up3_5=2, up5=3, down0_3=-1, down3_5=-2, down5=-3),
    bull_threshold=0.25,
    bear_threshold=-0.25,
    delta_window_sec=300,
    ratio_precision=4,
    ad_ratio_precision=2,
    timezone_name="America/New_York",
)

POLICY = ClockTimingPolicy(
    base_interval_sec=5,
    wake_lead_sec=180,
    close_final_delay_sec=60,
    stale_after_failures=2,
)


def _sample_payload() -> dict[str, object]:
    return {
        "code": 0,
        "data": {
            "rise_more_than_seven": 30,
            "rise_five_to_seven": 60,
            "rise_three_to_five": 160,
            "rise_less_than_three": 1400,
            "fall_more_than_seven": 25,
            "fall_five_to_seven": 50,
            "fall_three_to_five": 110,
            "fall_less_than_three": 1100,
        },
    }


def test_session_clock_401_halted_vs_transient_stale_and_resume() -> None:
    cal = UsTradingCalendar(
        timezone_name="America/New_York",
        market_open_time="09:30:00",
        market_close_normal_time="16:00:00",
        market_close_early_time="13:00:00",
        early_close_july3_enabled=True,
    )
    day_sched = cal.get_day_schedule(date(2026, 12, 17))
    sm = SessionStateMachine(POLICY)

    assert sm.evaluate_idle(OPEN_TS - 200, day_sched) == "STAY_IDLE"
    assert sm.evaluate_idle(OPEN_TS - 180, day_sched) == "ENTER_WAKING"
    sm.enter_waking("2026-12-17")
    assert sm.apply_waking_probe_success(now_ts=OPEN_TS - 60, open_ts=OPEN_TS, close_ts=CLOSE_TS) == "WAKING"
    assert sm.apply_waking_probe_success(now_ts=OPEN_TS, open_ts=OPEN_TS, close_ts=CLOSE_TS) == "LIVE"

    # Transient errors enter STALE (never HALTED) and recover on next success
    assert sm.apply_active_transient_failure(now_ts=OPEN_TS + 5, close_ts=CLOSE_TS) == "LIVE"
    assert sm.apply_active_transient_failure(now_ts=OPEN_TS + 10, close_ts=CLOSE_TS) == "STALE"
    st, is_final = sm.apply_active_poll_success(slot_ts=OPEN_TS + 15, close_ts=CLOSE_TS)
    assert (st, is_final) == ("LIVE", False)

    # 401/403 halts immediately; resume_from_halted restores LIVE during market hours
    assert sm.apply_auth_failure("HTTP 401") == "HALTED"
    assert sm.resume_from_halted(now_ts=OPEN_TS + 120, day_schedule=day_sched) == "LIVE"


def test_orchestrator_halts_on_401_and_recovers_via_hot_update_and_archives(tmp_path: Path) -> None:
    sched_cfg = ScheduleConfig(
        timezone="America/New_York",
        base_interval_sec=5,
        wake_lead_sec=180,
        market_open_time="09:30:00",
        market_close_normal_time="16:00:00",
        market_close_early_time="13:00:00",
        early_close_july3_enabled=True,
        waking_poll_sec=5,
        idle_check_sec=30,
        close_final_delay_sec=60,
        heartbeat_sec=15,
        sse_retry_ms=3000,
    )
    up_cfg = UpstreamConfig(
        data_url="https://api.lbctrl.com/quote/index/statics?counter_id=US",
        connect_timeout_sec=2.0,
        read_timeout_sec=3.0,
        secrets_path="config/longbridge.secret.json",
        demo_mode=False,
        snapshot_reset_min_count=50,
        snapshot_reset_grace_sec=900,
        allowed_auth_headers=("cookie", "authorization"),
        headers={"User-Agent": "Test/1.0"},
    )
    secrets_path = tmp_path / "longbridge.secret.json"
    fake_clock = {"now": float(OPEN_TS)}

    def handler(request: httpx.Request) -> httpx.Response:
        cookie = request.headers.get("cookie", "")
        if cookie == "valid-cookie":
            return httpx.Response(200, json=_sample_payload())
        return httpx.Response(401, json={"code": 401, "message": "unauthorized"})

    repo = SqliteTickRepository(tmp_path / "us.db", busy_timeout_ms=3000)
    arch_dir = tmp_path / "archive"
    arch_job = ArchiveJob(repo, arch_dir, retain_hot_days=7)
    buf = DayBuffer(RULE)
    hub = Broadcaster(allowed_tiers=(5, 30, 60), max_clients=8, queue_size=16)
    cal = UsTradingCalendar(
        timezone_name="America/New_York",
        market_open_time="09:30:00",
        market_close_normal_time="16:00:00",
        market_close_early_time="13:00:00",
        early_close_july3_enabled=True,
    )
    sm = SessionStateMachine(POLICY)

    async def _run() -> None:
        client = LongbridgeClient(
            up_cfg,
            auth_headers={"cookie": "expired-cookie"},
            transport=httpx.MockTransport(handler),
        )
        orch = CollectOrchestrator(
            schedule_cfg=sched_cfg,
            upstream_cfg=up_cfg,
            secrets_file_path=secrets_path,
            calendar=cal,
            client=client,
            repo=repo,
            day_buffer=buf,
            clock=sm,
            archive_job=arch_job,
            on_tick=lambda t: hub.publish_tick_from_buffer(t, buf),
            on_status=lambda st, rsn, last_ts, next_ts: hub.publish_status(
                session_status=st,
                reason=rsn,
                last_ok_slot_ts=last_ts,
                next_slot_ts=next_ts,
            ),
            now_fn=lambda: fake_clock["now"],
        )
        orch.bootstrap_from_storage()

        # Enter WAKING -> probe hits 401 -> immediately HALTED
        await orch.step_once()
        assert sm.state == "WAKING"
        await orch.step_once()
        assert sm.state == "HALTED"
        assert "401" in (sm.halt_reason or "")

        # Bad hot-update is rejected and leaves secrets_path untouched
        with pytest.raises(UpstreamAuthError):
            await orch.hot_update_credentials({"cookie": "still-bad"})
        assert not secrets_path.exists()
        assert sm.state == "HALTED"

        # Valid hot-update passes probe, saves secrets, and recovers to LIVE
        snap = await orch.hot_update_credentials({"cookie": "valid-cookie"})
        assert snap.session_status == "LIVE"
        assert load_longbridge_secrets(secrets_path, allowed_headers=("cookie", "authorization")) == {
            "cookie": "valid-cookie"
        }

        # Collect two ticks (09:30:00 and 16:01:00 close final) -> CLOSED -> archive
        await orch.step_once()
        fake_clock["now"] = float(CLOSE_TS + 60)
        await orch.step_once()
        assert sm.state == "CLOSED"
        await orch.step_once()
        assert sm.state == "IDLE"

        archived = read_day_archive_gz(arch_dir, "2026-12-17")
        assert len(archived) == 2
        assert archived[-1].is_close_final is True
        await client.aclose()

    asyncio.run(_run())
    repo.close()

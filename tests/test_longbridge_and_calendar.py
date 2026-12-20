from __future__ import annotations

import asyncio
from datetime import date
from pathlib import Path

import httpx
import pytest

from app.L1_infra.config_loader import load_upstream_config
from app.L1_infra.longbridge_client import LongbridgeClient
from app.L1_infra.longbridge_parser import (
    UpstreamAuthError,
    UpstreamTransientError,
    parse_longbridge_breadth,
)
from app.L1_infra.trading_calendar import UsTradingCalendar

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_parse_longbridge_counter_and_direct_layouts() -> None:
    counter_payload = {
        "code": 0,
        "data": {
            "rise_more_than_seven": 45,
            "rise_five_to_seven": 111,
            "rise_three_to_five": 191,
            "rise_less_than_three": 2315,
            "fall_more_than_seven": 30,
            "fall_five_to_seven": 78,
            "fall_three_to_five": 99,
            "fall_less_than_three": 2194,
            "flatline": 999,
        },
    }
    res = parse_longbridge_breadth(counter_payload)
    assert res.up5 == 156
    assert res.up3_5 == 191
    assert res.up0_3 == 2315
    assert res.down0_3 == 2194
    assert res.down3_5 == 99
    assert res.down5 == 108
    assert res.flat == 0
    assert res.adv == 2662
    assert res.dec == 2401

    direct = parse_longbridge_breadth(
        {"up5": 60, "up3_5": 70, "up0_3": 500, "down0_3": 400, "down3_5": 60, "down5": 55}
    )
    assert direct.adv == 630
    assert direct.dec == 515


def test_longbridge_401_403_vs_transient_errors() -> None:
    cfg = load_upstream_config(PROJECT_ROOT / "config" / "upstream.yaml")

    async def _run() -> None:
        for code in (401, 403):
            client = LongbridgeClient(
                cfg,
                auth_headers={"cookie": "expired"},
                transport=httpx.MockTransport(lambda req, c=code: httpx.Response(c, text="denied")),
            )
            with pytest.raises(UpstreamAuthError):
                await client.fetch_snapshot()
            await client.aclose()

        for code in (429, 500, 502):
            client = LongbridgeClient(
                cfg,
                auth_headers={"cookie": "ok"},
                transport=httpx.MockTransport(lambda req, c=code: httpx.Response(c, text="busy")),
            )
            with pytest.raises(UpstreamTransientError):
                await client.fetch_snapshot()
            await client.aclose()

    asyncio.run(_run())


def test_us_trading_calendar_holidays_and_early_close() -> None:
    cal = UsTradingCalendar(
        timezone_name="America/New_York",
        market_open_time="09:30:00",
        market_close_normal_time="16:00:00",
        market_close_early_time="13:00:00",
        early_close_july3_enabled=True,
    )
    # Good Friday 2026-04-03 is a US market holiday
    good_friday = cal.get_day_schedule(date(2026, 4, 3))
    assert good_friday.is_session is False

    # Day after Thanksgiving 2026-11-27 is 13:00 ET early close
    black_friday = cal.get_day_schedule(date(2026, 11, 27))
    assert black_friday.is_session is True
    assert black_friday.is_early_close is True
    assert (black_friday.close_ts - black_friday.open_ts) == 3.5 * 3600

    # Normal trading day 2026-12-17 is 09:30..16:00 EST (6.5h)
    normal_day = cal.get_day_schedule(date(2026, 12, 17))
    assert normal_day.is_session is True
    assert normal_day.is_early_close is False
    assert (normal_day.close_ts - normal_day.open_ts) == 6.5 * 3600

    # US federal holidays where NYSE/NASDAQ remain OPEN
    assert cal.get_day_schedule(date(2026, 10, 12)).is_session is True  # Columbus Day
    assert cal.get_day_schedule(date(2026, 11, 11)).is_session is True  # Veterans Day

    # Observed exchange holidays and ad-hoc mourning closure
    assert cal.get_day_schedule(date(2026, 7, 3)).is_session is False  # Independence Day observed
    assert cal.get_day_schedule(date(2027, 12, 24)).is_session is False  # Christmas Day observed
    assert cal.get_day_schedule(date(2025, 1, 9)).is_session is False  # Jimmy Carter mourning

    # July 3 early close when July 4 falls on Tuesday (2028)
    july3_2028 = cal.get_day_schedule(date(2028, 7, 3))
    assert july3_2028.is_session is True
    assert july3_2028.is_early_close is True
    assert (july3_2028.close_ts - july3_2028.open_ts) == 3.5 * 3600

from __future__ import annotations

import pytest

from app.L0_domain.indicators import (
    SegmentWeights,
    compute_ad_ratio,
    compute_bm,
    compute_breadth_ratio,
    compute_delta_bm,
    compute_delta_from_base_series,
    evaluate_tick_metrics,
)
from app.L0_domain.regime import classify_regime
from app.L0_domain.snapshot_filter import is_snapshot_reset_anomaly
from app.L0_domain.tick import RawTick
from app.L0_domain.tier_view import TierAggregationRule, aggregate_day_ticks

# 2026-12-17 09:30:00 EST (UTC-5) == 1797517800 (divisible by 60)
OPEN_TS = 1797517800
WEIGHTS = SegmentWeights(
    up0=0, up0_3=1, up3_5=2, up5=3, down0_3=-1, down3_5=-2, down5=-3
)
RULE = TierAggregationRule(
    base_interval_sec=5,
    weights=WEIGHTS,
    bull_threshold=0.25,
    bear_threshold=-0.25,
    delta_window_sec=300,
    ratio_precision=4,
    ad_ratio_precision=2,
    timezone_name="America/New_York",
)


def _make_tick(
    slot_ts: int,
    *,
    up5: int = 150,
    up3_5: int = 200,
    up0_3: int = 2000,
    down0_3: int = 1200,
    down3_5: int = 100,
    down5: int = 80,
    flat: int = 300,
    trade_date: str = "2026-12-17",
    is_close_final: bool = False,
) -> RawTick:
    return RawTick(
        slot_ts=slot_ts,
        fetched_at_ms=slot_ts * 1000 + 80,
        trade_date=trade_date,
        is_close_final=is_close_final,
        up5=up5,
        up3_5=up3_5,
        up0_3=up0_3,
        down0_3=down0_3,
        down3_5=down3_5,
        down5=down5,
        flat=flat,
        latency_ms=80,
    )


def test_bm_ratio_ignoring_flat_and_regime() -> None:
    t0 = _make_tick(OPEN_TS)
    # adv = 2350, dec = 1380, net = 970, total = 3730 (flat excluded from ratio denominator)
    assert t0.adv == 2350
    assert t0.dec == 1380
    assert t0.total == 3730
    assert t0.net == 970
    assert compute_bm(t0, WEIGHTS) == (150 * 3 + 200 * 2 + 2000 * 1 - 1200 * 1 - 100 * 2 - 80 * 3)

    metrics = evaluate_tick_metrics(
        t0,
        {t0.slot_ts: t0},
        weights=WEIGHTS,
        base_interval_sec=5,
        bull_threshold=0.25,
        bear_threshold=-0.25,
        delta_window_sec=300,
        ratio_precision=4,
        ad_ratio_precision=2,
    )
    assert metrics.ratio == round(970 / 3730, 4)  # 0.2601 >= 0.25 -> Bull
    assert metrics.regime == "Bull"
    assert metrics.ad_ratio == round(2350 / 1380, 2)
    assert metrics.delta_bm is None
    assert metrics.delta_5m is None


def test_regime_boundaries_and_zero_guards() -> None:
    assert classify_regime(0.25, bull_threshold=0.25, bear_threshold=-0.25) == "Bull"
    assert classify_regime(-0.25, bull_threshold=0.25, bear_threshold=-0.25) == "Bear"
    assert classify_regime(0.2499, bull_threshold=0.25, bear_threshold=-0.25) == "Neutral"
    assert compute_ad_ratio(100, 0, precision=2) is None
    with pytest.raises(ValueError, match="denominator"):
        compute_breadth_ratio(0, 0, precision=4)


def test_delta_bm_and_delta_5m_exact_5s_lookup() -> None:
    t0 = _make_tick(OPEN_TS, up0_3=1000, down0_3=1000)
    t1 = _make_tick(OPEN_TS + 5, up0_3=1050, down0_3=1000)
    t5m = _make_tick(OPEN_TS + 300, up0_3=1300, down0_3=900)
    base_map = {t0.slot_ts: t0, t1.slot_ts: t1, t5m.slot_ts: t5m}

    assert compute_delta_bm(t1, base_map, base_interval_sec=5, weights=WEIGHTS) == 50
    assert compute_delta_from_base_series(t5m, base_map, delta_window_sec=300) == (t5m.net - t0.net)
    assert compute_delta_from_base_series(t5m, {t5m.slot_ts: t5m}, delta_window_sec=300) is None


def test_5s_30s_60s_aggregation_with_identical_delta_5m_and_no_ffill() -> None:
    # Build 72 5s base ticks (6 minutes: 09:30:00 .. 09:35:55)
    base_ticks = [
        _make_tick(OPEN_TS + i * 5, up0_3=1500 + i * 3, down0_3=1500 - i * 2)
        for i in range(72)
    ]
    v5 = aggregate_day_ticks(base_ticks, tier=5, rule=RULE)
    v30 = aggregate_day_ticks(base_ticks, tier=30, rule=RULE)
    v60 = aggregate_day_ticks(base_ticks, tier=60, rule=RULE)

    assert len(v5) == 72
    assert len(v30) == 12
    assert len(v60) == 6
    assert v30[0].units_captured == 6
    assert v60[0].units_captured == 12
    assert v60[0].et_time == "09:30:55"
    assert v60[-1].slot_ts == v30[-1].slot_ts == v5[-1].slot_ts == OPEN_TS + 71 * 5
    assert v60[-1].delta_5m == v30[-1].delta_5m == v5[-1].delta_5m

    # Verify empty 60s window is omitted without forward-fill
    ticks_with_gap = [t for t in base_ticks if not (OPEN_TS + 60 <= t.slot_ts < OPEN_TS + 120)]
    v60_gap = aggregate_day_ticks(ticks_with_gap, tier=60, rule=RULE)
    assert len(v60_gap) == 5


def test_snapshot_reset_anomaly_filter() -> None:
    normal_early = _make_tick(OPEN_TS + 60, up5=10, down5=10)
    glitch_after_grace = _make_tick(OPEN_TS + 905, up5=12, down5=100)
    healthy_after_grace = _make_tick(OPEN_TS + 905, up5=120, down5=100)

    assert is_snapshot_reset_anomaly(normal_early, market_open_ts=OPEN_TS, min_count=50, grace_sec=900) is False
    assert is_snapshot_reset_anomaly(glitch_after_grace, market_open_ts=OPEN_TS, min_count=50, grace_sec=900) is True
    assert is_snapshot_reset_anomaly(healthy_after_grace, market_open_ts=OPEN_TS, min_count=50, grace_sec=900) is False

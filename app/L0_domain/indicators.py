from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from app.L0_domain.regime import classify_regime
from app.L0_domain.tick import RawTick, RegimeLabel


@dataclass(frozen=True)
class SegmentWeights:
    """Configured BM weights for each breadth return bucket."""

    up0: int
    up0_3: int
    up3_5: int
    up5: int
    down0_3: int
    down3_5: int
    down5: int


@dataclass(frozen=True)
class DerivedMetrics:
    bm: int
    delta_bm: int | None
    ratio: float
    ad_ratio: float | None
    delta_5m: int | None
    regime: RegimeLabel


def compute_bm(tick: RawTick, weights: SegmentWeights) -> int:
    """Compute weighted Breadth Momentum score from bucket counts."""
    return (
        tick.up5 * weights.up5
        + tick.up3_5 * weights.up3_5
        + tick.up0_3 * weights.up0_3
        + tick.down0_3 * weights.down0_3
        + tick.down3_5 * weights.down3_5
        + tick.down5 * weights.down5
    )


def compute_breadth_ratio(adv: int, dec: int, *, precision: int) -> float:
    """Compute normalized breadth ratio (adv - dec) / (adv + dec); fail fast if adv + dec <= 0."""
    if adv < 0 or dec < 0:
        raise ValueError(f"Negative stock counts not allowed: adv={adv}, dec={dec}")
    total = adv + dec
    if total <= 0:
        raise ValueError(f"Invalid market breadth denominator: total={total} must be > 0")
    return round((adv - dec) / total, precision)


def compute_ad_ratio(adv: int, dec: int, *, precision: int) -> float | None:
    """Compute adv / dec; return None when dec == 0 instead of silently returning 0."""
    if adv < 0 or dec < 0:
        raise ValueError(f"Negative stock counts not allowed: adv={adv}, dec={dec}")
    if dec == 0:
        return None
    return round(adv / dec, precision)


def compute_delta_bm(
    current: RawTick,
    base_ticks_by_slot: Mapping[int, RawTick],
    *,
    base_interval_sec: int,
    weights: SegmentWeights,
) -> int | None:
    """Compute BM delta against the exact prior base slot within the same trade_date."""
    if base_interval_sec <= 0:
        raise ValueError(f"base_interval_sec must be > 0, got {base_interval_sec}")
    prior = base_ticks_by_slot.get(current.slot_ts - base_interval_sec)
    if prior is None or prior.trade_date != current.trade_date:
        return None
    return compute_bm(current, weights) - compute_bm(prior, weights)


def compute_delta_from_base_series(
    current: RawTick,
    base_ticks_by_slot: Mapping[int, RawTick],
    *,
    delta_window_sec: int,
) -> int | None:
    """Lookup exact slot_ts - delta_window_sec on the 5s ground-truth table within the same trade_date."""
    if delta_window_sec <= 0:
        raise ValueError(f"delta_window_sec must be > 0, got {delta_window_sec}")
    prior = base_ticks_by_slot.get(current.slot_ts - delta_window_sec)
    if prior is None or prior.trade_date != current.trade_date:
        return None
    return current.net - prior.net


def evaluate_tick_metrics(
    tick: RawTick,
    base_ticks_by_slot: Mapping[int, RawTick],
    *,
    weights: SegmentWeights,
    base_interval_sec: int,
    bull_threshold: float,
    bear_threshold: float,
    delta_window_sec: int,
    ratio_precision: int,
    ad_ratio_precision: int,
) -> DerivedMetrics:
    """Compute all derived US breadth metrics for a RawTick against the 5s ground-truth map."""
    bm = compute_bm(tick, weights)
    delta_bm = compute_delta_bm(
        tick,
        base_ticks_by_slot,
        base_interval_sec=base_interval_sec,
        weights=weights,
    )
    ratio = compute_breadth_ratio(tick.adv, tick.dec, precision=ratio_precision)
    ad_ratio = compute_ad_ratio(tick.adv, tick.dec, precision=ad_ratio_precision)
    delta_5m = compute_delta_from_base_series(
        tick, base_ticks_by_slot, delta_window_sec=delta_window_sec
    )
    regime = classify_regime(
        ratio,
        bull_threshold=bull_threshold,
        bear_threshold=bear_threshold,
    )
    return DerivedMetrics(
        bm=bm,
        delta_bm=delta_bm,
        ratio=ratio,
        ad_ratio=ad_ratio,
        delta_5m=delta_5m,
        regime=regime,
    )

from __future__ import annotations

from app.L0_domain.tick import RawTick


def is_snapshot_reset_anomaly(
    tick: RawTick,
    *,
    market_open_ts: int | None,
    min_count: int,
    grace_sec: int,
) -> bool:
    """
    Detect Longbridge intraday snapshot-reset glitches (up5/down5 dropping below threshold
    after the initial post-open grace period).
    """
    if min_count < 0 or grace_sec < 0:
        raise ValueError(f"min_count and grace_sec must be >= 0, got {min_count}, {grace_sec}")
    if market_open_ts is None:
        return False
    if tick.slot_ts < market_open_ts + grace_sec:
        return False
    return tick.up5 < min_count or tick.down5 < min_count

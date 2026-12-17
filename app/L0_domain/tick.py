from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

RegimeLabel = Literal["Bull", "Bear", "Neutral"]


@dataclass(frozen=True)
class RawTick:
    """Immutable 5s base-unit ground-truth tick persisted in SQLite."""

    slot_ts: int
    fetched_at_ms: int
    trade_date: str
    is_close_final: bool
    up5: int
    up3_5: int
    up0_3: int
    down0_3: int
    down3_5: int
    down5: int
    flat: int
    latency_ms: int

    @property
    def adv(self) -> int:
        return self.up5 + self.up3_5 + self.up0_3

    @property
    def dec(self) -> int:
        return self.down5 + self.down3_5 + self.down0_3

    @property
    def total(self) -> int:
        return self.adv + self.dec

    @property
    def net(self) -> int:
        return self.adv - self.dec


@dataclass(frozen=True)
class WindowTick:
    """Aggregated view tick for tier 5s (1 unit), 30s (6 units), or 60s (12 units)."""

    slot_ts: int
    et_time: str
    tier: int
    units_captured: int
    is_close_final: bool
    up5: int
    up3_5: int
    up0_3: int
    down0_3: int
    down3_5: int
    down5: int
    flat: int
    adv: int
    dec: int
    total: int
    net: int
    net_high: int
    net_low: int
    bm: int
    delta_bm: int | None
    ratio: float
    delta_5m: int | None
    ad_ratio: float | None
    regime: RegimeLabel
    latency_ms: int

    def to_payload(self) -> dict[str, Any]:
        return asdict(self)

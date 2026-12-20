from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.L0_domain.snapshot_filter import is_snapshot_reset_anomaly
from app.L0_domain.tick import RawTick
from app.L0_domain.tier_view import TierAggregationRule, aggregate_day_ticks
from app.L1_infra.archive_reader import read_day_archive_gz
from app.L1_infra.archive_writer import write_day_archive_gz
from app.L1_infra.config_loader import (
    ScheduleConfig,
    UpstreamConfig,
    load_indicators_config,
    load_schedule_config,
    load_storage_config,
    load_tiers_config,
    load_upstream_config,
)
from app.L1_infra.redis_rdb_reader import load_redis_hash_records
from app.L1_infra.trading_calendar import UsTradingCalendar

CORE_FIELDS = ("up5", "up3_5", "up0_3", "down0_3", "down3_5", "down5")


@dataclass(frozen=True)
class _LegacySample:
    ts_sec: int
    ts_ms: int
    up5: int
    up3_5: int
    up0_3: int
    down0_3: int
    down3_5: int
    down5: int

    def six_tuple(self) -> tuple[int, int, int, int, int, int]:
        return (self.up5, self.up3_5, self.up0_3, self.down0_3, self.down3_5, self.down5)

    @property
    def total(self) -> int:
        return sum(self.six_tuple())


@dataclass(frozen=True)
class TranscriptionSummary:
    source_records: int
    days_discovered: int
    written_days: list[str]
    skipped_holiday_days: list[str]
    total_written_ticks: int
    verified_days: int


def _parse_int_field(fields: Mapping[str, str], name: str, key: str) -> int:
    if name not in fields:
        raise ValueError(f"Record {key!r} missing required field {name!r}")
    try:
        return int(fields[name])
    except ValueError as exc:
        raise ValueError(
            f"Record {key!r} field {name!r}={fields[name]!r} is not an integer"
        ) from exc


def _extract_sample(
    key: str, fields: Mapping[str, str], tz: ZoneInfo
) -> tuple[str, _LegacySample]:
    if "timestamp" not in fields:
        raise ValueError(f"Record {key!r} missing required field 'timestamp'")
    dt_et = datetime.fromisoformat(fields["timestamp"]).astimezone(tz)
    ts_ms = _parse_int_field(fields, "timestamp_ms", key)
    sample = _LegacySample(
        ts_sec=int(dt_et.timestamp()),
        ts_ms=ts_ms,
        up5=_parse_int_field(fields, "up5", key),
        up3_5=_parse_int_field(fields, "up3_5", key),
        up0_3=_parse_int_field(fields, "up0_3", key),
        down0_3=_parse_int_field(fields, "down0_3", key),
        down3_5=_parse_int_field(fields, "down3_5", key),
        down5=_parse_int_field(fields, "down5", key),
    )
    return dt_et.date().isoformat(), sample


def _verify_parity(
    primary: Mapping[str, Mapping[str, str]],
    secondary: Mapping[str, Mapping[str, str]],
) -> None:
    if primary.keys() != secondary.keys():
        only_p = len(set(primary.keys()) - set(secondary.keys()))
        only_s = len(set(secondary.keys()) - set(primary.keys()))
        raise ValueError(f"Source parity mismatch: only_primary={only_p}, only_secondary={only_s}")
    check_cols = (*CORE_FIELDS, "timestamp", "timestamp_ms")
    for key, p_fields in primary.items():
        s_fields = secondary[key]
        for col in check_cols:
            if p_fields.get(col) != s_fields.get(col):
                raise ValueError(
                    f"Field mismatch at {key!r}.{col}: {p_fields.get(col)!r} vs {s_fields.get(col)!r}"
                )


def _session_window_bounds(
    trade_date: str, sched: ScheduleConfig, cal: UsTradingCalendar, tz: ZoneInfo
) -> tuple[int, int]:
    day_obj = date.fromisoformat(trade_date)
    open_clock = datetime.strptime(sched.market_open_time, "%H:%M:%S").time()
    close_str = (
        sched.market_close_early_time
        if cal.is_early_close_day(day_obj)
        else sched.market_close_normal_time
    )
    close_clock = datetime.strptime(close_str, "%H:%M:%S").time()
    open_ts = int(datetime.combine(day_obj, open_clock, tzinfo=tz).timestamp())
    close_ts = int(datetime.combine(day_obj, close_clock, tzinfo=tz).timestamp())
    return open_ts, close_ts + sched.close_final_delay_sec


def _build_day_ticks(
    trade_date: str,
    samples: list[_LegacySample],
    *,
    open_ts: int,
    final_end_ts: int,
    sched: ScheduleConfig,
    upstream: UpstreamConfig,
) -> list[RawTick] | None:
    ordered = sorted(samples, key=lambda s: s.ts_ms)
    unique_tuples = {s.six_tuple() for s in ordered}
    if len(unique_tuples) <= 1:
        return None

    by_slot: dict[int, _LegacySample] = {}
    base_sec = sched.base_interval_sec
    for item in ordered:
        if item.ts_sec < open_ts or item.ts_sec > final_end_ts:
            continue
        if item.total == 0:
            continue
        slot_ts = (item.ts_sec // base_sec) * base_sec
        by_slot[slot_ts] = item

    filtered: list[RawTick] = []
    for slot_ts in sorted(by_slot):
        item = by_slot[slot_ts]
        cand = RawTick(
            slot_ts=slot_ts,
            fetched_at_ms=item.ts_ms,
            trade_date=trade_date,
            is_close_final=False,
            up5=item.up5,
            up3_5=item.up3_5,
            up0_3=item.up0_3,
            down0_3=item.down0_3,
            down3_5=item.down3_5,
            down5=item.down5,
            flat=0,
            latency_ms=0,
        )
        if is_snapshot_reset_anomaly(
            cand,
            market_open_ts=open_ts,
            min_count=upstream.snapshot_reset_min_count,
            grace_sec=upstream.snapshot_reset_grace_sec,
        ):
            continue
        filtered.append(cand)

    if not filtered:
        raise ValueError(f"All intraday records filtered out for active date {trade_date}")

    filtered[-1] = replace(filtered[-1], is_close_final=True)
    return filtered


def transcribe_history(
    *,
    input_path: Path,
    verify_input_path: Path | None,
    record_prefix: str,
    project_root: Path,
    config_dir: Path,
) -> TranscriptionSummary:
    sched = load_schedule_config(config_dir / "schedule.yaml")
    upstream = load_upstream_config(config_dir / "upstream.yaml")
    storage = load_storage_config(config_dir / "storage.yaml")
    tiers_cfg = load_tiers_config(config_dir / "tiers.yaml")
    ind = load_indicators_config(config_dir / "indicators.yaml")

    archive_dir = Path(storage.archive_dir)
    if not archive_dir.is_absolute():
        archive_dir = project_root / archive_dir

    tz = ZoneInfo(sched.timezone)
    cal = UsTradingCalendar(
        timezone_name=sched.timezone,
        market_open_time=sched.market_open_time,
        market_close_normal_time=sched.market_close_normal_time,
        market_close_early_time=sched.market_close_early_time,
        early_close_july3_enabled=sched.early_close_july3_enabled,
    )
    tier_rule = TierAggregationRule(
        base_interval_sec=sched.base_interval_sec,
        weights=ind.segment_weights,
        bull_threshold=ind.bull_threshold,
        bear_threshold=ind.bear_threshold,
        delta_window_sec=ind.delta_window_sec,
        ratio_precision=ind.ratio_precision,
        ad_ratio_precision=ind.ad_ratio_precision,
        timezone_name=sched.timezone,
    )

    records = load_redis_hash_records(input_path, key_prefix=record_prefix)
    if verify_input_path is not None:
        secondary = load_redis_hash_records(verify_input_path, key_prefix=record_prefix)
        _verify_parity(records, secondary)

    by_date: dict[str, list[_LegacySample]] = defaultdict(list)
    for key, fields in records.items():
        trade_date, sample = _extract_sample(key, fields, tz)
        by_date[trade_date].append(sample)

    written_days: list[str] = []
    skipped_holiday_days: list[str] = []
    total_written_ticks = 0

    for trade_date in sorted(by_date):
        open_ts, final_end_ts = _session_window_bounds(trade_date, sched, cal, tz)
        day_ticks = _build_day_ticks(
            trade_date,
            by_date[trade_date],
            open_ts=open_ts,
            final_end_ts=final_end_ts,
            sched=sched,
            upstream=upstream,
        )
        if day_ticks is None:
            skipped_holiday_days.append(trade_date)
            continue

        write_day_archive_gz(archive_dir, trade_date, day_ticks)
        written_days.append(trade_date)
        total_written_ticks += len(day_ticks)

        # Round-trip schema + multi-tier aggregation verification
        reloaded = read_day_archive_gz(archive_dir, trade_date)
        if len(reloaded) != len(day_ticks):
            raise RuntimeError(
                f"Archive count mismatch on {trade_date}: wrote {len(day_ticks)}, read {len(reloaded)}"
            )
        for tier in tiers_cfg.allowed_tiers:
            windows = aggregate_day_ticks(
                reloaded, tier=tier, rule=tier_rule, include_unclosed_last_window=True
            )
            if not windows:
                raise RuntimeError(f"Empty tier={tier}s aggregation for {trade_date}")

    return TranscriptionSummary(
        source_records=len(records),
        days_discovered=len(by_date),
        written_days=written_days,
        skipped_holiday_days=skipped_holiday_days,
        total_written_ticks=total_written_ticks,
        verified_days=len(written_days),
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Transcribe legacy Redis RDB/AOF history into v2 YYYY-MM-DD.json.gz archives"
    )
    parser.add_argument("--input", required=True, help="Primary Redis .rdb or .aof path")
    parser.add_argument(
        "--verify-input",
        default=None,
        help="Optional secondary .aof or .rdb path for exact parity cross-check",
    )
    parser.add_argument(
        "--record-prefix",
        required=True,
        help="Redis hash key prefix for breadth records (e.g. breadth_momentum:record:)",
    )
    parser.add_argument(
        "--config-dir",
        default=str(PROJECT_ROOT / "config"),
        help="Config directory containing YAML config files",
    )
    args = parser.parse_args()

    summary = transcribe_history(
        input_path=Path(args.input),
        verify_input_path=Path(args.verify_input) if args.verify_input else None,
        record_prefix=args.record_prefix,
        project_root=PROJECT_ROOT,
        config_dir=Path(args.config_dir),
    )
    first_day = summary.written_days[0] if summary.written_days else "NONE"
    last_day = summary.written_days[-1] if summary.written_days else "NONE"
    print(
        f"[OK] Transcribed records={summary.source_records} days_discovered={summary.days_discovered} "
        f"written_days={len(summary.written_days)} range={first_day}..{last_day} "
        f"skipped_holiday_days={summary.skipped_holiday_days} "
        f"total_5s_ticks={summary.total_written_ticks} verified_days={summary.verified_days}"
    )


if __name__ == "__main__":
    main()

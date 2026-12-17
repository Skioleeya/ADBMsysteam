from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml

from app.L0_domain.indicators import SegmentWeights

FORBIDDEN_REF_KEYS = frozenset({"$ref", "include", "extends", "import"})
CLOCK_TIME_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d$")
WEIGHT_KEYS = ("up0", "up0_3", "up3_5", "up5", "down0_3", "down3_5", "down5")


class ConfigError(ValueError):
    """Raised immediately when any config file is missing, malformed, or violates schema."""


@dataclass(frozen=True)
class UpstreamConfig:
    data_url: str
    connect_timeout_sec: float
    read_timeout_sec: float
    secrets_path: str
    demo_mode: bool
    snapshot_reset_min_count: int
    snapshot_reset_grace_sec: int
    allowed_auth_headers: tuple[str, ...]
    headers: dict[str, str]


@dataclass(frozen=True)
class ScheduleConfig:
    timezone: str
    base_interval_sec: int
    wake_lead_sec: int
    market_open_time: str
    market_close_normal_time: str
    market_close_early_time: str
    early_close_july3_enabled: bool
    waking_poll_sec: int
    idle_check_sec: int
    close_final_delay_sec: int
    heartbeat_sec: int
    sse_retry_ms: int


@dataclass(frozen=True)
class TiersConfig:
    allowed_tiers: tuple[int, ...]
    default_tier: int


@dataclass(frozen=True)
class IndicatorsConfig:
    segment_weights: SegmentWeights
    bull_threshold: float
    bear_threshold: float
    delta_window_sec: int
    ratio_precision: int
    ad_ratio_precision: int
    default_alert_bm_threshold: int
    default_alert_net_change_threshold: int
    alert_debounce_sec: int


@dataclass(frozen=True)
class HealthConfig:
    stale_after_failures: int


@dataclass(frozen=True)
class StorageConfig:
    sqlite_path: str
    archive_dir: str
    busy_timeout_ms: int
    retain_hot_days: int


@dataclass(frozen=True)
class ServerConfig:
    host: str
    port: int
    max_sse_clients: int
    subscriber_queue_size: int
    auth_enabled: bool
    auth_secrets_path: str


def _reject_cross_references(node: Any, file_label: str) -> None:
    if isinstance(node, dict):
        for key, val in node.items():
            if str(key) in FORBIDDEN_REF_KEYS:
                raise ConfigError(f"配置非法: {file_label} 禁止跨文件引用指令 {key!r}")
            _reject_cross_references(val, file_label)
    elif isinstance(node, list):
        for item in node:
            _reject_cross_references(item, file_label)


def _read_yaml_mapping(path: Path) -> dict[str, Any]:
    label = path.as_posix()
    if not path.is_file():
        raise ConfigError(f"配置缺失: 文件不存在 {label}")
    raw_text = path.read_text(encoding="utf-8")
    try:
        parsed = yaml.safe_load(raw_text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"配置非法: {label} YAML 解析失败: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ConfigError(f"配置非法: {label} 根节点必须为键值映射（dict）")
    _reject_cross_references(parsed, label)
    return parsed


def _require_key(mapping: dict[str, Any], key: str, label: str, expected: str) -> Any:
    if key not in mapping or mapping[key] is None:
        raise ConfigError(f"配置缺失: {label} 缺少键 {key}（期望 {expected}）")
    return mapping[key]


def _require_str(mapping: dict[str, Any], key: str, label: str) -> str:
    val = _require_key(mapping, key, label, "非空 str")
    if not isinstance(val, str) or not val.strip():
        raise ConfigError(f"配置非法: {label} 键 {key} 必须为非空 str")
    return val.strip()


def _require_bool(mapping: dict[str, Any], key: str, label: str) -> bool:
    val = _require_key(mapping, key, label, "bool")
    if not isinstance(val, bool):
        raise ConfigError(f"配置非法: {label} 键 {key} 必须为 bool")
    return val


def _require_int(
    mapping: dict[str, Any], key: str, label: str, *, min_val: int | None = None
) -> int:
    val = _require_key(mapping, key, label, "int")
    if isinstance(val, bool) or not isinstance(val, int):
        raise ConfigError(f"配置非法: {label} 键 {key} 必须为 int")
    if min_val is not None and val < min_val:
        raise ConfigError(f"配置非法: {label} 键 {key} 必须 >= {min_val}（当前 {val}）")
    return val


def _require_float(
    mapping: dict[str, Any], key: str, label: str, *, positive: bool = False
) -> float:
    val = _require_key(mapping, key, label, "float")
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ConfigError(f"配置非法: {label} 键 {key} 必须为数值（float）")
    num = float(val)
    if positive and num <= 0.0:
        raise ConfigError(f"配置非法: {label} 键 {key} 必须 > 0（当前 {num}）")
    return num


def _require_clock_str(mapping: dict[str, Any], key: str, label: str) -> str:
    val = _require_str(mapping, key, label)
    if not CLOCK_TIME_RE.match(val):
        raise ConfigError(f"配置非法: {label} 键 {key} 必须为 HH:MM:SS 格式")
    return val


def _require_str_list(mapping: dict[str, Any], key: str, label: str) -> tuple[str, ...]:
    raw_list = _require_key(mapping, key, label, "list[str]")
    if not isinstance(raw_list, list) or not raw_list:
        raise ConfigError(f"配置非法: {label} 键 {key} 必须为非空列表")
    items: list[str] = []
    for item in raw_list:
        if not isinstance(item, str) or not item.strip():
            raise ConfigError(f"配置非法: {label} 键 {key} 元素必须为非空 str")
        items.append(item.strip().lower())
    return tuple(items)


def _reject_extra_keys(mapping: dict[str, Any], allowed: set[str], label: str) -> None:
    extra = sorted(set(mapping.keys()) - allowed)
    if extra:
        raise ConfigError(f"配置非法: {label} 含未声明或跨模块键 {extra}")


def load_upstream_config(path: Path) -> UpstreamConfig:
    label = path.as_posix()
    raw = _read_yaml_mapping(path)
    _reject_extra_keys(
        raw,
        {
            "data_url",
            "connect_timeout_sec",
            "read_timeout_sec",
            "secrets_path",
            "demo_mode",
            "snapshot_reset_min_count",
            "snapshot_reset_grace_sec",
            "allowed_auth_headers",
            "headers",
        },
        label,
    )
    headers_raw = _require_key(raw, "headers", label, "dict[str, str]")
    if not isinstance(headers_raw, dict) or not headers_raw:
        raise ConfigError(f"配置非法: {label} 键 headers 必须为非空 dict")
    headers: dict[str, str] = {}
    for k, v in headers_raw.items():
        if not isinstance(k, str) or not isinstance(v, str) or not k.strip() or not v.strip():
            raise ConfigError(f"配置非法: {label} headers 键值必须均为非空 str")
        headers[k.strip()] = v
    return UpstreamConfig(
        data_url=_require_str(raw, "data_url", label),
        connect_timeout_sec=_require_float(raw, "connect_timeout_sec", label, positive=True),
        read_timeout_sec=_require_float(raw, "read_timeout_sec", label, positive=True),
        secrets_path=_require_str(raw, "secrets_path", label),
        demo_mode=_require_bool(raw, "demo_mode", label),
        snapshot_reset_min_count=_require_int(raw, "snapshot_reset_min_count", label, min_val=0),
        snapshot_reset_grace_sec=_require_int(raw, "snapshot_reset_grace_sec", label, min_val=0),
        allowed_auth_headers=_require_str_list(raw, "allowed_auth_headers", label),
        headers=headers,
    )


def load_schedule_config(path: Path) -> ScheduleConfig:
    label = path.as_posix()
    raw = _read_yaml_mapping(path)
    _reject_extra_keys(
        raw,
        {
            "timezone",
            "base_interval_sec",
            "wake_lead_sec",
            "market_open_time",
            "market_close_normal_time",
            "market_close_early_time",
            "early_close_july3_enabled",
            "waking_poll_sec",
            "idle_check_sec",
            "close_final_delay_sec",
            "heartbeat_sec",
            "sse_retry_ms",
        },
        label,
    )
    tz_name = _require_str(raw, "timezone", label)
    try:
        ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as exc:
        raise ConfigError(f"配置非法: {label} 无效时区 {tz_name!r}") from exc
    return ScheduleConfig(
        timezone=tz_name,
        base_interval_sec=_require_int(raw, "base_interval_sec", label, min_val=1),
        wake_lead_sec=_require_int(raw, "wake_lead_sec", label, min_val=1),
        market_open_time=_require_clock_str(raw, "market_open_time", label),
        market_close_normal_time=_require_clock_str(raw, "market_close_normal_time", label),
        market_close_early_time=_require_clock_str(raw, "market_close_early_time", label),
        early_close_july3_enabled=_require_bool(raw, "early_close_july3_enabled", label),
        waking_poll_sec=_require_int(raw, "waking_poll_sec", label, min_val=1),
        idle_check_sec=_require_int(raw, "idle_check_sec", label, min_val=1),
        close_final_delay_sec=_require_int(raw, "close_final_delay_sec", label, min_val=0),
        heartbeat_sec=_require_int(raw, "heartbeat_sec", label, min_val=1),
        sse_retry_ms=_require_int(raw, "sse_retry_ms", label, min_val=1),
    )


def load_tiers_config(path: Path) -> TiersConfig:
    label = path.as_posix()
    raw = _read_yaml_mapping(path)
    _reject_extra_keys(raw, {"allowed_tiers", "default_tier"}, label)
    tiers_raw = _require_key(raw, "allowed_tiers", label, "list[int]")
    if not isinstance(tiers_raw, list) or not tiers_raw:
        raise ConfigError(f"配置非法: {label} allowed_tiers 必须为非空列表")
    tiers: list[int] = []
    for item in tiers_raw:
        if isinstance(item, bool) or not isinstance(item, int) or item < 1:
            raise ConfigError(f"配置非法: {label} allowed_tiers 元素必须为正整数")
        tiers.append(item)
    default_tier = _require_int(raw, "default_tier", label, min_val=1)
    if default_tier not in tiers:
        raise ConfigError(f"配置非法: {label} default_tier ({default_tier}) 不在 allowed_tiers 中")
    return TiersConfig(allowed_tiers=tuple(sorted(set(tiers))), default_tier=default_tier)


def load_indicators_config(path: Path) -> IndicatorsConfig:
    label = path.as_posix()
    raw = _read_yaml_mapping(path)
    _reject_extra_keys(
        raw,
        {
            "segment_weights",
            "bull_threshold",
            "bear_threshold",
            "delta_window_sec",
            "ratio_precision",
            "ad_ratio_precision",
            "default_alert_bm_threshold",
            "default_alert_net_change_threshold",
            "alert_debounce_sec",
        },
        label,
    )
    weights_raw = _require_key(raw, "segment_weights", label, "dict[str, int]")
    if not isinstance(weights_raw, dict):
        raise ConfigError(f"配置非法: {label} segment_weights 必须为 dict")
    _reject_extra_keys(weights_raw, set(WEIGHT_KEYS), f"{label}#segment_weights")
    parsed_weights = {
        k: _require_int(weights_raw, k, f"{label}#segment_weights") for k in WEIGHT_KEYS
    }
    bull = _require_float(raw, "bull_threshold", label)
    bear = _require_float(raw, "bear_threshold", label)
    if bear >= bull:
        raise ConfigError(f"配置非法: {label} bear_threshold 必须小于 bull_threshold")
    return IndicatorsConfig(
        segment_weights=SegmentWeights(**parsed_weights),
        bull_threshold=bull,
        bear_threshold=bear,
        delta_window_sec=_require_int(raw, "delta_window_sec", label, min_val=1),
        ratio_precision=_require_int(raw, "ratio_precision", label, min_val=0),
        ad_ratio_precision=_require_int(raw, "ad_ratio_precision", label, min_val=0),
        default_alert_bm_threshold=_require_int(raw, "default_alert_bm_threshold", label, min_val=1),
        default_alert_net_change_threshold=_require_int(
            raw, "default_alert_net_change_threshold", label, min_val=1
        ),
        alert_debounce_sec=_require_int(raw, "alert_debounce_sec", label, min_val=1),
    )


def load_health_config(path: Path) -> HealthConfig:
    label = path.as_posix()
    raw = _read_yaml_mapping(path)
    _reject_extra_keys(raw, {"stale_after_failures"}, label)
    return HealthConfig(
        stale_after_failures=_require_int(raw, "stale_after_failures", label, min_val=1)
    )


def load_storage_config(path: Path) -> StorageConfig:
    label = path.as_posix()
    raw = _read_yaml_mapping(path)
    _reject_extra_keys(
        raw, {"sqlite_path", "archive_dir", "busy_timeout_ms", "retain_hot_days"}, label
    )
    return StorageConfig(
        sqlite_path=_require_str(raw, "sqlite_path", label),
        archive_dir=_require_str(raw, "archive_dir", label),
        busy_timeout_ms=_require_int(raw, "busy_timeout_ms", label, min_val=1),
        retain_hot_days=_require_int(raw, "retain_hot_days", label, min_val=1),
    )


def load_server_config(path: Path) -> ServerConfig:
    label = path.as_posix()
    raw = _read_yaml_mapping(path)
    _reject_extra_keys(
        raw,
        {
            "host",
            "port",
            "max_sse_clients",
            "subscriber_queue_size",
            "auth_enabled",
            "auth_secrets_path",
        },
        label,
    )
    port = _require_int(raw, "port", label, min_val=1)
    if port > 65535:
        raise ConfigError(f"配置非法: {label} port 超出 1..65535")
    return ServerConfig(
        host=_require_str(raw, "host", label),
        port=port,
        max_sse_clients=_require_int(raw, "max_sse_clients", label, min_val=1),
        subscriber_queue_size=_require_int(raw, "subscriber_queue_size", label, min_val=1),
        auth_enabled=_require_bool(raw, "auth_enabled", label),
        auth_secrets_path=_require_str(raw, "auth_secrets_path", label),
    )

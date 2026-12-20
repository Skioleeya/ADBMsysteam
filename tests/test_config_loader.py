from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from app.L1_infra.config_loader import (
    ConfigError,
    load_health_config,
    load_indicators_config,
    load_schedule_config,
    load_server_config,
    load_storage_config,
    load_tiers_config,
    load_upstream_config,
)
from app.L3_api.main import build_runtime

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_real_configs_load_cleanly() -> None:
    cfg_dir = PROJECT_ROOT / "config"
    up = load_upstream_config(cfg_dir / "upstream.yaml")
    sched = load_schedule_config(cfg_dir / "schedule.yaml")
    tiers = load_tiers_config(cfg_dir / "tiers.yaml")
    ind = load_indicators_config(cfg_dir / "indicators.yaml")
    health = load_health_config(cfg_dir / "health.yaml")
    storage = load_storage_config(cfg_dir / "storage.yaml")
    server = load_server_config(cfg_dir / "server.yaml")

    assert sched.base_interval_sec == 5
    assert sched.timezone == "America/New_York"
    assert tiers.allowed_tiers == (5, 30, 60)
    assert tiers.default_tier == 5
    assert ind.bull_threshold == 0.25
    assert ind.bear_threshold == -0.25
    assert health.stale_after_failures == 2
    assert storage.retain_hot_days >= 1
    assert server.port == 8000
    assert server.auth_enabled is True
    assert "cookie" in up.allowed_auth_headers


def test_missing_key_raises_config_error(tmp_path: Path) -> None:
    cfg_file = tmp_path / "health.yaml"
    cfg_file.write_text("{}\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="缺少键 stale_after_failures"):
        load_health_config(cfg_file)


def test_cross_reference_directive_is_rejected(tmp_path: Path) -> None:
    cfg_file = tmp_path / "tiers.yaml"
    cfg_file.write_text(
        "allowed_tiers: [5, 30, 60]\ndefault_tier: 5\n$ref: other.yaml\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="禁止跨文件引用"):
        load_tiers_config(cfg_file)


def test_invalid_bear_ge_bull_rejected(tmp_path: Path) -> None:
    cfg_file = tmp_path / "indicators.yaml"
    cfg_file.write_text(
        (PROJECT_ROOT / "config" / "indicators.yaml")
        .read_text(encoding="utf-8")
        .replace("bear_threshold: -0.25", "bear_threshold: 0.30"),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="bear_threshold 必须小于 bull_threshold"):
        load_indicators_config(cfg_file)


def test_cross_config_tier_mismatch_fails_fast(tmp_path: Path) -> None:
    cfg_dst = tmp_path / "config"
    shutil.copytree(PROJECT_ROOT / "config", cfg_dst)
    (cfg_dst / "tiers.yaml").write_text(
        "allowed_tiers: [5, 17, 60]\ndefault_tier: 5\n", encoding="utf-8"
    )
    with pytest.raises(ConfigError, match="跨配置约束冲突"):
        build_runtime(tmp_path, config_dir=cfg_dst)

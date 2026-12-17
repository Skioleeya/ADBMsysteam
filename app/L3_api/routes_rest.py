from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.L0_domain.tier_view import aggregate_day_ticks
from app.L1_infra.archive_reader import (
    ArchiveCorruptError,
    ArchiveNotFoundError,
    list_archived_dates,
    read_day_archive_gz,
)
from app.L1_infra.config_loader import ConfigError
from app.L1_infra.longbridge_parser import UpstreamAuthError, UpstreamTransientError
from app.L3_api.auth_hook import verify_request_access

router = APIRouter(prefix="/api", dependencies=[Depends(verify_request_access)])

HTTP_422 = status.HTTP_422_UNPROCESSABLE_CONTENT


class CredentialsUpdateRequest(BaseModel):
    headers: dict[str, str] = Field(min_length=1)
    replace: bool = False
    skip_probe: bool = False


def _resolve_tier(request: Request, tier: int | None) -> int:
    tiers_cfg = request.app.state.runtime.tiers_cfg
    chosen = tiers_cfg.default_tier if tier is None else tier
    if chosen not in tiers_cfg.allowed_tiers:
        raise HTTPException(
            status_code=HTTP_422,
            detail=f"不支持的档位 tier={chosen}，允许值: {list(tiers_cfg.allowed_tiers)}",
        )
    return chosen


@router.get("/health")
def get_health(request: Request) -> dict[str, Any]:
    runtime = request.app.state.runtime
    snap = runtime.orchestrator.get_health_snapshot()
    payload = asdict(snap)
    payload["active_sse_clients"] = runtime.broadcaster.active_client_count
    payload["base_interval_sec"] = runtime.schedule_cfg.base_interval_sec
    payload["allowed_tiers"] = list(runtime.tiers_cfg.allowed_tiers)
    payload["default_tier"] = runtime.tiers_cfg.default_tier
    payload["bull_threshold"] = runtime.indicators_cfg.bull_threshold
    payload["bear_threshold"] = runtime.indicators_cfg.bear_threshold
    payload["default_alert_bm_threshold"] = runtime.indicators_cfg.default_alert_bm_threshold
    payload["default_alert_net_change_threshold"] = (
        runtime.indicators_cfg.default_alert_net_change_threshold
    )
    payload["alert_debounce_sec"] = runtime.indicators_cfg.alert_debounce_sec
    payload["allowed_auth_headers"] = list(runtime.upstream_cfg.allowed_auth_headers)
    return payload


@router.get("/archives")
def get_archives(request: Request) -> dict[str, Any]:
    runtime = request.app.state.runtime
    dates = list_archived_dates(runtime.archive_dir)
    return {"dates": dates}


@router.get("/archive/{trade_date}")
def get_archive_by_date(
    trade_date: str,
    request: Request,
    tier: int | None = Query(default=None),
) -> dict[str, Any]:
    runtime = request.app.state.runtime
    resolved_tier = _resolve_tier(request, tier)

    try:
        raw_ticks = read_day_archive_gz(runtime.archive_dir, trade_date)
    except ValueError as exc:
        raise HTTPException(status_code=HTTP_422, detail=str(exc)) from exc
    except ArchiveNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ArchiveCorruptError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc

    window_ticks = aggregate_day_ticks(
        raw_ticks,
        tier=resolved_tier,
        rule=runtime.tier_rule,
        include_unclosed_last_window=True,
    )
    return {
        "trade_date": trade_date,
        "tier": resolved_tier,
        "tick_count": len(window_ticks),
        "ticks": [wt.to_payload() for wt in window_ticks],
    }


@router.post("/admin/credentials")
async def update_upstream_credentials(
    body: CredentialsUpdateRequest,
    request: Request,
) -> dict[str, Any]:
    """
    Hot-update Longbridge auth headers, probe upstream immediately, persist atomically,
    and resume collection if the state machine was HALTED due to 401/403.
    """
    runtime = request.app.state.runtime
    allowed = set(runtime.upstream_cfg.allowed_auth_headers)
    cleaned: dict[str, str] = {}
    for raw_k, raw_v in body.headers.items():
        norm_k = raw_k.strip().lower()
        if norm_k not in allowed:
            raise HTTPException(
                status_code=HTTP_422,
                detail=f"不允许的请求头字段: {raw_k!r}，允许字段: {sorted(allowed)}",
            )
        val = raw_v.strip()
        if val:
            cleaned[norm_k] = val

    if not cleaned:
        raise HTTPException(status_code=HTTP_422, detail="凭证更新内容不能为空")

    try:
        snap = await runtime.orchestrator.hot_update_credentials(
            cleaned,
            replace=body.replace,
            skip_probe=body.skip_probe,
        )
    except ConfigError as exc:
        raise HTTPException(status_code=HTTP_422, detail=str(exc)) from exc
    except UpstreamAuthError as exc:
        raise HTTPException(status_code=HTTP_422, detail=f"新凭证上游探针鉴权失败: {exc}") from exc
    except UpstreamTransientError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"新凭证上游探针连接失败: {exc}",
        ) from exc

    return {"ok": True, "health": asdict(snap)}

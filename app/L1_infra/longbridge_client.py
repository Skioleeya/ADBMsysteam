from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.L1_infra.config_loader import UpstreamConfig
from app.L1_infra.longbridge_parser import (
    RawUsCounts,
    UpstreamAuthError,
    UpstreamTransientError,
    parse_longbridge_breadth,
)

HTTP_OK = 200
HTTP_AUTH_ERRORS = frozenset({401, 403})
HTTP_SERVER_ERROR_MIN = 500


@dataclass(frozen=True)
class UpstreamPollResult:
    counts: RawUsCounts
    latency_ms: int


class LongbridgeClient:
    """Async HTTP client for Longbridge US breadth endpoint with hot-updatable auth headers."""

    def __init__(
        self,
        config: UpstreamConfig,
        *,
        auth_headers: dict[str, str],
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._cfg = config
        self._transport = transport
        self._auth_headers = dict(auth_headers)
        self._client = self._build_client(self._auth_headers)

    def _build_client(self, auth_headers: dict[str, str]) -> httpx.AsyncClient:
        merged_headers = dict(self._cfg.headers)
        merged_headers.update(auth_headers)
        timeout = httpx.Timeout(
            timeout=self._cfg.read_timeout_sec,
            connect=self._cfg.connect_timeout_sec,
        )
        return httpx.AsyncClient(
            headers=merged_headers,
            timeout=timeout,
            transport=self._transport,
            follow_redirects=False,
        )

    @property
    def has_credentials(self) -> bool:
        return bool(self._auth_headers)

    def current_header_keys(self) -> list[str]:
        return sorted(self._auth_headers.keys())

    async def aclose(self) -> None:
        await self._client.aclose()

    @staticmethod
    def _elapsed_ms(started: float) -> int:
        return max(1, round((time.perf_counter() - started) * 1000))

    async def _request_with_client(
        self, client: httpx.AsyncClient
    ) -> tuple[Any, int]:
        started = time.perf_counter()
        try:
            response = await client.get(self._cfg.data_url)
        except httpx.TimeoutException as exc:
            elapsed = self._elapsed_ms(started)
            raise UpstreamTransientError(f"Longbridge 请求超时 ({elapsed}ms): {exc}") from exc
        except httpx.TransportError as exc:
            elapsed = self._elapsed_ms(started)
            raise UpstreamTransientError(f"Longbridge 网络异常 ({elapsed}ms): {exc}") from exc

        elapsed = self._elapsed_ms(started)
        code = response.status_code
        if code in HTTP_AUTH_ERRORS:
            raise UpstreamAuthError(f"Longbridge 上游鉴权失败 HTTP {code}")
        if code >= HTTP_SERVER_ERROR_MIN or code == 429:
            raise UpstreamTransientError(f"Longbridge 上游临时错误 HTTP {code}")
        if code != HTTP_OK:
            raise UpstreamTransientError(f"Longbridge 非预期状态码 HTTP {code}")

        try:
            payload = response.json()
        except (json.JSONDecodeError, ValueError) as exc:
            raise UpstreamTransientError(f"Longbridge JSON 解析失败: {exc}") from exc
        return payload, elapsed

    async def fetch_snapshot(self) -> UpstreamPollResult:
        """Fetch latest US breadth snapshot using current credentials (or synthetic demo payload)."""
        if self._cfg.demo_mode:
            return UpstreamPollResult(counts=self._demo_counts(), latency_ms=12)
        payload, latency_ms = await self._request_with_client(self._client)
        counts = parse_longbridge_breadth(payload)
        return UpstreamPollResult(counts=counts, latency_ms=latency_ms)

    async def probe_and_apply_credentials(
        self,
        new_headers: dict[str, str],
        *,
        replace: bool = False,
        skip_probe: bool = False,
    ) -> UpstreamPollResult | None:
        """
        Validate candidate auth headers against Longbridge before swapping active client.
        Raises UpstreamAuthError / UpstreamTransientError if probe fails.
        """
        merged = {} if replace else dict(self._auth_headers)
        for k, v in new_headers.items():
            norm = k.strip().lower()
            if v.strip():
                merged[norm] = v.strip()

        probe_result: UpstreamPollResult | None = None
        if not skip_probe and not self._cfg.demo_mode:
            candidate_client = self._build_client(merged)
            try:
                payload, latency_ms = await self._request_with_client(candidate_client)
                counts = parse_longbridge_breadth(payload)
                probe_result = UpstreamPollResult(counts=counts, latency_ms=latency_ms)
            finally:
                await candidate_client.aclose()

        old_client = self._client
        self._auth_headers = merged
        self._client = self._build_client(merged)
        await old_client.aclose()
        return probe_result

    def get_active_headers_copy(self) -> dict[str, str]:
        return dict(self._auth_headers)

    @staticmethod
    def _demo_counts() -> RawUsCounts:
        return RawUsCounts(
            up5=random.randint(80, 180),
            up3_5=random.randint(150, 320),
            up0_3=random.randint(600, 1200),
            down0_3=random.randint(600, 1200),
            down3_5=random.randint(120, 280),
            down5=random.randint(70, 160),
            flat=0,
        )

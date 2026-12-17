from __future__ import annotations

from dataclasses import dataclass
from typing import Any

DIRECT_BUCKET_KEYS = ("up5", "up3_5", "up0_3", "down0_3", "down3_5", "down5")


class UpstreamAuthError(RuntimeError):
    """Raised ONLY on HTTP 401/403 or explicit upstream auth rejection; halts polling immediately."""


class UpstreamTransientError(RuntimeError):
    """Raised on timeouts, 5xx, 429, or temporary payload anomalies; marks STALE and keeps polling."""


@dataclass(frozen=True)
class RawUsCounts:
    up5: int
    up3_5: int
    up0_3: int
    down0_3: int
    down3_5: int
    down5: int
    flat: int

    @property
    def adv(self) -> int:
        return self.up5 + self.up3_5 + self.up0_3

    @property
    def dec(self) -> int:
        return self.down5 + self.down3_5 + self.down0_3


def _parse_non_negative_int(raw_val: Any, *, field_name: str) -> int:
    if isinstance(raw_val, bool):
        raise UpstreamTransientError(f"字段 {field_name} 类型非法 (bool)")
    if isinstance(raw_val, int):
        parsed = raw_val
    elif isinstance(raw_val, str):
        cleaned = raw_val.replace(",", "").strip()
        if not cleaned or not cleaned.isdigit():
            raise UpstreamTransientError(f"字段 {field_name} 非合法非负整数字符串: {raw_val!r}")
        parsed = int(cleaned)
    else:
        raise UpstreamTransientError(f"字段 {field_name} 类型非法: {raw_val!r}")
    if parsed < 0:
        raise UpstreamTransientError(f"字段 {field_name} 不得为负数: {parsed}")
    return parsed


def _check_auth_code_in_json(payload: dict[str, Any]) -> None:
    code = payload.get("code")
    if code is None or code == 0:
        return
    msg = str(payload.get("message") or payload.get("msg") or "")
    lowered = msg.lower()
    if code in (401, 403) or any(
        token in lowered for token in ("unauthorized", "forbidden", "token", "expired", "auth")
    ):
        raise UpstreamAuthError(f"Longbridge 上游返回鉴权失败 code={code}: {msg}")
    raise UpstreamTransientError(f"Longbridge 上游返回业务错误 code={code}: {msg}")


def parse_longbridge_breadth(payload: Any) -> RawUsCounts:
    """
    Parse Longbridge US breadth response into RawUsCounts.
    Supports Longbridge counter schema (`rise_less_than_three`, ...) and direct bucket schema.
    """
    if not isinstance(payload, dict):
        raise UpstreamTransientError("Longbridge 响应根节点非 JSON 对象")

    _check_auth_code_in_json(payload)

    data_obj = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    if not isinstance(data_obj, dict):
        raise UpstreamTransientError("Longbridge 响应缺少有效数据对象")

    if "rise_less_than_three" in data_obj:
        required = (
            "rise_more_than_seven",
            "rise_five_to_seven",
            "rise_three_to_five",
            "rise_less_than_three",
            "fall_more_than_seven",
            "fall_five_to_seven",
            "fall_three_to_five",
            "fall_less_than_three",
        )
        missing = [k for k in required if k not in data_obj or data_obj[k] is None]
        if missing:
            raise UpstreamTransientError(f"Longbridge counter 响应缺失字段: {missing}")

        vals = {k: _parse_non_negative_int(data_obj[k], field_name=k) for k in required}
        counts = RawUsCounts(
            up5=vals["rise_more_than_seven"] + vals["rise_five_to_seven"],
            up3_5=vals["rise_three_to_five"],
            up0_3=vals["rise_less_than_three"],
            down0_3=vals["fall_less_than_three"],
            down3_5=vals["fall_three_to_five"],
            down5=vals["fall_more_than_seven"] + vals["fall_five_to_seven"],
            flat=0,  # Explicitly ignore flatline/halted counts matching US breadth rule
        )
    else:
        missing = [k for k in DIRECT_BUCKET_KEYS if k not in data_obj or data_obj[k] is None]
        if missing:
            raise UpstreamTransientError(f"Longbridge 响应缺失分档字段: {missing}")
        vals = {k: _parse_non_negative_int(data_obj[k], field_name=k) for k in DIRECT_BUCKET_KEYS}
        flat_raw = data_obj.get("flat", 0)
        flat_val = _parse_non_negative_int(flat_raw, field_name="flat") if flat_raw is not None else 0
        counts = RawUsCounts(
            up5=vals["up5"],
            up3_5=vals["up3_5"],
            up0_3=vals["up0_3"],
            down0_3=vals["down0_3"],
            down3_5=vals["down3_5"],
            down5=vals["down5"],
            flat=flat_val,
        )

    if counts.adv + counts.dec <= 0:
        raise UpstreamTransientError(f"Longbridge 涨跌样本总数为 0 (adv={counts.adv}, dec={counts.dec})")
    return counts

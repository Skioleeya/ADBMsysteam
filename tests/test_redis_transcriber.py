from __future__ import annotations

import shutil
import struct
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.L1_infra.archive_reader import list_archived_dates, read_day_archive_gz
from app.L1_infra.redis_rdb_reader import RedisDumpFormatError, load_redis_hash_records
from app.L1_infra.redis_resp_reader import RespFormatError
from scripts.transcribe_redis_history import transcribe_history

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ET = ZoneInfo("America/New_York")


def _encode_len(val: int) -> bytes:
    if val < 64:
        return bytes([val])
    return bytes([0x40 | ((val >> 8) & 0x3F), val & 0xFF])


def _encode_str(raw: bytes) -> bytes:
    return _encode_len(len(raw)) + raw


def _encode_ziplist(items: list[bytes]) -> bytes:
    body = bytearray()
    prevlen = 0
    for item in items:
        assert prevlen < 254
        body.append(prevlen)
        entry_len = len(item)
        assert entry_len < 64
        body.append(entry_len)
        body.extend(item)
        prevlen = 2 + entry_len
    total_len = 10 + len(body) + 1
    header = struct.pack("<IIH", total_len, 10, len(items))
    return header + bytes(body) + b"\xFF"


def _build_rdb_blob(hashes: dict[str, dict[str, str]]) -> bytes:
    out = bytearray(b"REDIS0009")
    out.extend(b"\xFA" + _encode_str(b"redis-ver") + _encode_str(b"6.0.16"))
    out.extend(b"\xFE\x00")
    for idx, (key, fields) in enumerate(hashes.items()):
        if idx % 2 == 0:
            # HASH_ZIPLIST encoding (type 13)
            flat_items: list[bytes] = []
            for fk, fv in fields.items():
                flat_items.extend([fk.encode("utf-8"), fv.encode("utf-8")])
            out.append(13)
            out.extend(_encode_str(key.encode("utf-8")))
            out.extend(_encode_str(_encode_ziplist(flat_items)))
        else:
            # Standard HASH encoding (type 4)
            out.append(4)
            out.extend(_encode_str(key.encode("utf-8")))
            out.extend(_encode_len(len(fields)))
            for fk, fv in fields.items():
                out.extend(_encode_str(fk.encode("utf-8")))
                out.extend(_encode_str(fv.encode("utf-8")))
    out.append(0xFF)
    out.extend(b"\x00" * 8)
    return bytes(out)


def _encode_resp_hset(key: str, fields: dict[str, str]) -> bytes:
    parts: list[bytes] = [b"HSET", key.encode("utf-8")]
    for fk, fv in fields.items():
        parts.extend([fk.encode("utf-8"), fv.encode("utf-8")])
    buf = bytearray(f"*{len(parts)}\r\n".encode("ascii"))
    for p in parts:
        buf.extend(f"${len(p)}\r\n".encode("ascii"))
        buf.extend(p + b"\r\n")
    return bytes(buf)


def _make_rec(
    dt_str: str, up5: int, up3_5: int, up0_3: int, dn0_3: int, dn3_5: int, dn5: int
) -> tuple[str, dict[str, str]]:
    dt = datetime.fromisoformat(dt_str).astimezone(ET)
    ts_ms = int(dt.timestamp() * 1000) + 3
    key = f"breadth_momentum:record:{ts_ms}"
    fields = {
        "timestamp": dt.isoformat(),
        "timestamp_ms": str(ts_ms),
        "up5": str(up5),
        "up3_5": str(up3_5),
        "up0_3": str(up0_3),
        "down0_3": str(dn0_3),
        "down3_5": str(dn3_5),
        "down5": str(dn5),
        "advancers": str(up5 + up3_5 + up0_3),
        "decliners": str(dn0_3 + dn3_5 + dn5),
        "BM": "0",
        "delta_BM": "0",
        "regime": "Chop",
        "net_breadth": "0",
    }
    return key, fields


def test_transcribe_hybrid_aof_and_rdb_with_cleaning_and_5s_alignment(tmp_path: Path) -> None:
    cfg_dir = tmp_path / "config"
    shutil.copytree(PROJECT_ROOT / "config", cfg_dir)
    arch_dir = tmp_path / "data" / "archive"
    (cfg_dir / "storage.yaml").write_text(
        f"sqlite_path: {(tmp_path / 'data' / 'us.db').as_posix()!r}\n"
        f"archive_dir: {arch_dir.as_posix()!r}\n"
        "busy_timeout_ms: 3000\n"
        "retain_hot_days: 7\n",
        encoding="utf-8",
    )

    records: dict[str, dict[str, str]] = {}
    # 1. Static holiday (2026-01-01): identical snapshot twice -> must be skipped
    for ts in ("2026-01-01T10:00:00-05:00", "2026-01-01T11:00:00-05:00"):
        k, f = _make_rec(ts, 100, 100, 500, 500, 100, 100)
        records[k] = f

    # 2. Normal day (2026-12-18): pre-open zeros + 3s samples in same 5s slot + midday reset + post-close
    day_entries = [
        ("2026-12-18T09:29:54-05:00", 0, 0, 0, 0, 0, 0),
        ("2026-12-18T09:30:06-05:00", 0, 0, 0, 0, 0, 0),
        ("2026-12-18T09:30:12-05:00", 120, 200, 1500, 1300, 150, 90),  # -> slot 09:30:10
        ("2026-12-18T09:30:15-05:00", 130, 210, 1510, 1290, 140, 80),  # -> slot 09:30:15 (older)
        ("2026-12-18T09:30:18-05:00", 145, 220, 1525, 1280, 135, 75),  # -> slot 09:30:15 (wins!)
        ("2026-12-18T10:30:00-05:00", 0, 0, 1000, 900, 100, 0),       # -> snapshot reset anomaly (drop)
        ("2026-12-18T16:00:00-05:00", 400, 300, 2100, 1400, 180, 110), # -> valid close tick
        ("2026-12-18T16:03:00-05:00", 400, 300, 2100, 1400, 180, 110), # -> outside close_final_delay (drop)
    ]
    for tup in day_entries[:5]:
        k, f = _make_rec(*tup)
        records[k] = f
    preamble_blob = _build_rdb_blob(records)

    # Put remaining records into RESP tail of hybrid AOF
    resp_tail = bytearray()
    for tup in day_entries[5:]:
        k, f = _make_rec(*tup)
        records[k] = f
        resp_tail.extend(_encode_resp_hset(k, f))

    # 3. Early close day (2026-11-27): truncate after 13:01 ET
    for tup in (
        ("2026-11-27T09:35:00-05:00", 100, 150, 900, 800, 90, 70),
        ("2026-11-27T13:00:00-05:00", 210, 220, 1400, 1100, 100, 80),
        ("2026-11-27T14:00:00-05:00", 210, 220, 1400, 1100, 100, 80),
    ):
        k, f = _make_rec(*tup)
        records[k] = f
        resp_tail.extend(_encode_resp_hset(k, f))

    rdb_path = tmp_path / "dump.rdb"
    aof_path = tmp_path / "appendonly.aof"
    rdb_path.write_bytes(_build_rdb_blob(records))
    aof_path.write_bytes(preamble_blob + bytes(resp_tail))

    summary = transcribe_history(
        input_path=rdb_path,
        verify_input_path=aof_path,
        record_prefix="breadth_momentum:record:",
        project_root=tmp_path,
        config_dir=cfg_dir,
    )
    assert summary.skipped_holiday_days == ["2026-01-01"]
    assert summary.written_days == ["2026-11-27", "2026-12-18"]
    assert list_archived_dates(arch_dir) == ["2026-12-18", "2026-11-27"]

    dec18 = read_day_archive_gz(arch_dir, "2026-12-18")
    assert len(dec18) == 3  # slots: 09:30:10, 09:30:15 (up5=145 wins), 16:00:00
    assert dec18[1].up5 == 145
    assert dec18[-1].is_close_final is True
    assert all(t.slot_ts % 5 == 0 for t in dec18)

    nov27 = read_day_archive_gz(arch_dir, "2026-11-27")
    assert len(nov27) == 2
    assert nov27[-1].up5 == 210
    assert nov27[-1].is_close_final is True


def test_redis_rdb_reader_fails_fast_on_corrupt_header(tmp_path: Path) -> None:
    bad_resp = tmp_path / "bad.aof"
    bad_resp.write_bytes(b"NOT_REDIS_STREAM")
    with pytest.raises(RespFormatError):
        load_redis_hash_records(bad_resp, key_prefix="breadth_momentum:record:")

    bad_rdb = tmp_path / "bad.rdb"
    bad_rdb.write_bytes(b"REDIS0009\xAA")
    with pytest.raises(RedisDumpFormatError):
        load_redis_hash_records(bad_rdb, key_prefix="breadth_momentum:record:")

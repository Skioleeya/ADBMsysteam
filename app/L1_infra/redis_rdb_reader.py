from __future__ import annotations

import struct
from pathlib import Path

from app.L1_infra.redis_resp_reader import RespFormatError, parse_resp_hset_records

RDB_MAGIC_PREFIX = b"REDIS"
RDB_HEADER_LEN = 9
RDB_CRC_LEN = 8

# Redis RDB opcodes and object types (version 9 / Redis 6.0)
RDB_OP_IDLE = 0xF8
RDB_OP_FREQ = 0xF9
RDB_OP_AUX = 0xFA
RDB_OP_RESIZEDB = 0xFB
RDB_OP_EXPIRETIME_MS = 0xFC
RDB_OP_EXPIRETIME = 0xFD
RDB_OP_SELECTDB = 0xFE
RDB_OP_EOF = 0xFF

RDB_TYPE_STRING = 0
RDB_TYPE_LIST = 1
RDB_TYPE_SET = 2
RDB_TYPE_ZSET = 3
RDB_TYPE_HASH = 4
RDB_TYPE_ZSET2 = 5
RDB_TYPE_ZIPMAP = 9
RDB_TYPE_ZIPLIST = 10
RDB_TYPE_INTSET = 11
RDB_TYPE_ZSET_ZIPLIST = 12
RDB_TYPE_HASH_ZIPLIST = 13
RDB_TYPE_LIST_QUICKLIST = 14


class RedisDumpFormatError(RespFormatError):
    """Raised when a Redis RDB/AOF stream contains invalid headers, opcodes, or encodings."""


def _lzf_decompress(src: bytes, expected_len: int) -> bytes:
    """Decompress Redis RDB LZF-encoded string payload."""
    out = bytearray()
    i = 0
    total = len(src)
    while i < total:
        ctrl = src[i]
        i += 1
        if ctrl < 32:
            lit_len = ctrl + 1
            if i + lit_len > total:
                raise RedisDumpFormatError("Truncated LZF literal run")
            out.extend(src[i : i + lit_len])
            i += lit_len
            continue

        ref_len = ctrl >> 5
        ref_off = (ctrl & 0x1F) << 8
        if ref_len == 7:
            if i >= total:
                raise RedisDumpFormatError("Truncated LZF extended backref length")
            ref_len += src[i]
            i += 1
        if i >= total:
            raise RedisDumpFormatError("Truncated LZF backref offset")
        ref_off += src[i] + 1
        i += 1
        ref_len += 2

        pos = len(out) - ref_off
        if pos < 0:
            raise RedisDumpFormatError(f"Invalid LZF back-reference offset={ref_off}")
        for _ in range(ref_len):
            out.append(out[pos])
            pos += 1

    if len(out) != expected_len:
        raise RedisDumpFormatError(
            f"LZF decompressed length mismatch: got {len(out)}, expected {expected_len}"
        )
    return bytes(out)


class _BufferReader:
    """Zero-copy sequential cursor over an RDB memoryview."""

    def __init__(self, data: memoryview) -> None:
        self._mv = data
        self.pos = 0
        self.end = len(data)

    def read_bytes(self, count: int) -> bytes:
        if self.pos + count > self.end:
            raise RedisDumpFormatError(
                f"Unexpected EOF at offset={self.pos}, requested={count}, total={self.end}"
            )
        chunk = bytes(self._mv[self.pos : self.pos + count])
        self.pos += count
        return chunk

    def read_u8(self) -> int:
        if self.pos >= self.end:
            raise RedisDumpFormatError(f"Unexpected EOF reading uint8 at offset={self.pos}")
        val = self._mv[self.pos]
        self.pos += 1
        return val

    def read_len(self) -> tuple[bool, int]:
        first = self.read_u8()
        kind = (first & 0xC0) >> 6
        if kind == 0:
            return False, first & 0x3F
        if kind == 1:
            return False, ((first & 0x3F) << 8) | self.read_u8()
        if kind == 2:
            if first == 0x80:
                return False, struct.unpack(">I", self.read_bytes(4))[0]
            if first == 0x81:
                return False, struct.unpack(">Q", self.read_bytes(8))[0]
            raise RedisDumpFormatError(
                f"Unsupported 6-bit length encoding flag {first:#x} at offset={self.pos - 1}"
            )
        return True, first & 0x3F

    def read_string(self) -> bytes:
        is_enc, val = self.read_len()
        if not is_enc:
            return self.read_bytes(val)
        if val == 0:
            return str(struct.unpack("<b", self.read_bytes(1))[0]).encode("ascii")
        if val == 1:
            return str(struct.unpack("<h", self.read_bytes(2))[0]).encode("ascii")
        if val == 2:
            return str(struct.unpack("<i", self.read_bytes(4))[0]).encode("ascii")
        if val == 3:
            _, comp_len = self.read_len()
            _, raw_len = self.read_len()
            return _lzf_decompress(self.read_bytes(comp_len), raw_len)
        raise RedisDumpFormatError(f"Unsupported RDB string encoding={val} at offset={self.pos}")


def _decode_ziplist(blob: bytes) -> list[bytes]:
    """Decode Redis ziplist entries as raw byte tokens."""
    if len(blob) < 11:
        raise RedisDumpFormatError(f"Truncated ziplist payload: len={len(blob)}")
    pos = 10  # Skip 4B zlbytes + 4B zltail + 2B zllen header
    entries: list[bytes] = []
    limit = len(blob)

    while pos < limit:
        if blob[pos] == 0xFF:
            return entries
        prevlen = blob[pos]
        pos += 1
        if prevlen == 0xFE:
            pos += 4
        if pos >= limit:
            raise RedisDumpFormatError("Truncated ziplist entry header")

        enc = blob[pos]
        pos += 1
        top2 = enc & 0xC0
        if top2 == 0x00:
            slen = enc & 0x3F
            entries.append(blob[pos : pos + slen])
            pos += slen
        elif top2 == 0x40:
            slen = ((enc & 0x3F) << 8) | blob[pos]
            pos += 1
            entries.append(blob[pos : pos + slen])
            pos += slen
        elif top2 == 0x80:
            slen = struct.unpack_from(">I", blob, pos)[0]
            pos += 4
            entries.append(blob[pos : pos + slen])
            pos += slen
        elif enc == 0xC0:
            entries.append(str(struct.unpack_from("<h", blob, pos)[0]).encode("ascii"))
            pos += 2
        elif enc == 0xD0:
            entries.append(str(struct.unpack_from("<i", blob, pos)[0]).encode("ascii"))
            pos += 4
        elif enc == 0xE0:
            entries.append(str(struct.unpack_from("<q", blob, pos)[0]).encode("ascii"))
            pos += 8
        elif enc == 0xF0:
            val = int.from_bytes(blob[pos : pos + 3], "little", signed=True)
            entries.append(str(val).encode("ascii"))
            pos += 3
        elif enc == 0xFE:
            entries.append(str(struct.unpack_from("<b", blob, pos)[0]).encode("ascii"))
            pos += 1
        elif 0xF1 <= enc <= 0xFD:
            entries.append(str((enc & 0x0F) - 1).encode("ascii"))
        else:
            raise RedisDumpFormatError(f"Unsupported ziplist encoding {enc:#x} at offset={pos - 1}")

    raise RedisDumpFormatError("Ziplist terminated without 0xFF end marker")


def _skip_rdb_object(reader: _BufferReader, obj_type: int, key: str) -> None:
    if obj_type == RDB_TYPE_STRING or obj_type in (
        RDB_TYPE_ZIPMAP,
        RDB_TYPE_ZIPLIST,
        RDB_TYPE_INTSET,
        RDB_TYPE_ZSET_ZIPLIST,
    ):
        reader.read_string()
        return
    if obj_type in (RDB_TYPE_LIST, RDB_TYPE_SET, RDB_TYPE_LIST_QUICKLIST):
        _, count = reader.read_len()
        for _ in range(count):
            reader.read_string()
        return
    if obj_type == RDB_TYPE_ZSET:
        _, count = reader.read_len()
        for _ in range(count):
            reader.read_string()
            slen = reader.read_u8()
            if slen < 253:
                reader.read_bytes(slen)
        return
    if obj_type == RDB_TYPE_ZSET2:
        _, count = reader.read_len()
        for _ in range(count):
            reader.read_string()
            reader.read_bytes(8)
        return
    raise RedisDumpFormatError(
        f"Unsupported RDB value type={obj_type:#x} at offset={reader.pos - 1}, key={key!r}"
    )


def _decode_hash_object(
    reader: _BufferReader, obj_type: int, key: str, *, keep: bool
) -> dict[str, str] | None:
    if obj_type == RDB_TYPE_HASH:
        _, count = reader.read_len()
        fields: dict[str, str] | None = {} if keep else None
        for _ in range(count):
            fk = reader.read_string().decode("utf-8")
            fv = reader.read_string().decode("utf-8")
            if fields is not None:
                fields[fk] = fv
        return fields

    if obj_type == RDB_TYPE_HASH_ZIPLIST:
        raw_blob = reader.read_string()
        if not keep:
            return None
        items = _decode_ziplist(raw_blob)
        if len(items) % 2 != 0:
            raise RedisDumpFormatError(f"Odd ziplist field/value count for key={key!r}")
        return {
            items[i].decode("utf-8"): items[i + 1].decode("utf-8")
            for i in range(0, len(items), 2)
        }

    raise RedisDumpFormatError(f"Expected hash RDB type, got {obj_type:#x}")


def parse_rdb_hash_records(
    blob: bytes, *, key_prefix: str
) -> tuple[int, dict[str, dict[str, str]]]:
    """
    Parse an RDB stream (standalone or AOF preamble) and return `(end_offset, hash_records)`
    for all Hash/HashZiplist keys starting with `key_prefix`.
    """
    if not key_prefix:
        raise ValueError("key_prefix must be non-empty")
    if not blob.startswith(RDB_MAGIC_PREFIX) or len(blob) < RDB_HEADER_LEN:
        raise RedisDumpFormatError("Invalid RDB stream header (expected 'REDIS00xx')")

    reader = _BufferReader(memoryview(blob))
    reader.read_bytes(RDB_HEADER_LEN)
    records: dict[str, dict[str, str]] = {}

    while reader.pos < reader.end:
        op = reader.read_u8()
        if op == RDB_OP_EOF:
            reader.read_bytes(RDB_CRC_LEN)
            return reader.pos, records
        if op == RDB_OP_AUX:
            reader.read_string()
            reader.read_string()
            continue
        if op == RDB_OP_RESIZEDB:
            reader.read_len()
            reader.read_len()
            continue
        if op == RDB_OP_SELECTDB:
            reader.read_len()
            continue

        if op == RDB_OP_EXPIRETIME:
            reader.read_bytes(4)
            op = reader.read_u8()
        elif op == RDB_OP_EXPIRETIME_MS:
            reader.read_bytes(8)
            op = reader.read_u8()

        while op in (RDB_OP_IDLE, RDB_OP_FREQ):
            if op == RDB_OP_IDLE:
                reader.read_len()
            else:
                reader.read_u8()
            op = reader.read_u8()

        key = reader.read_string().decode("utf-8", errors="replace")
        if op in (RDB_TYPE_HASH, RDB_TYPE_HASH_ZIPLIST):
            parsed = _decode_hash_object(reader, op, key, keep=key.startswith(key_prefix))
            if parsed is not None:
                records[key] = parsed
        else:
            _skip_rdb_object(reader, op, key)

    raise RedisDumpFormatError("RDB stream ended without 0xFF EOF opcode")


def load_redis_hash_records(dump_path: Path, *, key_prefix: str) -> dict[str, dict[str, str]]:
    """
    Load all hash records matching `key_prefix` from a Redis RDB file, pure-RESP AOF,
    or hybrid RDB-preamble + RESP-tail AOF file.
    """
    if not dump_path.is_file():
        raise FileNotFoundError(f"Redis dump file not found: {dump_path}")
    blob = dump_path.read_bytes()
    if blob.startswith(RDB_MAGIC_PREFIX):
        end_offset, rdb_records = parse_rdb_hash_records(blob, key_prefix=key_prefix)
        if end_offset < len(blob):
            tail_records = parse_resp_hset_records(
                blob, key_prefix=key_prefix, start_offset=end_offset
            )
            for key, updates in tail_records.items():
                rdb_records.setdefault(key, {}).update(updates)
        return rdb_records
    return parse_resp_hset_records(blob, key_prefix=key_prefix, start_offset=0)

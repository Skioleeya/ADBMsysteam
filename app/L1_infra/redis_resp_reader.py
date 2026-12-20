from __future__ import annotations


class RespFormatError(RuntimeError):
    """Raised when a Redis RESP stream contains truncated or malformed frames."""


def parse_resp_hset_records(
    blob: bytes, *, key_prefix: str, start_offset: int = 0
) -> dict[str, dict[str, str]]:
    """Parse RESP array commands from an AOF tail and extract HSET hash updates matching prefix."""
    if not key_prefix:
        raise ValueError("key_prefix must be non-empty")
    pos = start_offset
    total = len(blob)
    records: dict[str, dict[str, str]] = {}

    while pos < total:
        while pos < total and blob[pos : pos + 1] in (b"\r", b"\n", b" ", b"\t"):
            pos += 1
        if pos >= total:
            break
        if blob[pos : pos + 1] != b"*":
            raise RespFormatError(f"Expected RESP '*' array prefix at offset={pos}")

        line_end = blob.find(b"\r\n", pos + 1)
        if line_end == -1:
            raise RespFormatError(f"Truncated RESP array count at offset={pos}")
        try:
            arg_count = int(blob[pos + 1 : line_end])
        except ValueError as exc:
            raise RespFormatError(f"Invalid RESP array count at offset={pos}") from exc
        if arg_count <= 0:
            raise RespFormatError(f"Non-positive RESP array count={arg_count} at offset={pos}")

        cur = line_end + 2
        args: list[bytes] = []
        for _ in range(arg_count):
            if cur >= total or blob[cur : cur + 1] != b"$":
                raise RespFormatError(f"Expected RESP '$' bulk prefix at offset={cur}")
            len_end = blob.find(b"\r\n", cur + 1)
            if len_end == -1:
                raise RespFormatError(f"Truncated RESP bulk length at offset={cur}")
            try:
                bulk_len = int(blob[cur + 1 : len_end])
            except ValueError as exc:
                raise RespFormatError(f"Invalid RESP bulk length at offset={cur}") from exc
            start = len_end + 2
            end = start + bulk_len
            if end + 2 > total or blob[end : end + 2] != b"\r\n":
                raise RespFormatError(f"Truncated or unterminated RESP bulk at offset={cur}")
            args.append(blob[start:end])
            cur = end + 2

        pos = cur
        if args and args[0].upper() == b"HSET":
            if len(args) < 4 or (len(args) - 2) % 2 != 0:
                raise RespFormatError(f"Malformed HSET arity={len(args)} at offset={pos}")
            key = args[1].decode("utf-8")
            if key.startswith(key_prefix):
                target = records.setdefault(key, {})
                for idx in range(2, len(args), 2):
                    target[args[idx].decode("utf-8")] = args[idx + 1].decode("utf-8")

    return records

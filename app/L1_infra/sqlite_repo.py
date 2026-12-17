from __future__ import annotations

import sqlite3
from pathlib import Path

from app.L0_domain.tick import RawTick

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS us_breadth_ticks (
    slot_ts        INTEGER PRIMARY KEY,
    fetched_at_ms  INTEGER NOT NULL,
    trade_date     TEXT NOT NULL,
    is_close_final INTEGER NOT NULL,
    up5            INTEGER NOT NULL,
    up3_5          INTEGER NOT NULL,
    up0_3          INTEGER NOT NULL,
    down0_3        INTEGER NOT NULL,
    down3_5        INTEGER NOT NULL,
    down5          INTEGER NOT NULL,
    flat           INTEGER NOT NULL,
    latency_ms     INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_us_breadth_trade_date ON us_breadth_ticks(trade_date);
"""


def _row_to_raw_tick(row: sqlite3.Row) -> RawTick:
    return RawTick(
        slot_ts=int(row["slot_ts"]),
        fetched_at_ms=int(row["fetched_at_ms"]),
        trade_date=str(row["trade_date"]),
        is_close_final=bool(row["is_close_final"]),
        up5=int(row["up5"]),
        up3_5=int(row["up3_5"]),
        up0_3=int(row["up0_3"]),
        down0_3=int(row["down0_3"]),
        down3_5=int(row["down3_5"]),
        down5=int(row["down5"]),
        flat=int(row["flat"]),
        latency_ms=int(row["latency_ms"]),
    )


class SqliteTickRepository:
    """Synchronous SQLite WAL repository storing 5s ground-truth US breadth ticks."""

    def __init__(self, db_path: Path, *, busy_timeout_ms: int) -> None:
        if busy_timeout_ms <= 0:
            raise ValueError(f"busy_timeout_ms must be > 0, got {busy_timeout_ms}")
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db_path = db_path
        self._conn = sqlite3.connect(str(db_path))
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode = WAL;")
        self._conn.execute("PRAGMA synchronous = NORMAL;")
        self._conn.execute(f"PRAGMA busy_timeout = {int(busy_timeout_ms)};")
        self._conn.executescript(SCHEMA_SQL)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def verify_writable(self) -> None:
        """Execute an immediate transaction check during WAKING pre-flight."""
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE;")

    def upsert_tick(self, tick: RawTick) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO us_breadth_ticks (
                    slot_ts, fetched_at_ms, trade_date, is_close_final,
                    up5, up3_5, up0_3, down0_3, down3_5, down5, flat, latency_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(slot_ts) DO UPDATE SET
                    fetched_at_ms = excluded.fetched_at_ms,
                    trade_date = excluded.trade_date,
                    is_close_final = excluded.is_close_final,
                    up5 = excluded.up5,
                    up3_5 = excluded.up3_5,
                    up0_3 = excluded.up0_3,
                    down0_3 = excluded.down0_3,
                    down3_5 = excluded.down3_5,
                    down5 = excluded.down5,
                    flat = excluded.flat,
                    latency_ms = excluded.latency_ms
                """,
                (
                    tick.slot_ts,
                    tick.fetched_at_ms,
                    tick.trade_date,
                    1 if tick.is_close_final else 0,
                    tick.up5,
                    tick.up3_5,
                    tick.up0_3,
                    tick.down0_3,
                    tick.down3_5,
                    tick.down5,
                    tick.flat,
                    tick.latency_ms,
                ),
            )

    def fetch_ticks_by_date(self, trade_date: str) -> list[RawTick]:
        cursor = self._conn.execute(
            "SELECT * FROM us_breadth_ticks WHERE trade_date = ? ORDER BY slot_ts ASC",
            (trade_date,),
        )
        return [_row_to_raw_tick(r) for r in cursor.fetchall()]

    def list_distinct_dates(self) -> list[str]:
        cursor = self._conn.execute(
            "SELECT DISTINCT trade_date FROM us_breadth_ticks ORDER BY trade_date ASC"
        )
        return [str(r["trade_date"]) for r in cursor.fetchall()]

    def delete_trade_date(self, trade_date: str) -> int:
        with self._conn:
            cur = self._conn.execute(
                "DELETE FROM us_breadth_ticks WHERE trade_date = ?",
                (trade_date,),
            )
            return int(cur.rowcount)

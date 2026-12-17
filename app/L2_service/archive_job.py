from __future__ import annotations

from pathlib import Path

from app.L1_infra.archive_reader import archive_exists
from app.L1_infra.archive_writer import write_day_archive_gz
from app.L1_infra.sqlite_repo import SqliteTickRepository


class ArchiveJob:
    """Exports completed trading days from SQLite into .json.gz and trims old hot rows."""

    def __init__(
        self, repo: SqliteTickRepository, archive_dir: Path, *, retain_hot_days: int
    ) -> None:
        if retain_hot_days < 1:
            raise ValueError(f"retain_hot_days must be >= 1, got {retain_hot_days}")
        self._repo = repo
        self._archive_dir = archive_dir
        self._retain_hot_days = retain_hot_days

    def archive_trade_date(self, trade_date: str) -> Path | None:
        """Idempotently export `trade_date` ticks from SQLite to YYYY-MM-DD.json.gz."""
        ticks = self._repo.fetch_ticks_by_date(trade_date)
        if not ticks:
            return None
        written = write_day_archive_gz(self._archive_dir, trade_date, ticks)
        self.prune_old_hot_days()
        return written

    def backfill_unarchived_past_days(self, *, current_et_date: str) -> list[str]:
        """
        On startup, scan SQLite for any prior date (< current_et_date) or any date that already
        captured `is_close_final` without a corresponding .json.gz, and archive it idempotently.
        """
        archived_now: list[str] = []
        for db_date in self._repo.list_distinct_dates():
            if archive_exists(self._archive_dir, db_date):
                continue
            ticks = self._repo.fetch_ticks_by_date(db_date)
            if not ticks:
                continue
            is_past_day = db_date < current_et_date
            has_close_final = any(t.is_close_final for t in ticks)
            if is_past_day or has_close_final:
                write_day_archive_gz(self._archive_dir, db_date, ticks)
                archived_now.append(db_date)
        self.prune_old_hot_days()
        return archived_now

    def prune_old_hot_days(self) -> list[str]:
        """Keep SQLite hot DB bounded for 1C 1G by deleting verified archived days past retention."""
        all_dates = self._repo.list_distinct_dates()
        if len(all_dates) <= self._retain_hot_days:
            return []
        cutoff_index = len(all_dates) - self._retain_hot_days
        candidates = all_dates[:cutoff_index]
        pruned: list[str] = []
        for db_date in candidates:
            if archive_exists(self._archive_dir, db_date):
                self._repo.delete_trade_date(db_date)
                pruned.append(db_date)
        return pruned

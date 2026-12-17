from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import holidays


@dataclass(frozen=True)
class CalendarDaySchedule:
    trade_date: str
    is_session: bool
    is_early_close: bool
    open_ts: int | None
    close_ts: int | None


class UsTradingCalendar:
    """
    Lightweight US equity trading calendar using `holidays.US` + Meeus Good Friday
    + standard early-close days (zero pandas dependency for 1C 1G footprint).
    """

    def __init__(
        self,
        *,
        timezone_name: str,
        market_open_time: str,
        market_close_normal_time: str,
        market_close_early_time: str,
        early_close_july3_enabled: bool,
    ) -> None:
        self._tz = ZoneInfo(timezone_name)
        self._open_clock = time.fromisoformat(market_open_time)
        self._close_normal_clock = time.fromisoformat(market_close_normal_time)
        self._close_early_clock = time.fromisoformat(market_close_early_time)
        self._early_close_july3_enabled = early_close_july3_enabled
        self._us_holidays = holidays.US(years=range(2020, 2035))

    def _ensure_year_loaded(self, year: int) -> None:
        if year not in self._us_holidays.years:
            self._us_holidays.years.add(year)

    @staticmethod
    def _calculate_easter(year: int) -> date:
        """Meeus/Jones/Butcher Easter Sunday algorithm."""
        a = year % 19
        b = year // 100
        c = year % 100
        d = b // 4
        e = b % 4
        f = (b + 8) // 25
        g = (b - f + 1) // 3
        h = (19 * a + b - d - g + 15) % 30
        i = c // 4
        k = c % 4
        l = (32 + 2 * e + 2 * i - h - k) % 7
        m = (a + 11 * h + 22 * l) // 451
        month = (h + l - 7 * m + 114) // 31
        day = ((h + l - 7 * m + 114) % 31) + 1
        return date(year, month, day)

    @staticmethod
    def _get_thanksgiving(year: int) -> date:
        first_day = date(year, 11, 1)
        days_to_thu = (3 - first_day.weekday()) % 7
        return first_day + timedelta(days=days_to_thu) + timedelta(weeks=3)

    def is_holiday(self, target_date: date) -> bool:
        self._ensure_year_loaded(target_date.year)
        if target_date in self._us_holidays:
            return True
        good_friday = self._calculate_easter(target_date.year) - timedelta(days=2)
        return target_date == good_friday

    def is_early_close_day(self, target_date: date) -> bool:
        if target_date.weekday() >= 5 or self.is_holiday(target_date):
            return False

        # Day after Thanksgiving
        day_after_thanksgiving = self._get_thanksgiving(target_date.year) + timedelta(days=1)
        if target_date == day_after_thanksgiving:
            return True

        # Christmas Eve
        if target_date == date(target_date.year, 12, 24):
            return True

        # July 3rd when Independence Day falls on Tue-Fri
        if self._early_close_july3_enabled:
            july4 = date(target_date.year, 7, 4)
            if july4.weekday() in (1, 2, 3, 4) and target_date == date(target_date.year, 7, 3):
                return True

        return False

    def get_day_schedule(self, target_date: date) -> CalendarDaySchedule:
        date_str = target_date.isoformat()
        if target_date.weekday() >= 5 or self.is_holiday(target_date):
            return CalendarDaySchedule(
                trade_date=date_str,
                is_session=False,
                is_early_close=False,
                open_ts=None,
                close_ts=None,
            )

        early = self.is_early_close_day(target_date)
        close_clock = self._close_early_clock if early else self._close_normal_clock
        open_dt = datetime.combine(target_date, self._open_clock, tzinfo=self._tz)
        close_dt = datetime.combine(target_date, close_clock, tzinfo=self._tz)
        return CalendarDaySchedule(
            trade_date=date_str,
            is_session=True,
            is_early_close=early,
            open_ts=int(open_dt.timestamp()),
            close_ts=int(close_dt.timestamp()),
        )

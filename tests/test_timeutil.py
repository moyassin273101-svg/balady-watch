"""Stored times are UTC; "today" for a user is the Riyadh date (UTC+3, no daylight saving)."""
from datetime import UTC, date, datetime, timedelta, timezone

from app.timeutil import as_utc, riyadh_date, riyadh_day_bounds, riyadh_today, utc_now


def test_utc_now_is_naive_utc_like_the_columns() -> None:
    now = utc_now()
    assert now.tzinfo is None
    assert abs(datetime.now(UTC).replace(tzinfo=None) - now) < timedelta(seconds=5)


def test_today_in_riyadh_turns_at_21_utc() -> None:
    assert riyadh_today(datetime(2026, 12, 8, 20, 59)) == date(2026, 12, 8)
    assert riyadh_today(datetime(2026, 12, 8, 21, 0)) == date(2026, 12, 9)
    assert riyadh_today(datetime(2026, 12, 8, 23, 30)) == date(2026, 12, 9)


def test_an_aware_moment_is_read_in_its_own_zone() -> None:
    cairo = timezone(timedelta(hours=2))
    assert riyadh_date(datetime(2026, 12, 8, 23, 30, tzinfo=cairo)) == date(2026, 12, 9)
    assert as_utc(datetime(2026, 12, 8, 23, 30, tzinfo=cairo)) == datetime(
        2026, 12, 8, 21, 30, tzinfo=UTC)
    assert as_utc(datetime(2026, 12, 8, 23, 30)).tzinfo is UTC


def test_a_riyadh_day_as_a_utc_range() -> None:
    assert riyadh_day_bounds(date(2026, 12, 9)) == (datetime(2026, 12, 8, 21, 0),
                                                    datetime(2026, 12, 9, 21, 0))

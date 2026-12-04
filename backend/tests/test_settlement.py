from datetime import UTC, date, datetime

from app.settlement import (
    agile_query_window,
    as_london,
    default_settlement_dates,
    floor_half_hour,
    london_day_bounds,
    settlement_period_count,
)


def test_ordinary_day_has_48_periods():
    assert settlement_period_count(date(2026, 12, 3)) == 48


def test_clocks_forward_day_has_46_periods():
    # Last Sunday in March 2026. London jumps from 01:00 to 02:00.
    assert settlement_period_count(date(2026, 3, 29)) == 46


def test_clocks_back_day_has_50_periods():
    # Last Sunday in October 2026. The 01:00 hour happens twice.
    assert settlement_period_count(date(2026, 10, 25)) == 50


def test_default_collection_window_includes_yesterday():
    assert default_settlement_dates(date(2026, 12, 3)) == (date(2026, 12, 2), date(2026, 12, 3))


def test_naive_datetime_is_london_local():
    # 16:00 in July is 15:00 UTC, not 16:00 UTC.
    london = as_london(datetime(2026, 7, 1, 16, 0))
    assert london.utcoffset().total_seconds() == 3600
    assert london.astimezone(UTC) == datetime(2026, 7, 1, 15, 0, tzinfo=UTC)


def test_summer_agile_window_starts_at_2300_utc():
    start, end = agile_query_window(datetime(2026, 7, 1, 12, 0, tzinfo=UTC))
    assert start.astimezone(UTC) == datetime(2026, 6, 30, 23, 0, tzinfo=UTC)
    assert end.astimezone(UTC) == datetime(2026, 7, 2, 23, 0, tzinfo=UTC)


def test_london_day_bounds_in_winter_match_utc():
    start, end = london_day_bounds(date(2026, 12, 3))
    assert start == datetime(2026, 12, 3, 0, 0, tzinfo=UTC)
    assert end == datetime(2026, 12, 4, 0, 0, tzinfo=UTC)


def test_floor_half_hour():
    assert floor_half_hour(datetime(2026, 12, 3, 15, 46, tzinfo=UTC)) == datetime(
        2026, 12, 3, 15, 30, tzinfo=UTC
    )

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.services.cheapest import PriceSlot, cheapest_window, periods_for_hours


def slot(start: datetime, price: str) -> PriceSlot:
    return PriceSlot(
        valid_from=start,
        valid_to=start + timedelta(minutes=30),
        value_inc_vat=Decimal(price),
        value_exc_vat=Decimal(price),
    )


def series(prices: list[str], start: datetime | None = None) -> list[PriceSlot]:
    start = start or datetime(2026, 12, 4, 0, 0, tzinfo=UTC)
    return [
        slot(start + timedelta(minutes=30 * index), price) for index, price in enumerate(prices)
    ]


def test_hours_must_be_half_hour_steps():
    assert periods_for_hours(1.5) == 3
    with pytest.raises(ValueError):
        periods_for_hours(1.2)


def test_picks_the_cheapest_two_hours():
    slots = series(["20", "10", "10", "10", "40", "5", "5", "5", "5"])
    window = cheapest_window(slots, hours=2, not_before=slots[0].valid_from)
    assert window is not None
    assert window.start == datetime(2026, 12, 4, 2, 30, tzinfo=UTC)
    assert window.end == datetime(2026, 12, 4, 4, 30, tzinfo=UTC)
    assert window.average_inc_vat == Decimal("5.000")
    assert window.cost_pence(Decimal("2")) == Decimal("10.000")


def test_negative_prices_beat_a_small_positive():
    slots = series(["-10", "-8", "1", "1"])
    window = cheapest_window(slots, hours=1, not_before=slots[0].valid_from)
    assert window is not None
    assert window.average_inc_vat == Decimal("-9.000")
    assert window.start == slots[0].valid_from


def test_tie_keeps_the_earlier_window():
    slots = series(["2", "2", "2", "2"])
    window = cheapest_window(slots, hours=1, not_before=slots[0].valid_from)
    assert window is not None
    assert window.start == slots[0].valid_from


def test_a_gap_cannot_sit_inside_the_window():
    slots = series(["20", "10", "10", "10", "40", "5", "5", "5", "5"])
    del slots[6]  # remove 03:00, so the run of 5p is broken
    window = cheapest_window(slots, hours=2, not_before=slots[0].valid_from)
    assert window is not None
    assert window.start == datetime(2026, 12, 4, 0, 0, tzinfo=UTC)
    assert window.average_inc_vat == Decimal("12.500")


def test_slots_before_the_search_time_are_ignored():
    slots = series(["1", "1", "50", "50"])
    window = cheapest_window(slots, hours=1, not_before=slots[2].valid_from)
    assert window is not None
    assert window.start == slots[2].valid_from
    assert window.average_inc_vat == Decimal("50.000")


def test_returns_none_when_the_run_does_not_fit():
    slots = series(["5", "5"])
    assert cheapest_window(slots, hours=2, not_before=slots[0].valid_from) is None

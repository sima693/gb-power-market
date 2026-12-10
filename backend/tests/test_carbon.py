"""Carbon-intensity collection, the greenest-window search and its endpoints.

The fixture has the shape of a live /regional/intensity/{from}/fw48h/regionid/13
response (10 Dec 2026). The first three periods' values are from that response.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.collectors.carbon import parse_carbon
from app.errors import CollectorError
from app.models import CarbonIntensity
from app.regions import CARBON_REGION_IDS, GSP_GROUPS, carbon_region_id
from app.services.greenest import IntensitySlot, greenest_window
from app.services.ingest import store_agile, store_carbon
from app.settlement import floor_half_hour
from tests.conftest import load_fixture

FETCHED = datetime(2026, 12, 10, 1, 0, tzinfo=UTC)


def test_every_agile_region_has_a_carbon_region():
    assert set(CARBON_REGION_IDS) == set(GSP_GROUPS)
    assert len(set(CARBON_REGION_IDS.values())) == len(GSP_GROUPS)
    assert carbon_region_id("c") == 13


def test_parse_live_shape_with_data_as_object():
    rows = parse_carbon(load_fixture("carbon_regional_fw48h.json"), FETCHED)
    assert len(rows) == 6
    first = rows[0]
    assert first["region_id"] == 13
    assert first["start_time"] == datetime(2026, 12, 10, 0, 30, tzinfo=UTC)
    assert first["end_time"] == datetime(2026, 12, 10, 1, 0, tzinfo=UTC)
    assert first["forecast_g_per_kwh"] == 100
    assert first["intensity_index"] == "moderate"


def test_parse_documented_shape_with_data_as_list():
    payload = load_fixture("carbon_regional_fw48h.json")
    payload["data"] = [payload["data"]]
    assert len(parse_carbon(payload, FETCHED)) == 6


def test_parse_rejects_a_response_without_regions():
    with pytest.raises(CollectorError):
        parse_carbon({"data": []}, FETCHED)


def test_storing_twice_does_not_duplicate(client: TestClient):
    factory = client.app.state.session_factory
    with factory() as session:
        store_carbon(session, load_fixture("carbon_regional_fw48h.json"), FETCHED)
        store_carbon(session, load_fixture("carbon_regional_fw48h.json"), FETCHED)
        assert session.scalar(select(func.count()).select_from(CarbonIntensity)) == 6


def _slots(values: list[int], start: datetime) -> list[IntensitySlot]:
    return [
        IntensitySlot(start + timedelta(minutes=30 * i), start + timedelta(minutes=30 * (i + 1)), v)
        for i, v in enumerate(values)
    ]


def test_greenest_window_picks_the_lowest_average():
    start = datetime(2026, 12, 10, 0, 0, tzinfo=UTC)
    window = greenest_window(_slots([120, 90, 80, 200, 70, 75], start), 1, start)
    assert window is not None
    assert window.start == start + timedelta(hours=2)
    assert window.average_g_per_kwh == Decimal("72.5")


def test_greenest_window_never_spans_a_gap():
    start = datetime(2026, 12, 10, 0, 0, tzinfo=UTC)
    slots = _slots([50, 50, 300, 300], start)
    gapped = [slots[0], *_slots([50], start + timedelta(hours=3)), slots[2], slots[3]]
    window = greenest_window(gapped, 1, start)
    assert window is not None
    # Only 01:00-02:00 is two back-to-back half-hours, so the cheap 50s are never paired.
    assert window.average_g_per_kwh == Decimal("300.0")


def test_greenest_window_tie_keeps_the_earlier_start():
    start = datetime(2026, 12, 10, 0, 0, tzinfo=UTC)
    window = greenest_window(_slots([60, 60, 90, 60, 60], start), 1, start)
    assert window is not None and window.start == start


def test_greenest_window_ignores_the_past_and_validates_hours():
    start = datetime(2026, 12, 10, 0, 0, tzinfo=UTC)
    slots = _slots([10, 10, 200, 200, 150, 150], start)
    window = greenest_window(slots, 1, start + timedelta(hours=1))
    assert window is not None and window.average_g_per_kwh == Decimal("150.0")
    with pytest.raises(ValueError):
        greenest_window(slots, 0.75, start)


def _forecast_from(start: datetime, values: list[int]) -> dict:
    return {
        "data": {
            "regionid": 13,
            "shortname": "London",
            "data": [
                {
                    "from": (start + timedelta(minutes=30 * i)).strftime("%Y-%m-%dT%H:%MZ"),
                    "to": (start + timedelta(minutes=30 * (i + 1))).strftime("%Y-%m-%dT%H:%MZ"),
                    "intensity": {"forecast": v, "index": "low"},
                }
                for i, v in enumerate(values)
            ],
        }
    }


def _agile_from(start: datetime, prices: list[str]) -> dict:
    return {
        "results": [
            {
                "value_exc_vat": p,
                "value_inc_vat": p,
                "valid_from": (start + timedelta(minutes=30 * i)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "valid_to": (start + timedelta(minutes=30 * (i + 1))).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
            }
            for i, p in enumerate(prices)
        ]
    }


def test_greenest_endpoint_returns_window_and_its_agile_cost(client: TestClient):
    start = datetime(2026, 12, 11, 0, 0, tzinfo=UTC)
    factory = client.app.state.session_factory
    with factory() as session:
        store_carbon(session, _forecast_from(start, [200, 150, 60, 50, 180, 190]), FETCHED)
        store_agile(
            session,
            _agile_from(start, ["10", "10", "20", "30", "5", "5"]),
            "E-1R-AGILE-24-10-01-C",
            "C",
            FETCHED,
        )
    response = client.get(
        "/carbon/greenest-window",
        params={"region": "C", "hours": 1, "kwh": 2, "from": "2026-12-11T00:00:00Z"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["start"].startswith("2026-12-11T01:00")
    assert body["average_g_per_kwh"] == 55.0
    assert body["average_pence_per_kwh"] == 25.0
    assert body["estimated_cost_pence"] == 50.0
    assert "CC BY 4.0" in body["attribution"]


def test_greenest_endpoint_404_without_forecast(client: TestClient):
    response = client.get("/carbon/greenest-window", params={"region": "C", "hours": 2})
    assert response.status_code == 404


def test_forecast_endpoint_and_freshness(client: TestClient):
    now = floor_half_hour(datetime.now(UTC))
    with client.app.state.session_factory() as session:
        store_carbon(session, _forecast_from(now, [100, 90, 80]), FETCHED)
    forecast = client.get("/carbon/forecast", params={"region": "C"}).json()
    assert [slot["g_per_kwh"] for slot in forecast["slots"]][:3] == [100, 90, 80]
    updated = client.get("/market/updated", params={"region": "C"}).json()
    assert updated["carbon_fetched_at"].startswith("2026-12-10T01:00")
    other = client.get("/market/updated", params={"region": "P"}).json()
    assert other["carbon_fetched_at"] is None

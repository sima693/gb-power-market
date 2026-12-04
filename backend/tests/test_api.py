from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.config import Settings
from app.limiting import SlidingWindowLimiter
from app.main import create_app
from app.services.ingest import store_agile, store_demand, store_generation, store_system_prices
from tests.conftest import load_fixture


def _seed(client: TestClient) -> None:
    factory = client.app.state.session_factory
    fetched = datetime(2026, 12, 3, 18, 0, tzinfo=UTC)
    with factory() as session:
        store_system_prices(session, load_fixture("elexon_system_price.json"), fetched)
        store_demand(session, load_fixture("elexon_demand.json"), fetched)
        store_generation(session, load_fixture("elexon_fuelhh.json"), fetched)
        store_agile(
            session, load_fixture("octopus_agile_rates.json"), "E-1R-AGILE-24-10-01-C", "C", fetched
        )


def _future_prices() -> dict:
    start = datetime(2026, 12, 4, 0, 0, tzinfo=UTC)
    prices = ["20", "10", "10", "10", "40", "5", "5", "5", "5"]
    results = []
    for index, price in enumerate(prices):
        slot_start = start + timedelta(minutes=30 * index)
        results.append(
            {
                "value_exc_vat": price,
                "value_inc_vat": price,
                "valid_from": slot_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "valid_to": (slot_start + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "payment_method": None,
            }
        )
    return {"results": results}


def test_health_and_root(client: TestClient):
    assert client.get("/health").json()["status"] == "ok"
    body = client.get("/").json()
    assert "Elexon" in body["attribution"]


def test_market_endpoints_serve_recorded_rows(client: TestClient):
    _seed(client)
    prices = client.get("/market/prices", params={"date": "2026-12-02"})
    assert prices.status_code == 200
    price = prices.json()["prices"][0]
    assert price["settlement_period"] == 32
    assert price["system_buy_price_gbp_per_mwh"] == 270.15
    assert price["system_buy_price_pence_per_kwh"] == 27.015

    demand = client.get("/market/demand", params={"date": "2026-12-02"}).json()
    assert demand["periods"][0]["indo_mw"] == 37459

    mix = client.get("/market/generation-mix", params={"date": "2026-12-02"}).json()
    wind = next(fuel for fuel in mix["periods"][0]["fuels"] if fuel["fuel_type"] == "WIND")
    assert wind["label"] == "Wind"
    assert wind["generation_mw"] == 5696
    assert "Elexon" in mix["attribution"]

    updated = client.get("/market/updated", params={"region": "C"}).json()
    assert updated["agile_fetched_at"].startswith("2026-12-03T18:00:00")
    assert updated["generation_fetched_at"].startswith("2026-12-03T18:00:00")


def test_agile_prices_for_a_london_day(client: TestClient):
    _seed(client)
    body = client.get("/prices/agile", params={"region": "C", "on": "2026-12-03"}).json()
    assert body["tariff_code"] == "E-1R-AGILE-24-10-01-C"
    assert body["unit"] == "pence_per_kwh"
    assert len(body["slots"]) == 8


def test_cheapest_window_endpoint(client: TestClient):
    factory = client.app.state.session_factory
    with factory() as session:
        store_agile(
            session,
            _future_prices(),
            "E-1R-AGILE-24-10-01-C",
            "C",
            datetime(2026, 12, 3, 18, 0, tzinfo=UTC),
        )
    response = client.get(
        "/agile/cheapest-window",
        params={"hours": 2, "region": "C", "kwh": 2, "from": "2026-12-04T00:00:00Z"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["start"].startswith("2026-12-04T02:30:00")
    assert body["average_pence_per_kwh"] == 5.0
    assert body["estimated_cost_pence"] == 10.0
    assert body["periods"] == 4


def test_unknown_region_and_bad_duration_are_rejected(client: TestClient):
    assert client.get("/prices/agile", params={"region": "I"}).status_code == 422
    assert (
        client.get("/agile/cheapest-window", params={"hours": 1.2, "region": "C"}).status_code
        == 422
    )


def test_missing_window_is_a_404(client: TestClient):
    response = client.get(
        "/agile/cheapest-window",
        params={"hours": 3, "region": "C", "from": "2026-12-04T00:00:00Z"},
    )
    assert response.status_code == 404


def test_rate_limit_once_the_budget_is_spent():
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url="sqlite://",
        rate_limit_per_minute=1,
        agile_product_code="AGILE-24-10-01",
        cors_origins="",
    )
    with TestClient(create_app(settings)) as limited:
        assert limited.get("/prices/agile", params={"region": "C"}).status_code == 200
        assert limited.get("/prices/agile", params={"region": "C"}).status_code == 429
        assert limited.get("/health").status_code == 200


def test_limiter_forgets_hits_outside_the_window():
    now = {"t": 0.0}
    limiter = SlidingWindowLimiter(limit=1, window_seconds=60, clock=lambda: now["t"])
    assert limiter.allow("client") is True
    assert limiter.allow("client") is False
    now["t"] = 60.0
    assert limiter.allow("client") is True


def test_limiter_drops_visitors_who_have_gone_quiet():
    now = {"t": 0.0}
    limiter = SlidingWindowLimiter(limit=2, window_seconds=60, clock=lambda: now["t"])
    assert limiter.allow("gone") is True
    now["t"] = 61.0
    assert limiter.allow("still-here") is True
    assert "gone" not in limiter._hits
    assert list(limiter._hits) == ["still-here"]

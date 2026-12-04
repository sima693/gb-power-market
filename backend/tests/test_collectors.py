from datetime import UTC, date, datetime
from decimal import Decimal

import httpx
import pytest

from app.collectors.elexon import (
    ElexonCollector,
    parse_demand,
    parse_generation,
    parse_system_prices,
)
from app.collectors.octopus import (
    OctopusCollector,
    parse_agile_rates,
    select_agile_import_product,
)
from app.errors import CollectorError
from app.fuels import fuel_kind
from app.http import JsonClient
from app.services.mix import generation_periods
from tests.conftest import load_fixture

FETCHED = datetime(2026, 12, 3, 18, 0, tzinfo=UTC)


def test_recorded_agile_rates_parse():
    rows = parse_agile_rates(
        load_fixture("octopus_agile_rates.json"), "E-1R-AGILE-24-10-01-C", "C", FETCHED
    )
    assert len(rows) == 8
    by_start = {row["valid_from"]: row for row in rows}
    slot = by_start[datetime(2026, 12, 3, 2, 0, tzinfo=UTC)]
    assert slot["value_inc_vat"] == Decimal("32.5500")
    assert slot["gsp"] == "C"
    assert slot["valid_to"] == datetime(2026, 12, 3, 2, 30, tzinfo=UTC)


def test_selects_the_open_agile_import_product():
    catalogue = {
        "results": [
            {
                "code": "AGILE-23-01-01",
                "direction": "IMPORT",
                "available_to": "2024-01-01T00:00:00Z",
                "available_from": "2023-01-01T00:00:00Z",
                "is_business": False,
            },
            {
                "code": "AGILE-OUTGOING-19-05-13",
                "direction": "EXPORT",
                "available_to": None,
                "available_from": "2019-05-13T00:00:00Z",
                "is_business": False,
            },
            {
                "code": "AGILE-24-10-01",
                "direction": "IMPORT",
                "available_to": None,
                "available_from": "2024-10-01T00:00:00+01:00",
                "is_business": False,
            },
        ]
    }
    assert select_agile_import_product(catalogue) == "AGILE-24-10-01"


def test_recorded_system_price_keeps_published_start_time():
    rows = parse_system_prices(load_fixture("elexon_system_price.json"), FETCHED)
    assert len(rows) == 1
    row = rows[0]
    assert row["settlement_date"] == date(2026, 12, 2)
    assert row["settlement_period"] == 32
    assert row["start_time"] == datetime(2026, 12, 2, 15, 30, tzinfo=UTC)
    assert row["system_buy_price"] == Decimal("270.1500")


def test_summer_period_one_is_not_rewritten_to_utc_midnight():
    payload = {
        "data": [
            {
                "settlementDate": "2026-06-21",
                "settlementPeriod": 1,
                "startTime": "2026-06-20T23:00:00Z",
                "createdDateTime": "2026-06-21T00:20:00Z",
                "systemSellPrice": 10,
                "systemBuyPrice": 12,
                "netImbalanceVolume": 1,
                "priceDerivationCode": "P",
            }
        ]
    }
    row = parse_system_prices(payload, FETCHED)[0]
    assert row["start_time"] == datetime(2026, 6, 20, 23, 0, tzinfo=UTC)
    assert row["settlement_period"] == 1
    assert row["settlement_date"] == date(2026, 6, 21)


def test_clocks_back_period_50_is_accepted_and_51_is_not():
    def price(period: int) -> dict:
        return {
            "data": [
                {
                    "settlementDate": "2026-10-25",
                    "settlementPeriod": period,
                    "startTime": "2026-10-25T00:30:00Z",
                    "createdDateTime": "2026-10-25T01:00:00Z",
                    "systemSellPrice": 1,
                    "systemBuyPrice": 1,
                    "netImbalanceVolume": 0,
                    "priceDerivationCode": "P",
                }
            ]
        }

    assert parse_system_prices(price(50), FETCHED)[0]["settlement_period"] == 50
    with pytest.raises(CollectorError):
        parse_system_prices(price(51), FETCHED)


def test_later_settlement_run_replaces_an_earlier_one_for_the_same_period():
    payload = {
        "data": [
            {
                "settlementDate": "2026-12-02",
                "settlementPeriod": 2,
                "startTime": "2026-12-02T00:30:00Z",
                "createdDateTime": "2026-12-02T02:00:00Z",
                "systemSellPrice": 40,
                "systemBuyPrice": 40,
                "netImbalanceVolume": 1,
                "priceDerivationCode": "P",
            },
            {
                "settlementDate": "2026-12-02",
                "settlementPeriod": 2,
                "startTime": "2026-12-02T00:30:00Z",
                "createdDateTime": "2026-12-04T02:00:00Z",
                "systemSellPrice": 55,
                "systemBuyPrice": 55,
                "netImbalanceVolume": 1,
                "priceDerivationCode": "P",
            },
        ]
    }
    rows = parse_system_prices(payload, FETCHED)
    assert len(rows) == 1
    assert rows[0]["system_buy_price"] == Decimal("55.0000")


def test_recorded_demand_and_generation():
    demand = parse_demand(load_fixture("elexon_demand.json"), FETCHED)
    assert demand[0]["indo_mw"] == 37459
    assert demand[0]["itsdo_mw"] == 39564

    generation = parse_generation(load_fixture("elexon_fuelhh.json"), FETCHED)
    wind = next(row for row in generation if row["fuel_type"] == "WIND")
    assert wind["generation_mw"] == 5696
    assert fuel_kind("INTFR") == "interconnector"
    assert fuel_kind("PS") == "storage"
    assert fuel_kind("CCGT") == "generation"


def test_pagination_follows_next():
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(
                200,
                json={
                    "results": [{"n": 1}],
                    "next": "https://example.test/rates?page=2",
                },
            )
        return httpx.Response(200, json={"results": [{"n": 2}], "next": None})

    with JsonClient("https://example.test", transport=httpx.MockTransport(handler)) as client:
        body = client.get_paginated("/rates")
    assert [item["n"] for item in body["results"]] == [1, 2]
    assert calls["count"] == 2


def test_collector_requests_the_regional_tariff():
    captured: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.path
        return httpx.Response(200, json=load_fixture("octopus_agile_rates.json"))

    with JsonClient(
        "https://api.octopus.energy/v1", transport=httpx.MockTransport(handler)
    ) as client:
        tariff, payload = OctopusCollector(client, "AGILE-24-10-01").fetch_rates(
            "C",
            datetime(2026, 12, 3, 0, 0, tzinfo=UTC),
            datetime(2026, 12, 4, 0, 0, tzinfo=UTC),
        )
    assert tariff == "E-1R-AGILE-24-10-01-C"
    assert captured["path"].endswith(
        "/electricity-tariffs/E-1R-AGILE-24-10-01-C/standard-unit-rates/"
    )
    assert len(payload["results"]) == 8


def test_a_resolved_product_is_not_looked_up_again():
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(200, json={"results": []})

    with JsonClient(
        "https://api.octopus.energy/v1", transport=httpx.MockTransport(handler)
    ) as client:
        tariff, _payload = OctopusCollector(client, "auto").fetch_rates(
            "C",
            datetime(2026, 12, 4, 0, 0, tzinfo=UTC),
            datetime(2026, 12, 6, 0, 0, tzinfo=UTC),
            product="AGILE-24-10-01",
        )
    assert tariff == "E-1R-AGILE-24-10-01-C"
    assert seen == [
        "/v1/products/AGILE-24-10-01/electricity-tariffs/E-1R-AGILE-24-10-01-C/standard-unit-rates/"
    ]


def test_elexon_collector_asks_for_one_settlement_day():
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if "FUELHH" in str(request.url):
            return httpx.Response(200, json=load_fixture("elexon_fuelhh.json"))
        if "demand" in str(request.url):
            return httpx.Response(200, json=load_fixture("elexon_demand.json"))
        return httpx.Response(200, json=load_fixture("elexon_system_price.json"))

    with JsonClient(
        "https://data.elexon.co.uk/bmrs/api/v1", transport=httpx.MockTransport(handler)
    ) as client:
        bundle = ElexonCollector(client).fetch_day(date(2026, 12, 2))
    assert set(bundle) == {"prices", "demand", "generation"}
    assert all("2026-12-02" in url for url in seen)


def test_generation_period_splits_interconnectors_out_of_the_plant_total():
    from app.models import GenerationOutturn

    rows = []
    for parsed in parse_generation(load_fixture("elexon_fuelhh.json"), FETCHED):
        rows.append(GenerationOutturn(**parsed))
    period = generation_periods(rows)[0]
    assert (
        period["fuels"][[fuel["fuel_type"] for fuel in period["fuels"]].index("WIND")][
            "generation_mw"
        ]
        == 5696
    )
    assert period["storage_mw"] == 184
    plant = sum(row.generation_mw for row in rows if fuel_kind(row.fuel_type) == "generation")
    flows = sum(row.generation_mw for row in rows if fuel_kind(row.fuel_type) == "interconnector")
    assert period["generation_mw"] == plant
    assert period["net_interconnector_mw"] == flows
    assert "INTFR" not in {
        fuel["fuel_type"] for fuel in period["fuels"] if fuel["kind"] == "generation"
    }

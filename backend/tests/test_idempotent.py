import os
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import make_engine, session_factory
from app.models import AgilePrice, Base
from app.services.ingest import store_agile
from app.services.upsert import upsert
from tests.conftest import load_fixture

FETCHED = datetime(2026, 12, 3, 18, 0, tzinfo=UTC)
TARIFF = "E-1R-AGILE-24-10-01-C"


@pytest.fixture
def session():
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = session_factory(engine)
    with factory() as db:
        yield db
    engine.dispose()


def test_running_the_collector_twice_does_not_duplicate_rows(session: Session):
    payload = load_fixture("octopus_agile_rates.json")
    first = store_agile(session, payload, TARIFF, "C", FETCHED)
    second = store_agile(session, payload, TARIFF, "C", FETCHED)
    assert first == 8
    assert second == 8
    count = session.scalar(select(func.count()).select_from(AgilePrice))
    assert count == 8


def test_a_second_run_updates_the_price_in_place(session: Session):
    payload = load_fixture("octopus_agile_rates.json")
    store_agile(session, payload, TARIFF, "C", FETCHED)
    changed = {
        "results": [
            {**payload["results"][0], "value_inc_vat": 1.5, "value_exc_vat": 1.25},
        ]
    }
    later = FETCHED.replace(hour=19)
    store_agile(session, changed, TARIFF, "C", later)
    assert session.scalar(select(func.count()).select_from(AgilePrice)) == 8
    start = datetime(2026, 12, 3, 3, 30, tzinfo=UTC)
    row = session.get(AgilePrice, (TARIFF, start))
    assert row is not None
    assert row.value_inc_vat == Decimal("1.5000")
    assert row.fetched_at == later


def test_upsert_chunks_a_long_batch(session: Session):
    rows = []
    for index in range(5):
        start = datetime(2026, 12, 5, 0, index, tzinfo=UTC)
        rows.append(
            {
                "tariff_code": "CHUNK",
                "gsp": "C",
                "valid_from": start,
                "valid_to": start,
                "value_exc_vat": Decimal("1"),
                "value_inc_vat": Decimal("1"),
                "fetched_at": FETCHED,
            }
        )
    written = upsert(session, AgilePrice, rows, ["tariff_code", "valid_from"], chunk_size=2)
    assert written == 5
    count = session.scalar(
        select(func.count()).select_from(AgilePrice).where(AgilePrice.tariff_code == "CHUNK")
    )
    assert count == 5


@pytest.mark.integration
def test_postgres_upsert_round_trip():
    url = os.environ.get("DATABASE_URL", "")
    if not url.startswith("postgresql"):
        pytest.skip("DATABASE_URL is not set to Postgres")
    engine = make_engine(url)
    Base.metadata.create_all(engine)
    factory = session_factory(engine)
    tariff = "TEST-IDEMPOTENT"
    start = datetime(2026, 12, 3, 0, 0, tzinfo=UTC)
    row = {
        "tariff_code": tariff,
        "gsp": "C",
        "valid_from": start,
        "valid_to": datetime(2026, 12, 3, 0, 30, tzinfo=UTC),
        "value_exc_vat": Decimal("10"),
        "value_inc_vat": Decimal("10.5"),
        "fetched_at": FETCHED,
    }
    try:
        with factory() as session:
            upsert(session, AgilePrice, [row], ["tariff_code", "valid_from"])
            row["value_inc_vat"] = Decimal("11")
            upsert(session, AgilePrice, [row], ["tariff_code", "valid_from"])
            stored = session.get(AgilePrice, (tariff, start))
            assert stored is not None
            assert stored.value_inc_vat == Decimal("11.0000")
            session.delete(stored)
            session.commit()
    finally:
        engine.dispose()

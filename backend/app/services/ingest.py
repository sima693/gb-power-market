"""Parse an upstream payload and upsert it."""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.collectors.carbon import parse_carbon
from app.collectors.elexon import parse_demand, parse_generation, parse_system_prices
from app.collectors.octopus import parse_agile_rates
from app.models import AgilePrice, CarbonIntensity, DemandOutturn, GenerationOutturn, SystemPrice
from app.services.upsert import upsert


def _now(fetched_at: datetime | None) -> datetime:
    return fetched_at or datetime.now(UTC)


def store_agile(
    session: Session,
    payload: dict,
    tariff_code: str,
    gsp: str,
    fetched_at: datetime | None = None,
) -> int:
    rows = parse_agile_rates(payload, tariff_code, gsp, _now(fetched_at))
    return upsert(session, AgilePrice, rows, ["tariff_code", "valid_from"])


def store_system_prices(
    session: Session,
    payload: dict,
    fetched_at: datetime | None = None,
) -> int:
    rows = parse_system_prices(payload, _now(fetched_at))
    return upsert(session, SystemPrice, rows, ["start_time"])


def store_generation(
    session: Session,
    payload: dict,
    fetched_at: datetime | None = None,
) -> int:
    rows = parse_generation(payload, _now(fetched_at))
    return upsert(session, GenerationOutturn, rows, ["start_time", "fuel_type"])


def store_demand(
    session: Session,
    payload: dict,
    fetched_at: datetime | None = None,
) -> int:
    rows = parse_demand(payload, _now(fetched_at))
    return upsert(session, DemandOutturn, rows, ["start_time"])


def store_carbon(
    session: Session,
    payload: dict,
    fetched_at: datetime | None = None,
) -> int:
    rows = parse_carbon(payload, _now(fetched_at))
    return upsert(session, CarbonIntensity, rows, ["region_id", "start_time"])

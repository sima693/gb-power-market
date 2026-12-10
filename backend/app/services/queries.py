"""Read models for the HTTP API."""

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AgilePrice, CarbonIntensity, DemandOutturn, GenerationOutturn, SystemPrice


def agile_between(
    session: Session,
    tariff_code: str,
    start: datetime,
    end: datetime,
) -> list[AgilePrice]:
    return list(
        session.scalars(
            select(AgilePrice)
            .where(
                AgilePrice.tariff_code == tariff_code,
                AgilePrice.valid_from >= start,
                AgilePrice.valid_from < end,
            )
            .order_by(AgilePrice.valid_from)
        )
    )


def system_prices_on(session: Session, settlement_date: date) -> list[SystemPrice]:
    return list(
        session.scalars(
            select(SystemPrice)
            .where(SystemPrice.settlement_date == settlement_date)
            .order_by(SystemPrice.settlement_period)
        )
    )


def generation_on(session: Session, settlement_date: date) -> list[GenerationOutturn]:
    return list(
        session.scalars(
            select(GenerationOutturn)
            .where(GenerationOutturn.settlement_date == settlement_date)
            .order_by(GenerationOutturn.start_time, GenerationOutturn.fuel_type)
        )
    )


def demand_on(session: Session, settlement_date: date) -> list[DemandOutturn]:
    return list(
        session.scalars(
            select(DemandOutturn)
            .where(DemandOutturn.settlement_date == settlement_date)
            .order_by(DemandOutturn.settlement_period)
        )
    )


def carbon_between(
    session: Session,
    region_id: int,
    start: datetime,
    end: datetime,
) -> list[CarbonIntensity]:
    return list(
        session.scalars(
            select(CarbonIntensity)
            .where(
                CarbonIntensity.region_id == region_id,
                CarbonIntensity.start_time >= start,
                CarbonIntensity.start_time < end,
            )
            .order_by(CarbonIntensity.start_time)
        )
    )

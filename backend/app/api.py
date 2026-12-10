"""HTTP API. Read-only: collection is a separate command, not a public route."""

from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.attribution import elexon_attribution
from app.config import Settings
from app.db import database_ready, get_session
from app.models import AgilePrice, CarbonIntensity, DemandOutturn, GenerationOutturn, SystemPrice
from app.regions import agile_tariff_code, carbon_region_id, parse_gsp
from app.services.cheapest import PriceSlot, cheapest_window
from app.services.greenest import IntensitySlot, greenest_window
from app.services.mix import generation_periods
from app.services.queries import (
    agile_between,
    carbon_between,
    demand_on,
    generation_on,
    system_prices_on,
)
from app.settlement import as_london, floor_half_hour, london_day_bounds

router = APIRouter()


class AgileSlotOut(BaseModel):
    valid_from: datetime
    valid_to: datetime
    value_exc_vat: float
    value_inc_vat: float


class AgilePricesOut(BaseModel):
    region: str
    tariff_code: str
    unit: str = "pence_per_kwh"
    slots: list[AgileSlotOut]


class UpdatedOut(BaseModel):
    region: str
    agile_fetched_at: datetime | None
    generation_fetched_at: datetime | None
    demand_fetched_at: datetime | None
    system_price_fetched_at: datetime | None
    carbon_fetched_at: datetime | None = None


class SystemPriceOut(BaseModel):
    settlement_date: date
    settlement_period: int
    start_time: datetime
    system_buy_price_gbp_per_mwh: float
    system_sell_price_gbp_per_mwh: float
    system_buy_price_pence_per_kwh: float
    net_imbalance_volume_mwh: float


class SystemPricesOut(BaseModel):
    settlement_date: date
    unit: str = "GBP_per_MWh"
    attribution: str
    prices: list[SystemPriceOut]


class FuelOut(BaseModel):
    fuel_type: str
    label: str
    generation_mw: int
    kind: str


class GenerationPeriodOut(BaseModel):
    settlement_date: date
    settlement_period: int
    start_time: datetime
    fuels: list[FuelOut]
    generation_mw: int
    storage_mw: int
    net_interconnector_mw: int


class GenerationMixOut(BaseModel):
    settlement_date: date
    attribution: str
    periods: list[GenerationPeriodOut]


class DemandPeriodOut(BaseModel):
    settlement_date: date
    settlement_period: int
    start_time: datetime
    indo_mw: int
    itsdo_mw: int


class DemandOut(BaseModel):
    settlement_date: date
    attribution: str
    periods: list[DemandPeriodOut]


class CheapestSlotOut(BaseModel):
    valid_from: datetime
    valid_to: datetime
    value_inc_vat: float


class CheapestWindowOut(BaseModel):
    region: str
    tariff_code: str
    hours: float
    start: datetime
    end: datetime
    periods: int
    average_pence_per_kwh: float
    kwh: float | None = None
    estimated_cost_pence: float | None = None
    slots: list[CheapestSlotOut] = Field(default_factory=list)


CARBON_ATTRIBUTION = "Carbon intensity forecasts from carbonintensity.org.uk, CC BY 4.0"


class CarbonSlotOut(BaseModel):
    start: datetime
    end: datetime
    g_per_kwh: int
    index: str


class CarbonForecastOut(BaseModel):
    region: str
    unit: str = "gCO2_per_kWh"
    attribution: str = CARBON_ATTRIBUTION
    slots: list[CarbonSlotOut]


class GreenestSlotOut(BaseModel):
    start: datetime
    end: datetime
    g_per_kwh: int


class GreenestWindowOut(BaseModel):
    region: str
    hours: float
    start: datetime
    end: datetime
    periods: int
    average_g_per_kwh: float
    average_pence_per_kwh: float | None = None
    kwh: float | None = None
    estimated_cost_pence: float | None = None
    attribution: str = CARBON_ATTRIBUTION
    slots: list[GreenestSlotOut] = Field(default_factory=list)


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _pence(value: Decimal) -> float:
    return float(Decimal(value).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


def _gbp(value: Decimal) -> float:
    return float(Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _pence_from_mwh(value: Decimal) -> float:
    """£/MWh divided by 10 is pence/kWh."""
    return _pence(Decimal(value) / Decimal(10))


def _region(region: str | None, settings: Settings) -> str:
    try:
        return parse_gsp(region or settings.default_gsp)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _tariff(session: Session, settings: Settings, gsp: str) -> str:
    if settings.agile_product_code != "auto":
        return agile_tariff_code(settings.agile_product_code, gsp)
    found = session.scalar(
        select(AgilePrice.tariff_code)
        .where(AgilePrice.gsp == gsp)
        .order_by(AgilePrice.fetched_at.desc())
        .limit(1)
    )
    if found is None:
        raise HTTPException(status_code=404, detail="No Agile prices stored for that region yet.")
    return found


@router.get("/")
def root() -> dict:
    return {
        "name": "GB Power Market",
        "docs": "/docs",
        "attribution": elexon_attribution(),
    }


@router.get("/health")
def health(request: Request) -> dict:
    ready = database_ready(request.app.state.engine)
    if not ready:
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"status": "ok", "database": True}


def _latest(session: Session, column, *criteria):
    statement = select(func.max(column))
    for criterion in criteria:
        statement = statement.where(criterion)
    return session.scalar(statement)


@router.get("/market/updated", response_model=UpdatedOut)
def market_updated(
    request: Request,
    region: str | None = Query(default=None, description="GSP letter, for example C for London."),
    session: Session = Depends(get_session),
) -> UpdatedOut:
    gsp = _region(region, _settings(request))
    return UpdatedOut(
        region=gsp,
        agile_fetched_at=_latest(session, AgilePrice.fetched_at, AgilePrice.gsp == gsp),
        generation_fetched_at=_latest(session, GenerationOutturn.fetched_at),
        demand_fetched_at=_latest(session, DemandOutturn.fetched_at),
        system_price_fetched_at=_latest(session, SystemPrice.fetched_at),
        carbon_fetched_at=_latest(
            session, CarbonIntensity.fetched_at, CarbonIntensity.region_id == carbon_region_id(gsp)
        ),
    )


@router.get("/prices/agile", response_model=AgilePricesOut)
def agile_prices(
    request: Request,
    on: date | None = Query(default=None, description="London calendar day. Defaults to today."),
    region: str | None = Query(default=None, description="GSP letter, for example C for London."),
    session: Session = Depends(get_session),
) -> AgilePricesOut:
    settings = _settings(request)
    gsp = _region(region, settings)
    tariff = _tariff(session, settings, gsp)
    day = on or as_london(datetime.now(UTC)).date()
    start, end = london_day_bounds(day)
    slots = [
        AgileSlotOut(
            valid_from=row.valid_from,
            valid_to=row.valid_to,
            value_exc_vat=_pence(row.value_exc_vat),
            value_inc_vat=_pence(row.value_inc_vat),
        )
        for row in agile_between(session, tariff, start, end)
    ]
    return AgilePricesOut(region=gsp, tariff_code=tariff, slots=slots)


@router.get("/market/prices", response_model=SystemPricesOut)
def market_prices(
    settlement_date: date = Query(..., alias="date"),
    session: Session = Depends(get_session),
) -> SystemPricesOut:
    prices = [
        SystemPriceOut(
            settlement_date=row.settlement_date,
            settlement_period=row.settlement_period,
            start_time=row.start_time,
            system_buy_price_gbp_per_mwh=_gbp(row.system_buy_price),
            system_sell_price_gbp_per_mwh=_gbp(row.system_sell_price),
            system_buy_price_pence_per_kwh=_pence_from_mwh(row.system_buy_price),
            net_imbalance_volume_mwh=_gbp(row.net_imbalance_volume),
        )
        for row in system_prices_on(session, settlement_date)
    ]
    return SystemPricesOut(
        settlement_date=settlement_date,
        attribution=elexon_attribution(),
        prices=prices,
    )


@router.get("/market/generation-mix", response_model=GenerationMixOut)
def generation_mix(
    settlement_date: date = Query(..., alias="date"),
    session: Session = Depends(get_session),
) -> GenerationMixOut:
    periods = [
        GenerationPeriodOut(**period)
        for period in generation_periods(generation_on(session, settlement_date))
    ]
    return GenerationMixOut(
        settlement_date=settlement_date,
        attribution=elexon_attribution(),
        periods=periods,
    )


@router.get("/market/demand", response_model=DemandOut)
def demand(
    settlement_date: date = Query(..., alias="date"),
    session: Session = Depends(get_session),
) -> DemandOut:
    periods = [
        DemandPeriodOut(
            settlement_date=row.settlement_date,
            settlement_period=row.settlement_period,
            start_time=row.start_time,
            indo_mw=row.indo_mw,
            itsdo_mw=row.itsdo_mw,
        )
        for row in demand_on(session, settlement_date)
    ]
    return DemandOut(
        settlement_date=settlement_date,
        attribution=elexon_attribution(),
        periods=periods,
    )


@router.get("/agile/cheapest-window", response_model=CheapestWindowOut)
def cheapest(
    request: Request,
    hours: float = Query(..., gt=0, le=24),
    region: str | None = None,
    kwh: float | None = Query(default=None, ge=0, le=500),
    from_time: datetime | None = Query(
        default=None,
        alias="from",
        description="Search from this time. A naive value is read as London local time.",
    ),
    session: Session = Depends(get_session),
) -> CheapestWindowOut:
    settings = _settings(request)
    gsp = _region(region, settings)
    tariff = _tariff(session, settings, gsp)
    try:
        not_before = floor_half_hour(as_london(from_time or datetime.now(UTC)))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    horizon = not_before + timedelta(hours=48)
    slots = [
        PriceSlot(
            valid_from=row.valid_from,
            valid_to=row.valid_to,
            value_inc_vat=Decimal(row.value_inc_vat),
            value_exc_vat=Decimal(row.value_exc_vat),
        )
        for row in agile_between(session, tariff, not_before, horizon)
    ]
    try:
        window = cheapest_window(slots, hours, not_before)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if window is None:
        raise HTTPException(
            status_code=404,
            detail="Not enough upcoming Agile prices to fill that window.",
        )
    energy = Decimal(str(kwh)) if kwh is not None else None
    return CheapestWindowOut(
        region=gsp,
        tariff_code=tariff,
        hours=hours,
        start=window.start,
        end=window.end,
        periods=window.periods,
        average_pence_per_kwh=_pence(window.average_inc_vat),
        kwh=kwh,
        estimated_cost_pence=_pence(window.cost_pence(energy)) if energy is not None else None,
        slots=[
            CheapestSlotOut(
                valid_from=slot.valid_from,
                valid_to=slot.valid_to,
                value_inc_vat=_pence(slot.value_inc_vat),
            )
            for slot in window.slots
        ],
    )


def _not_before(from_time: datetime | None) -> datetime:
    try:
        return floor_half_hour(as_london(from_time or datetime.now(UTC)))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/carbon/forecast", response_model=CarbonForecastOut)
def carbon_forecast(
    request: Request,
    region: str | None = None,
    session: Session = Depends(get_session),
) -> CarbonForecastOut:
    """Forecast grid carbon intensity from the current half-hour onwards."""
    gsp = _region(region, _settings(request))
    start = _not_before(None)
    rows = carbon_between(session, carbon_region_id(gsp), start, start + timedelta(hours=48))
    return CarbonForecastOut(
        region=gsp,
        slots=[
            CarbonSlotOut(
                start=row.start_time,
                end=row.end_time,
                g_per_kwh=row.forecast_g_per_kwh,
                index=row.intensity_index,
            )
            for row in rows
        ],
    )


@router.get("/carbon/greenest-window", response_model=GreenestWindowOut)
def greenest(
    request: Request,
    hours: float = Query(..., gt=0, le=24),
    region: str | None = None,
    kwh: float | None = Query(default=None, ge=0, le=500),
    from_time: datetime | None = Query(default=None, alias="from"),
    session: Session = Depends(get_session),
) -> GreenestWindowOut:
    """Lowest average forecast carbon intensity, plus the Agile cost of that window."""
    settings = _settings(request)
    gsp = _region(region, settings)
    not_before = _not_before(from_time)
    rows = carbon_between(
        session, carbon_region_id(gsp), not_before, not_before + timedelta(hours=48)
    )
    slots = [IntensitySlot(row.start_time, row.end_time, row.forecast_g_per_kwh) for row in rows]
    try:
        window = greenest_window(slots, hours, not_before)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if window is None:
        raise HTTPException(
            status_code=404,
            detail="Not enough carbon forecast stored to fill that window.",
        )
    average_price: Decimal | None = None
    try:
        tariff = _tariff(session, settings, gsp)
        prices = agile_between(session, tariff, window.start, window.end)
        if len(prices) == window.periods:
            total = sum((Decimal(row.value_inc_vat) for row in prices), Decimal("0"))
            average_price = total / window.periods
    except HTTPException:
        average_price = None
    energy = Decimal(str(kwh)) if kwh is not None else None
    return GreenestWindowOut(
        region=gsp,
        hours=hours,
        start=window.start,
        end=window.end,
        periods=window.periods,
        average_g_per_kwh=float(window.average_g_per_kwh),
        average_pence_per_kwh=_pence(average_price) if average_price is not None else None,
        kwh=kwh,
        estimated_cost_pence=(
            _pence(average_price * energy)
            if average_price is not None and energy is not None
            else None
        ),
        slots=[
            GreenestSlotOut(start=slot.start, end=slot.end, g_per_kwh=slot.g_per_kwh)
            for slot in window.slots
        ],
    )

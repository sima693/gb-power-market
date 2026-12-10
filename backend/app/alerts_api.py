"""HTTP routes for price alerts. The only routes that accept POST."""

from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app import alerts
from app.db import get_session
from app.regions import parse_gsp

router = APIRouter(prefix="/alerts", tags=["alerts"])

CHECK_INBOX = "Check your inbox for a confirmation email."


class SubscribeIn(BaseModel):
    email: EmailStr
    region: str = Field(min_length=1, max_length=1)
    threshold_pence: Decimal = Field(ge=-20, le=100, max_digits=6, decimal_places=2)


class ConfirmIn(BaseModel):
    token: str = Field(min_length=10, max_length=100)


class MessageOut(BaseModel):
    detail: str


def _ready(request: Request):
    settings = request.app.state.settings
    sender = request.app.state.email_sender
    if not alerts.alerts_enabled(settings) or sender is None:
        raise HTTPException(status_code=503, detail="Price alerts aren't switched on yet.")
    return settings, sender


@router.post("/subscribe", status_code=202, response_model=MessageOut)
def subscribe(
    body: SubscribeIn,
    request: Request,
    session: Session = Depends(get_session),
) -> MessageOut:
    settings, sender = _ready(request)
    host = request.client.host if request.client else "unknown"
    if not request.app.state.subscribe_limiter.allow(host):
        raise HTTPException(status_code=429, detail="Too many sign-ups from here. Try again later.")
    try:
        gsp = parse_gsp(body.region)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        alerts.subscribe(
            session, sender, settings, str(body.email), gsp, body.threshold_pence, datetime.now(UTC)
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail="Couldn't send the confirmation email."
        ) from exc
    # The same answer whether or not the address was already signed up.
    return MessageOut(detail=CHECK_INBOX)


@router.post("/confirm", response_model=MessageOut)
def confirm(
    body: ConfirmIn,
    request: Request,
    session: Session = Depends(get_session),
) -> MessageOut:
    _ready(request)
    if not alerts.confirm(session, body.token, datetime.now(UTC)):
        raise HTTPException(
            status_code=404,
            detail="That confirmation link has expired or was already used. Sign up again.",
        )
    return MessageOut(detail="Your price alert is on.")


@router.post("/unsubscribe", response_model=MessageOut)
def unsubscribe(
    request: Request,
    id: int,
    sig: str,
    session: Session = Depends(get_session),
) -> MessageOut:
    """Takes its arguments in the query string so mail clients' one-click
    unsubscribe (RFC 8058) can call this URL directly."""
    settings = request.app.state.settings
    if not settings.alert_secret:
        raise HTTPException(status_code=503, detail="Price alerts aren't switched on yet.")
    if not alerts.unsubscribe(session, settings, id, sig):
        raise HTTPException(status_code=400, detail="That unsubscribe link isn't valid.")
    return MessageOut(detail="You're unsubscribed. We've deleted your email address.")

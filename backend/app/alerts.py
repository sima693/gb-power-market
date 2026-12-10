"""Price alerts: sign-up with double opt-in, signed unsubscribe, one email per day.

Privacy by design:
- Only the email address, region, threshold and timestamps are stored.
- Confirmation tokens are random and stored only as a SHA-256 hash.
- Unsubscribe links carry an HMAC signature, so nobody can cancel someone
  else's alert by guessing an id, and unsubscribing deletes the row.
- Unconfirmed sign-ups are deleted after 48 hours.
- Links in emails open a page on the site with a button. Email scanners that
  pre-open links therefore cannot confirm or cancel anything by themselves.
"""

import hashlib
import hmac
import logging
import secrets
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Protocol
from urllib.parse import urlencode

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import AgilePrice, AlertSubscription
from app.settlement import as_london

logger = logging.getLogger("gbpower.alerts")

CONFIRMATION_COOLDOWN = timedelta(minutes=10)
UNCONFIRMED_LIFETIME = timedelta(hours=48)


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    text: str
    html: str
    headers: dict[str, str] = field(default_factory=dict)


class EmailSender(Protocol):
    def send(self, message: EmailMessage) -> None: ...


class ConsoleSender:
    """Logs emails instead of sending them. Also used by the tests."""

    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    def send(self, message: EmailMessage) -> None:
        self.sent.append(message)
        logger.info("Email to %s: %s\n%s", message.to, message.subject, message.text)


class AzureEmailSender:
    """Azure Communication Services Email."""

    def __init__(self, connection_string: str, sender_address: str) -> None:
        from azure.communication.email import EmailClient

        self._client = EmailClient.from_connection_string(connection_string)
        self._sender = sender_address

    def send(self, message: EmailMessage) -> None:
        poller = self._client.begin_send(
            {
                "senderAddress": self._sender,
                "recipients": {"to": [{"address": message.to}]},
                "content": {
                    "subject": message.subject,
                    "plainText": message.text,
                    "html": message.html,
                },
                "headers": message.headers,
            }
        )
        result = poller.result()
        if result.get("status") != "Succeeded":
            raise RuntimeError(f"Email send failed: {result.get('error')}")


def build_sender(settings: Settings) -> EmailSender | None:
    backend = settings.email_backend.strip().lower()
    if backend == "console":
        return ConsoleSender()
    if backend == "azure":
        if not settings.acs_connection_string or not settings.email_sender_address:
            logger.error("EMAIL_BACKEND=azure needs ACS_CONNECTION_STRING and EMAIL_SENDER_ADDRESS")
            return None
        return AzureEmailSender(settings.acs_connection_string, settings.email_sender_address)
    return None


def alerts_enabled(settings: Settings) -> bool:
    return settings.email_backend.strip().lower() in ("console", "azure") and bool(
        settings.alert_secret
    )


# Tokens and signatures


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def unsubscribe_signature(secret: str, subscription_id: int, email: str) -> str:
    message = f"unsubscribe:{subscription_id}:{email}".encode()
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def _amount(pence: Decimal) -> str:
    """10.000 -> 10, 7.500 -> 7.5."""
    return f"{Decimal(pence).normalize():f}"


def _site_link(settings: Settings, params: dict) -> str:
    return f"{settings.public_site_url.rstrip('/')}/?{urlencode(params)}"


def _unsubscribe_links(settings: Settings, row: AlertSubscription) -> tuple[str, str]:
    """A page link for people, and a one-click API link for mail clients."""
    signature = unsubscribe_signature(settings.alert_secret, row.id, row.email)
    page = _site_link(settings, {"unsubscribe": row.id, "sig": signature})
    one_click = (
        f"{settings.public_api_url.rstrip('/')}/alerts/unsubscribe?"
        f"{urlencode({'id': row.id, 'sig': signature})}"
    )
    return page, one_click


# Sign-up, confirm, unsubscribe


def subscribe(
    session: Session,
    sender: EmailSender,
    settings: Settings,
    email: str,
    gsp: str,
    threshold_pence: Decimal,
    now: datetime,
) -> None:
    """Start a sign-up. Always looks the same to the caller.

    A confirmed address is left alone, so nobody can change someone else's
    alert. A pending address gets at most one email per cooldown.
    """
    email = email.strip().lower()
    row = session.scalar(select(AlertSubscription).where(AlertSubscription.email == email))
    if row is not None and row.confirmed_at is not None:
        return
    if row is not None and now - _aware(row.confirmation_sent_at) < CONFIRMATION_COOLDOWN:
        return
    token = secrets.token_urlsafe(32)
    if row is None:
        row = AlertSubscription(email=email, created_at=now)
        session.add(row)
    row.gsp = gsp
    row.threshold_pence = threshold_pence
    row.token_hash = hash_token(token)
    row.confirmation_sent_at = now
    session.commit()
    link = _site_link(settings, {"confirm": token})
    sender.send(
        EmailMessage(
            to=email,
            subject="Confirm your electricity price alert",
            text=(
                "Someone, hopefully you, asked for an email when Octopus Agile prices in "
                f"your region drop to {_amount(threshold_pence)}p/kWh or lower.\n\n"
                f"Confirm here: {link}\n\n"
                "If this wasn't you, ignore this email and nothing will be sent. "
                "The request is deleted after 48 hours."
            ),
            html=(
                "<p>Someone, hopefully you, asked for an email when Octopus Agile prices in your "
                f"region drop to <strong>{_amount(threshold_pence)}p/kWh</strong> or lower.</p>"
                f'<p><a href="{link}">Confirm your alert</a></p>'
                "<p>If this wasn't you, ignore this email and nothing will be sent. "
                "The request is deleted after 48 hours.</p>"
            ),
        )
    )


def confirm(session: Session, token: str, now: datetime) -> bool:
    row = session.scalar(
        select(AlertSubscription).where(AlertSubscription.token_hash == hash_token(token))
    )
    if row is None or not token:
        return False
    if row.confirmed_at is None and now - _aware(row.confirmation_sent_at) > UNCONFIRMED_LIFETIME:
        return False
    row.confirmed_at = row.confirmed_at or now
    row.token_hash = ""
    session.commit()
    return True


def unsubscribe(session: Session, settings: Settings, subscription_id: int, signature: str) -> bool:
    """Delete the subscription if the signature matches. False on a bad signature."""
    row = session.get(AlertSubscription, subscription_id)
    if row is None:
        # Already gone. Treat as success so a second click is harmless.
        return True
    expected = unsubscribe_signature(settings.alert_secret, row.id, row.email)
    if not hmac.compare_digest(expected, signature):
        return False
    session.delete(row)
    session.commit()
    return True


# Sending alerts


@dataclass(frozen=True)
class CheapRun:
    start: datetime
    end: datetime
    lowest: Decimal


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def _runs(slots: list[AgilePrice]) -> list[CheapRun]:
    """Group back-to-back cheap half-hours into runs."""
    runs: list[CheapRun] = []
    for slot in slots:
        start, end = _aware(slot.valid_from), _aware(slot.valid_to)
        price = Decimal(slot.value_inc_vat)
        if runs and runs[-1].end == start:
            last = runs[-1]
            runs[-1] = CheapRun(last.start, end, min(last.lowest, price))
        else:
            runs.append(CheapRun(start, end, price))
    return runs


def _describe(run: CheapRun) -> str:
    start, end = as_london(run.start), as_london(run.end)
    return f"{start:%a %d %b}, {start:%H:%M}–{end:%H:%M}, as low as {run.lowest:.1f}p/kWh"


def _latest_tariff(session: Session, gsp: str) -> str | None:
    return session.scalar(
        select(AgilePrice.tariff_code)
        .where(AgilePrice.gsp == gsp)
        .order_by(AgilePrice.fetched_at.desc())
        .limit(1)
    )


def purge_unconfirmed(session: Session, now: datetime) -> int:
    result = session.execute(
        delete(AlertSubscription).where(
            AlertSubscription.confirmed_at.is_(None),
            AlertSubscription.created_at < now - UNCONFIRMED_LIFETIME,
        )
    )
    session.commit()
    return result.rowcount or 0


def send_due_alerts(
    session: Session, sender: EmailSender, settings: Settings, now: datetime
) -> int:
    """Email each confirmed subscriber once per London day with cheap prices.

    Looks at published prices from now on. Days already alerted about are
    skipped, so a 30-minute schedule never repeats an email.
    """
    purge_unconfirmed(session, now)
    subscriptions = session.scalars(
        select(AlertSubscription).where(AlertSubscription.confirmed_at.is_not(None))
    ).all()
    sent = 0
    tariffs: dict[str, str | None] = {}
    for row in subscriptions:
        if row.gsp not in tariffs:
            tariffs[row.gsp] = _latest_tariff(session, row.gsp)
        tariff = tariffs[row.gsp]
        if tariff is None:
            continue
        cheap = session.scalars(
            select(AgilePrice)
            .where(
                AgilePrice.tariff_code == tariff,
                AgilePrice.valid_to > now,
                AgilePrice.value_inc_vat <= row.threshold_pence,
            )
            .order_by(AgilePrice.valid_from)
        ).all()
        last: date | None = row.last_alerted_for
        fresh = [
            slot
            for slot in cheap
            if last is None or as_london(_aware(slot.valid_from)).date() > last
        ]
        if not fresh:
            continue
        runs = _runs(fresh)
        page, one_click = _unsubscribe_links(settings, row)
        lines = "\n".join(f"- {_describe(run)}" for run in runs)
        items = "".join(f"<li>{_describe(run)}</li>" for run in runs)
        lowest = min(run.lowest for run in runs)
        try:
            sender.send(
                EmailMessage(
                    to=row.email,
                    subject=f"Cheap electricity ahead: as low as {lowest:.1f}p/kWh",
                    text=(
                        f"Agile prices in region {row.gsp} drop to "
                        f"{_amount(row.threshold_pence)}p/kWh "
                        f"or lower at these times:\n\n{lines}\n\n"
                        f"See the full timeline: {settings.public_site_url}\n\n"
                        f"Stop these emails: {page}"
                    ),
                    html=(
                        f"<p>Agile prices in region {row.gsp} drop to "
                        f"<strong>{_amount(row.threshold_pence)}p/kWh</strong> "
                        "or lower at these times:</p>"
                        f"<ul>{items}</ul>"
                        f'<p><a href="{settings.public_site_url}">See the full timeline</a></p>'
                        f'<p><a href="{page}">Stop these emails</a></p>'
                    ),
                    headers={
                        "List-Unsubscribe": f"<{one_click}>",
                        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
                    },
                )
            )
        except Exception:
            logger.exception("Alert email to subscription %s failed", row.id)
            continue
        row.last_alerted_for = max(as_london(_aware(slot.valid_from)).date() for slot in fresh)
        session.commit()
        sent += 1
    return sent

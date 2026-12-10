"""Price alerts: double opt-in, signed unsubscribe, one email per day, privacy."""

import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import alerts
from app.config import Settings
from app.main import create_app
from app.models import AlertSubscription
from app.services.ingest import store_agile
from app.settlement import floor_half_hour


@pytest.fixture
def alert_settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url="sqlite://",
        rate_limit_per_minute=1000,
        agile_product_code="AGILE-24-10-01",
        default_gsp="C",
        cors_origins="",
        email_backend="console",
        alert_secret="test-secret-that-is-long-enough",
        public_site_url="https://example.test",
        public_api_url="https://api.example.test",
        alert_subscribe_per_hour=50,
    )


@pytest.fixture
def alert_client(alert_settings: Settings):
    with TestClient(create_app(alert_settings)) as test_client:
        yield test_client


def _sent(client: TestClient) -> list[alerts.EmailMessage]:
    return client.app.state.email_sender.sent


def _token(message: alerts.EmailMessage) -> str:
    match = re.search(r"confirm=([A-Za-z0-9_\-]+)", message.text)
    assert match
    return match.group(1)


def _subscribe(client: TestClient, email: str = "Person@Example.com", threshold: float = 10):
    return client.post(
        "/alerts/subscribe",
        json={"email": email, "region": "C", "threshold_pence": threshold},
    )


def test_signup_needs_confirmation_and_does_not_leak_who_is_subscribed(alert_client):
    first = _subscribe(alert_client)
    assert first.status_code == 202
    assert len(_sent(alert_client)) == 1
    assert _sent(alert_client)[0].to == "person@example.com"

    # Within the cooldown, a repeat sign-up sends nothing but answers the same.
    again = _subscribe(alert_client)
    assert again.status_code == 202 and again.json() == first.json()
    assert len(_sent(alert_client)) == 1

    confirmed = alert_client.post("/alerts/confirm", json={"token": _token(_sent(alert_client)[0])})
    assert confirmed.status_code == 200

    # A confirmed address can't be changed or spammed by someone else.
    third = _subscribe(alert_client, threshold=50)
    assert third.json() == first.json()
    assert len(_sent(alert_client)) == 1
    with alert_client.app.state.session_factory() as session:
        row = session.scalar(select(AlertSubscription))
        assert row.threshold_pence == Decimal("10")
        assert row.token_hash == ""


def test_tokens_are_stored_only_as_hashes(alert_client):
    _subscribe(alert_client)
    token = _token(_sent(alert_client)[0])
    with alert_client.app.state.session_factory() as session:
        row = session.scalar(select(AlertSubscription))
        assert row.token_hash == alerts.hash_token(token)
        assert token not in row.token_hash


def test_bad_or_reused_confirmation_is_refused(alert_client):
    _subscribe(alert_client)
    token = _token(_sent(alert_client)[0])
    assert alert_client.post("/alerts/confirm", json={"token": "x" * 20}).status_code == 404
    assert alert_client.post("/alerts/confirm", json={"token": token}).status_code == 200
    assert alert_client.post("/alerts/confirm", json={"token": token}).status_code == 404


def test_invalid_input_is_rejected(alert_client):
    bad_email = alert_client.post(
        "/alerts/subscribe", json={"email": "not-an-email", "region": "C", "threshold_pence": 5}
    )
    assert bad_email.status_code == 422
    bad_region = alert_client.post(
        "/alerts/subscribe", json={"email": "a@example.com", "region": "I", "threshold_pence": 5}
    )
    assert bad_region.status_code == 422
    too_high = alert_client.post(
        "/alerts/subscribe", json={"email": "a@example.com", "region": "C", "threshold_pence": 500}
    )
    assert too_high.status_code == 422


def test_alerts_are_off_without_configuration(client: TestClient):
    response = client.post(
        "/alerts/subscribe", json={"email": "a@example.com", "region": "C", "threshold_pence": 5}
    )
    assert response.status_code == 503


def test_signups_are_rate_limited_per_visitor(alert_settings: Settings):
    alert_settings.alert_subscribe_per_hour = 2
    with TestClient(create_app(alert_settings)) as client:
        assert _subscribe(client, "a@example.com").status_code == 202
        assert _subscribe(client, "b@example.com").status_code == 202
        assert _subscribe(client, "c@example.com").status_code == 429


def _seed_prices(client: TestClient, start: datetime, prices: list[str]) -> None:
    payload = {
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
    with client.app.state.session_factory() as session:
        store_agile(session, payload, "E-1R-AGILE-24-10-01-C", "C", datetime.now(UTC))


def _confirmed(client: TestClient) -> None:
    _subscribe(client)
    client.post("/alerts/confirm", json={"token": _token(_sent(client)[0])})


def test_due_alert_is_sent_once_per_day_with_one_click_unsubscribe(alert_client, alert_settings):
    _confirmed(alert_client)
    start = floor_half_hour(datetime.now(UTC)) + timedelta(hours=1)
    _seed_prices(alert_client, start, ["30", "8", "6", "40", "9"])
    sender = alert_client.app.state.email_sender
    factory = alert_client.app.state.session_factory
    with factory() as session:
        assert alerts.send_due_alerts(session, sender, alert_settings, datetime.now(UTC)) == 1
    message = _sent(alert_client)[-1]
    assert "as low as 6.0p/kWh" in message.subject
    assert message.text.count("\n- ") == 2  # two separate cheap runs
    assert message.headers["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert "/alerts/unsubscribe?id=" in message.headers["List-Unsubscribe"]
    with factory() as session:
        assert alerts.send_due_alerts(session, sender, alert_settings, datetime.now(UTC)) == 0


def test_no_alert_when_nothing_is_cheap_enough(alert_client, alert_settings):
    _confirmed(alert_client)
    start = floor_half_hour(datetime.now(UTC)) + timedelta(hours=1)
    _seed_prices(alert_client, start, ["30", "20", "11"])
    with alert_client.app.state.session_factory() as session:
        sent = alerts.send_due_alerts(
            session, alert_client.app.state.email_sender, alert_settings, datetime.now(UTC)
        )
    assert sent == 0


def test_unconfirmed_signups_get_no_alerts_and_are_purged(alert_client, alert_settings):
    _subscribe(alert_client)
    start = floor_half_hour(datetime.now(UTC)) + timedelta(hours=1)
    _seed_prices(alert_client, start, ["1", "1"])
    factory = alert_client.app.state.session_factory
    sender = alert_client.app.state.email_sender
    with factory() as session:
        assert alerts.send_due_alerts(session, sender, alert_settings, datetime.now(UTC)) == 0
        later = datetime.now(UTC) + timedelta(hours=49)
        alerts.send_due_alerts(session, sender, alert_settings, later)
        assert session.scalar(select(AlertSubscription)) is None


def test_signed_unsubscribe_deletes_the_address(alert_client, alert_settings):
    _confirmed(alert_client)
    with alert_client.app.state.session_factory() as session:
        row = session.scalar(select(AlertSubscription))
        row_id, email = row.id, row.email
    forged = alert_client.post("/alerts/unsubscribe", params={"id": row_id, "sig": "0" * 64})
    assert forged.status_code == 400
    signature = alerts.unsubscribe_signature(alert_settings.alert_secret, row_id, email)
    done = alert_client.post("/alerts/unsubscribe", params={"id": row_id, "sig": signature})
    assert done.status_code == 200
    with alert_client.app.state.session_factory() as session:
        assert session.scalar(select(AlertSubscription)) is None
    # A second click is harmless.
    again = alert_client.post("/alerts/unsubscribe", params={"id": row_id, "sig": signature})
    assert again.status_code == 200

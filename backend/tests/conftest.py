import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url="sqlite://",
        rate_limit_per_minute=1000,
        agile_product_code="AGILE-24-10-01",
        default_gsp="C",
        cors_origins="",
    )


@pytest.fixture
def client(settings: Settings) -> TestClient:
    application = create_app(settings)
    with TestClient(application) as test_client:
        yield test_client

from types import SimpleNamespace
from unittest.mock import MagicMock

from app.db import BASELINE_REVISION, upgrade_schema


def test_pre_alembic_database_is_stamped_at_the_baseline(monkeypatch):
    stamped: dict[str, str] = {}

    def fake_stamp(_cfg, revision: str) -> None:
        stamped["revision"] = revision

    monkeypatch.setattr(
        "app.db.inspect",
        lambda _engine: SimpleNamespace(get_table_names=lambda: ["agile_prices"]),
    )
    monkeypatch.setattr("alembic.command.stamp", fake_stamp)
    engine = MagicMock()
    engine.dialect.name = "postgresql"
    engine.url.render_as_string.return_value = "postgresql+psycopg://u:p@db/gbpower"

    upgrade_schema(engine)

    assert stamped["revision"] == BASELINE_REVISION
    assert BASELINE_REVISION == "0001"

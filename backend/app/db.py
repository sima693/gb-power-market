import logging
from collections.abc import Iterator
from pathlib import Path

from fastapi import Request
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings

logger = logging.getLogger("gbpower.db")

# Databases created with create_all, before Alembic, match this revision and
# nothing later. Stamping "head" would skip every migration added after 0001.
BASELINE_REVISION = "0001"


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        # One shared connection so an in-memory database survives across sessions.
        return create_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    return create_engine(url, pool_pre_ping=True)


def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session(request: Request) -> Iterator[Session]:
    factory = request.app.state.session_factory
    with factory() as session:
        yield session


def ensure_timescale(engine: Engine) -> None:
    """Turn the time-series tables into hypertables when Timescale is installed.

    Each statement is its own transaction. One failure must not roll back the
    others, and it must not disappear: plain Postgres has no Timescale, and
    that is logged rather than ignored.
    """
    if engine.dialect.name != "postgresql":
        return
    statements = [
        "CREATE EXTENSION IF NOT EXISTS timescaledb",
        "SELECT create_hypertable('agile_prices', 'valid_from', if_not_exists => TRUE)",
        "SELECT create_hypertable('system_prices', 'start_time', if_not_exists => TRUE)",
        "SELECT create_hypertable('generation_outturn', 'start_time', if_not_exists => TRUE)",
        "SELECT create_hypertable('demand_outturn', 'start_time', if_not_exists => TRUE)",
        "SELECT create_hypertable('carbon_intensity', 'start_time', if_not_exists => TRUE)",
    ]
    for statement in statements:
        try:
            with engine.begin() as conn:
                conn.execute(text(statement))
        except SQLAlchemyError as exc:
            logger.warning("Timescale step failed: %s (%s)", statement, exc)


def upgrade_schema(engine: Engine) -> None:
    """Apply Alembic migrations. SQLite tests keep create_all.

    A database created before Alembic already has the tables and no
    alembic_version row. Stamp it at the baseline revision, which is the
    schema those tables were created with. Later revisions still run.
    """
    from app.models import Base

    if engine.dialect.name != "postgresql":
        Base.metadata.create_all(engine)
        return
    from alembic import command
    from alembic.config import Config

    ini = Path(__file__).resolve().parent / "alembic.ini"
    cfg = Config(str(ini))
    cfg.set_main_option("sqlalchemy.url", engine.url.render_as_string(hide_password=False))
    names = set(inspect(engine).get_table_names())
    if "agile_prices" in names and "alembic_version" not in names:
        command.stamp(cfg, BASELINE_REVISION)
        return
    command.upgrade(cfg, "head")


def database_ready(engine: Engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False


def build_session_factory(settings: Settings) -> tuple[Engine, sessionmaker[Session]]:
    engine = make_engine(settings.database_url)
    return engine, session_factory(engine)

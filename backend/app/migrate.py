"""Apply the schema once, before the API and the scheduler start.

Both of those processes used to migrate on startup. On an empty database they
ran at the same moment and one of them failed.
"""

import logging

from app.config import Settings
from app.db import ensure_timescale, make_engine, upgrade_schema

logger = logging.getLogger("gbpower.migrate")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    settings = Settings()
    engine = make_engine(settings.database_url)
    try:
        upgrade_schema(engine)
        ensure_timescale(engine)
    except Exception:
        logger.exception("migration failed")
        return 1
    finally:
        engine.dispose()
    logger.info("schema is current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

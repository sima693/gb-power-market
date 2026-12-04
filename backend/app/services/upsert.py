"""Insert-or-update on the natural key. A second run changes values, not row count."""

from collections.abc import Iterable, Iterator

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session


def _chunks(rows: list[dict], size: int) -> Iterator[list[dict]]:
    for start in range(0, len(rows), size):
        yield rows[start : start + size]


def upsert(
    session: Session,
    model: type,
    rows: Iterable[dict],
    key_columns: list[str],
    chunk_size: int = 200,
) -> int:
    """Write rows. Conflict on `key_columns` updates every other column.

    Chunked because SQLite rejects a single statement with more than 999 bound
    parameters, and a day of FUELHH is a few thousand cells.
    """
    pending = list(rows)
    if not pending:
        return 0
    dialect = session.get_bind().dialect.name
    insert = pg_insert if dialect == "postgresql" else sqlite_insert
    update_columns = [column for column in pending[0] if column not in key_columns]
    written = 0
    for batch in _chunks(pending, chunk_size):
        stmt = insert(model).values(batch)
        stmt = stmt.on_conflict_do_update(
            index_elements=key_columns,
            set_={column: stmt.excluded[column] for column in update_columns},
        )
        session.execute(stmt)
        written += len(batch)
    session.commit()
    return written

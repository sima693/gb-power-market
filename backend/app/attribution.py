"""Contains BMRS data © Elexon Limited copyright and database right."""

from datetime import datetime


def elexon_attribution(year: int | None = None) -> str:
    year = year if year is not None else datetime.now().year
    return f"Contains BMRS data © Elexon Limited copyright and database right {year}"

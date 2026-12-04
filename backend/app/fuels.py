"""BMRS fuel-type codes, as published on FUELHH."""

FUEL_LABELS = {
    "BIOMASS": "Biomass",
    "CCGT": "Gas (CCGT)",
    "COAL": "Coal",
    "NPSHYD": "Hydro",
    "NUCLEAR": "Nuclear",
    "OCGT": "Gas (OCGT)",
    "OIL": "Oil",
    "OTHER": "Other",
    "PS": "Pumped storage",
    "WIND": "Wind",
    "INTELEC": "Interconnector ElecLink",
    "INTEW": "Interconnector East-West",
    "INTFR": "Interconnector France",
    "INTGRNL": "Interconnector Greenlink",
    "INTIFA2": "Interconnector IFA2",
    "INTIRL": "Interconnector Moyle",
    "INTNED": "Interconnector Netherlands",
    "INTNEM": "Interconnector Nemo",
    "INTNSL": "Interconnector North Sea Link",
    "INTVKL": "Interconnector Viking Link",
}


def fuel_kind(fuel_type: str) -> str:
    """Split the BMRS chart into plant, storage, and cross-border flow.

    Interconnector codes all start with INT. A negative MW figure on those
    rows is export. Pumped storage (PS) is negative when the pumps are on.
    FUELHH has no solar series: embedded solar is not in this metered mix.
    """
    if fuel_type.startswith("INT"):
        return "interconnector"
    if fuel_type == "PS":
        return "storage"
    return "generation"


def fuel_label(fuel_type: str) -> str:
    return FUEL_LABELS.get(fuel_type, fuel_type)

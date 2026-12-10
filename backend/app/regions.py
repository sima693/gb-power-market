"""GSP region letters and the Agile tariff-code shape."""

# National Grid GSP groups. There is no I and no O.
GSP_GROUPS = frozenset("ABCDEFGHJKLMNP")


def parse_gsp(region: str) -> str:
    code = region.strip().upper()
    if code not in GSP_GROUPS:
        raise ValueError("region must be a GSP group letter A-P, excluding I and O")
    return code


def agile_tariff_code(product_code: str, gsp: str) -> str:
    """Direct import tariff code. The last character is the GSP region."""
    return f"E-1R-{product_code}-{parse_gsp(gsp)}"


# Carbon Intensity API region IDs for each GSP group. The API uses the DNO
# licence areas, which line up one to one with the Agile regions.
CARBON_REGION_IDS: dict[str, int] = {
    "A": 10,  # East England
    "B": 9,  # East Midlands
    "C": 13,  # London
    "D": 6,  # North Wales and Merseyside
    "E": 8,  # West Midlands
    "F": 4,  # North East England
    "G": 3,  # North West England
    "H": 12,  # South England
    "J": 14,  # South East England
    "K": 7,  # South Wales
    "L": 11,  # South West England
    "M": 5,  # Yorkshire
    "N": 2,  # South Scotland
    "P": 1,  # North Scotland
}


def carbon_region_id(gsp: str) -> int:
    return CARBON_REGION_IDS[parse_gsp(gsp)]

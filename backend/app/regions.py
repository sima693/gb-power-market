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

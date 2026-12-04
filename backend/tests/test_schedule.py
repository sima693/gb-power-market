import pytest

from app.collect import resolve_regions


def test_blank_region_uses_the_default():
    assert resolve_regions(None, "c") == ["C"]
    assert resolve_regions("  ", "J") == ["J"]


def test_all_means_every_gsp_letter():
    regions = resolve_regions("all", "C")
    assert regions == sorted(regions)
    assert "I" not in regions
    assert "O" not in regions
    assert len(regions) == 14


def test_unknown_region_is_rejected():
    with pytest.raises(ValueError):
        resolve_regions("I", "C")

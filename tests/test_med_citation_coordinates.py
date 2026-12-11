"""Check page locators used to compare retained publication metadata."""

from pathlib import Path


def test_discontinuous_page_range(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    from compare_med_citation_coordinates_20261211 import coordinates

    serials = ["1234-5679"]
    expected = {("1234-5679", "2001", "364", "4")}
    assert coordinates(serials, "2001 Jun", "4", "364, 366-9") == expected
    assert coordinates(serials, "2001 Jun", "4", "364–370") == expected
    assert not coordinates(serials, "2001 Jun", "4", ", 366-9")

"""Check page locators used to compare retained publication metadata."""

from pathlib import Path

import pytest


def test_discontinuous_page_range(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    from compare_med_citation_coordinates_20261211 import coordinates

    serials = ["1234-5679"]
    expected = {("1234-5679", "2001", "364", "4")}
    assert coordinates(serials, "2001 Jun", "4", "364, 366-9") == expected
    assert coordinates(serials, "2001 Jun", "4", "364–370") == expected
    assert not coordinates(serials, "2001 Jun", "4", ", 366-9")


def test_native_and_provider_identities(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    from compare_med_citation_coordinates_20261211 import check_bibliography_pointer, med_id_error

    row = {"record_pointer": "/42", "item_pointer": "/42/External links/literature/0",
           "native_role": "bibliography"}
    check_bibliography_pointer(row)
    check_bibliography_pointer({**row, "item_pointer": "/42/External links/literature"})
    for change in ({"record_pointer": "/43"}, {"native_role": "reference"},
                   {"item_pointer": "0"}, {"item_pointer": "/42/Reference/0"}):
        with pytest.raises(ValueError):
            check_bibliography_pointer({**row, **change})
    med = {"id": "123", "pmid": "123", "doi": "10.1234/example"}
    assert med_id_error(med) is None
    assert med_id_error({**med, "doi": " "}) == "invalid_doi"
    assert med_id_error({**med, "id": "124"}) == "unverified_pmid"


def test_full_replays_saved_pilot_before_comparing_batch(monkeypatch, tmp_path):
    import json
    from argparse import Namespace

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    import compare_med_citation_coordinates_20261211 as reader

    saved = {"selected_pmids": 1, "by_pmid": {"42": {"items": ["/1/External links/literature/0"]}},
             "control": {}}
    path = tmp_path / "pilot.json"
    path.write_text(json.dumps(saved))
    calls = []

    def compare(args):
        calls.append(args.only_pmid)
        return saved

    monkeypatch.setattr(reader, "compare", compare)
    args = Namespace(only_pmid=None, pilot=path)
    assert reader.compare_with_pilot(args) == saved
    assert calls == ["42", None]
    calls.clear()
    path.write_text(json.dumps({**saved, "control": {"different": True}}))
    with pytest.raises(ValueError, match="inconsistent"):
        reader.compare_with_pilot(args)
    assert calls == ["42"]
    for changed_count in (True, 1.0):
        path.write_text(json.dumps({**saved, "selected_pmids": changed_count}))
        calls.clear()
        with pytest.raises(ValueError, match="inconsistent"):
            reader.compare_with_pilot(args)
        assert calls == ["42"]

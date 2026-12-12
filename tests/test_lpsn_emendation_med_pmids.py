"""Check same-work identifier scope for the offline December 12 bibliography comparison."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import compare_lpsn_emendation_med_pmids_20261212 as comparison


def test_publication_and_emendation_identifiers_keep_separate_owners():
    source = {
        "publication_pmid": 100,
        "ijsem_list_doi": "10.1234/list",
        "emendations": [{"publication_pmid": 200, "publication_doi": "10.1234/amendment"}],
    }
    assert comparison.source_fields(source) == ("100", None)
    assert comparison.source_fields(source["emendations"][0]) == ("200", "10.1234/amendment")


def test_prefix_is_bounded_and_does_not_require_a_doi_suffix():
    assert comparison.DOI_PREFIX.search("DOI: 10.1234/")
    assert comparison.DOI_PREFIX.search("https://doi.org/10.1234/article")
    assert not comparison.DOI_PREFIX.search("910.1234/")
    assert not comparison.DOI_PREFIX.search("x10.1234/")


def test_med_result_needs_its_own_matching_identifiers():
    payload = {
        "resultList": {
            "result": [
                {"source": "PMC", "id": "PMC10", "pmid": "100", "doi": "10.1234/other"},
                {"source": "MED", "id": "200", "pmid": "201", "doi": "10.1234/mismatch"},
                {
                    "source": "MED",
                    "id": "300",
                    "pmid": "300",
                    "referenceList": [{"doi": "10.1234/cited"}],
                },
                {"source": "MED", "id": "400", "pmid": "400", "doi": "10.1234/own"},
            ]
        }
    }
    assert list(comparison.med_entries(payload)) == [(2, "300", None), (3, "400", "10.1234/own")]


def test_full_rejects_changed_saved_pilot_before_population(tmp_path, monkeypatch):
    (tmp_path / "pilot.json").write_bytes(b'{"altered":true}\n')
    monkeypatch.setattr(comparison, "checked", lambda *_: b"pmid\titem_pointer\n100\t/1\n")
    monkeypatch.setattr(comparison, "pilot", lambda *_: {"original": True})
    monkeypatch.setattr(comparison, "compare", lambda *_: pytest.fail("Full source opened"))
    args = ["reader", "full"]
    for name in ("root", "lpsn", "september", "december", "out"):
        args.extend(["--" + name, str(tmp_path)])
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(ValueError, match="Saved pilot differs"):
        comparison.main()

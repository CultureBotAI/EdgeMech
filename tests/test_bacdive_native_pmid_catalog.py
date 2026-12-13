"""Check separate identifiers, citation positions and catalogue records."""

from pathlib import Path
from runpy import run_path


def test_same_item_pmid_matches_preserve_catalogue_roles(monkeypatch):
    directory = Path(__file__).resolve().parents[1] / "scripts" / "adhoc"
    with monkeypatch.context() as scope:
        scope.syspath_prepend(str(directory))
        rows = run_path(str(directory / "compare_bacdive_native_pmid_catalog.py"))["catalogue_rows"]
    works = {
        "10.1/a": {
            "same_item_pmids": {"101": {}, "102": {}},
            "mentions": {"bibliography_doi": 3, "with_same_item_pmid": 2},
        },
        "10.1/b": {"same_item_pmids": {}, "mentions": {"reference_doi": 1}},
    }
    catalog = {
        "p": {"kind": "pdf", "identifiers": ["DOI:10.1/A", "PMID:101", "pmid:101"]},
        "q": {"kind": "pdf", "identifiers": ["pmid:102"]},
        "r": {"kind": "abstract", "identifiers": ["pmid:101", "doi:10.1/b"]},
        "s": {"kind": "artifact", "identifiers": ["pmid:101"]},
        "t": {"kind": "pdf", "identifiers": ["source:archive-101", "pmid:1010"]},
    }
    assert list(rows(works, catalog)) == [
        ("10.1/a", 0, 3, 2, "101|102", "p", "101=p", "102=q", "101=r", "101=s"),
        ("10.1/b", 1, 0, 0, "", "r", "", "", "", ""),
    ]

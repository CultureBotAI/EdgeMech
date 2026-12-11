import importlib
from collections import Counter
from pathlib import Path


def test_pmid_without_typed_doi_retains_roles_pointers_and_other_field_matches(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    audit = importlib.import_module("reconcile_bacdive_pmid_only_items_20261211")
    record = {
        "General": {"BacDive-ID": 12},
        "Reference": [{"pubmed": 5, "doi/url": "10.1234/ABC"}, {"pubmed": 9}],
        "External links": {
            "literature": [
                {"Pubmed-ID": "0005", "DOI": "", "note": "doi:10.4321/X"},
                {"Pubmed-ID": "bad"},
            ]
        },
    }
    counts, seen = Counter(), set()
    rows = audit.inspect_record(1, record, {"5": {"10.1234/abc"}}, {}, counts, seen)
    assert seen == {("5", "10.1234/abc")}
    assert counts["invalid_pmid_fields"] == 1
    assert [(row["source_role"], row["item"]) for row in rows] == [
        ("reference", "/1/Reference/1"),
        ("bibliography", "/1/External links/literature/0"),
    ]
    assert rows[0]["doi_keys_paired_with_pmid_on_other_items"] == {"9": []}
    assert rows[1]["doi_keys_paired_with_pmid_on_other_items"] == {"5": ["10.1234/abc"]}
    assert rows[1]["pmid_fields"] == {"Pubmed-ID": "0005"}
    assert rows[1]["doi_tokens_elsewhere_on_this_item"] == [
        {"item_relative_path": ("note",), "raw": "10.4321/X", "span": [4, 13], "key": "10.4321/x"}
    ]

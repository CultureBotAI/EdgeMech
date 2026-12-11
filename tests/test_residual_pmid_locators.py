import importlib
from pathlib import Path


def test_locators_keep_source_positions_and_exclude_cited_works(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    reader = importlib.import_module("index_residual_pmid_locators_20261211")
    item = dict.fromkeys(reader.BIBLIOGRAPHIC_FIELDS, "")
    item.update({
        "uid": "123",
        "articleids": [{"idtype": "pubmed", "value": "123"},
                       {"idtype": "pii", "value": "10.1234/LOC"},
                       {"idtype": "pmc", "value": "PMC555"}],
        "references": [{"doi": "10.1234/cited-only"}],
    })
    expected = {**reader.identifier_row(item, "123"), "response_sha256": "a" * 64}
    row = reader.source_row(item, "123", expected)
    assert row["doi_lexemes_in_locators"] == [
        {"field": "articleids/1/value", "raw": "10.1234/LOC", "key": "10.1234/loc"}
    ]
    assert reader.summarize({"123": row})["pmids_with_pmc_locator"] == 1

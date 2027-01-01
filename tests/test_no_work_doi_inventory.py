"""Keep ambiguous same-record tokens separate from unique item matches."""

import importlib
from pathlib import Path


def test_numbered_reference_counts_and_bibliography(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    inventory = importlib.import_module("inventory_bacdive_citations_without_work_dois_20261212")
    record = {
        "General": {"@ref": [1, 2, 3]},
        "Reference": [{"@id": 1}, {"@id": 2}, {"@id": 2}],
        "External links": [{"literature": {"Pubmed-ID": "99"}}],
    }
    data = inventory.sources(10, record)
    assert data["ref_tokens"] == 3
    assert data["tokens_with_one_numbered_item"] == 1
    assert data["tokens_with_multiple_numbered_items"] == 1
    assert data["bibliography"][0]["pointer"] == "/10/External links/0/literature"
    assert data["bibliography"][0]["identifiers"] == {"Pubmed-ID": "99"}

import gzip
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("compare_missing_pmid_bibliographies_20261212")


def witness(record, strain, pmid, **kwargs):
    doi = "10.1000/abc"
    ptr = f"/{record}/External links/literature"
    return {
        "doi": doi,
        "role": "bibliography_doi",
        "item_pointer": ptr,
        "record_index": str(record),
        "bacdive_id": str(strain),
        "doi_pointer": ptr + "/DOI",
        "pair_status": "paired",
        "valid_pmids_json": f'["{pmid}"]',
        "pmid_fields_json": f'{{"Pubmed-ID": "{pmid}"}}',
        "raw_doi_token": doi,
        "start_char": 0,
        "end_char": len(doi),
        "resource_type": "",
        **kwargs,
    }


def test_roles_records_and_unique_items(audit):
    local = witness(0, 10, 300)
    elsewhere = witness(1, 20, 400)
    doi = local["doi"]
    rows = [
        local,
        {**local, "start_char": 20, "end_char": 31},
        elsewhere,
        witness(2, 30, 500, pair_status="withheld_multiple_dois"),
        witness(0, 10, 600, role="reference_doi"),
        witness(0, 10, 700, doi="10.1000/mismatch"),
    ]
    items = audit.bibliography(gzip.compress(audit.table(rows)), {doi})[doi]
    assert len(items) == 2
    assert len(items[local["item_pointer"]][1]) == 2
    original = {"record_index": "0", "bacdive_id": "10", "numbered_pair_status": "missing_pmid"}
    same = audit.comparison(original, items)
    assert (same["bibliography_class"], same["same_record_items"], same["other_record_items"]) == (
        "same_record",
        1,
        1,
    )
    assert same["qualifying_bibliography_pmids"] == '["300"]'
    assert same["numbered_pair_status"] == "missing_pmid"
    other = audit.comparison({**original, "record_index": "2", "bacdive_id": "30"}, items)
    assert (other["bibliography_class"], other["qualifying_bibliography_pmids"]) == (
        "other_records_only",
        '["300","400"]',
    )
    assert audit.comparison(original, {})["bibliography_class"] == "nowhere"
    with pytest.raises(ValueError, match="Record identity differs"):
        audit.comparison({**original, "bacdive_id": "20"}, items)


def test_external_evidence_rejects_disagreeing_identity_or_duplicate_position(audit):
    r = witness(0, 10, 300)
    for rows in [
        [r, r],
        [r, {**r, "pair_status": "paired_with_invalid"}],
        [{**r, "record_index": 3}],
    ]:
        with pytest.raises(ValueError):
            audit.bibliography(gzip.compress(audit.table(rows)), {r["doi"]})

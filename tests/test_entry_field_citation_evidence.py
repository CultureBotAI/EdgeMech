"""Check direct entry ownership separately from matching record bibliography."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from entry_field_citation_evidence_20261211 import digest, entry_owner


def test_entry_binds_to_a_unique_numbered_item_and_its_own_field():
    field = "/3/example/2"
    numbered = "/3/Reference/1"
    bib = "/3/External links/literature/0"
    doi = "10.5555/example"
    raw = b"producer\n"
    ident = (7, "urn:example", "5" * 64)
    native = dict(
        record_index=3,
        bacdive_id=9,
        selected_native_item={"pointer": field, "value": {"reference": 17}},
        selected_reference={
            "pointer": numbered,
            "value": {"@id": 17, "doi/url": doi, "pubmed": 18},
        },
    )
    field_owner = {"owner_pointer": field, "ref_pointer": field + "/@ref", "reference_id": "17"}
    items = {
        numbered: dict(
            role="reference_doi",
            dois=[[numbered + "/doi~1url", doi, doi]],
            pmids={numbered + "/pubmed": [18, "18"]},
        ),
        bib: dict(
            role="bibliography_doi",
            dois=[[bib + "/DOI", doi, doi]],
            pmids={bib + "/Pubmed-ID": ["18", "18"]},
        ),
    }
    occurrences = [
        dict(
            role=item["role"],
            raw_doi=doi,
            normalized_doi=doi,
            pointer=item["dois"][0][0],
            reference_pointer=key,
            reference_id="17" if key == numbered else None,
        )
        for key, item in items.items()
    ]
    record = dict(
        record_pointer="/3",
        record_internal_field_reference_links=[field_owner],
        doi_related_reference_entries=[dict(reference_id="17", pointer=numbered)],
        doi_occurrences=occurrences,
    )
    report = dict(strains=[dict(bacdive_id=9, records=[record])])
    candidate = dict(
        position=[3, 2, 3],
        source="entry",
        doi=[doi],
        pmid=["18"],
        reference_bindings=[dict(reference_id="17", candidate_items=[numbered])],
    )
    row = dict(
        ordinal=ident[0],
        occurrence_id=ident[1],
        row_sha256=ident[2],
        source_class="unique_entry",
        candidates=[candidate],
        producer=[[1, digest(raw)]],
    )
    mapping = dict(record_index=3, originals=[row], citation_items=items)
    assert entry_owner(native, mapping, report, ident, raw)["direct_article_dois"] == [doi]
    native["selected_native_item"]["value"]["reference"] = 17.0
    with pytest.raises(ValueError, match="Immediate entry"):
        entry_owner(native, mapping, report, ident, raw)
    native["selected_native_item"]["value"]["reference"] = 17
    field_owner["owner_pointer"] = "/3/example/1"
    with pytest.raises(ValueError, match="Immediate entry"):
        entry_owner(native, mapping, report, ident, raw)

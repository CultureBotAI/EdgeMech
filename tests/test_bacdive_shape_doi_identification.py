"""Check occurrence denominators, raw alias scope and malformed joins for the private shape census."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from bacdive_shape_doi_identification_20261210 import (  # noqa: E402
    LINKED,
    NO_FIELD,
    NO_LINK,
    classify,
    join,
)


def occurrence(number, disposition=LINKED):
    return {"row_number": number, "bacdive_id": 3, "occurrence_id": f"id:{number}",
            "row_sha256": f"row:{number}", "disposition": disposition}


def pair(number, doi):
    return {**occurrence(number), "normalized_doi": doi, "source_paths": [
        {"role": "reference_doi", "normalized_doi": doi, "pointer": "/1/Reference/2/doi~1url",
         "entry_raw_reference_id": 5, "field_raw_reference_id": 5},
    ]}


def test_count_mixed_status_once_and_preserve_distinct_missing_reasons():
    rows = [occurrence(1), occurrence(2), occurrence(3, NO_LINK), occurrence(4, NO_FIELD)]
    first = pair(1, "a")
    first["source_paths"].append({**first["source_paths"][0], "pointer": "/1/Reference/3/doi~1url"})
    result = join(rows, [first, pair(1, "absent"), pair(2, "a")], {
        "a": {"identification": "med_exact", "pairs": [{"status": "DOI_MATCH"}]},
    })
    summary = result["summary"]
    assert summary["occurrences_by_doi_count"] == {0: 2, 1: 1, 2: 1}
    assert summary["occurrences_by_status_combination"] == {
        "literal_absent_from_census + med_exact": 1, "med_exact": 1, NO_LINK: 1, NO_FIELD: 1,
    }
    assert summary["distinct_keys_with_status"] == {"med_exact": 1, "literal_absent_from_census": 1}
    assert summary["pairs_by_status"] == {"med_exact": 2, "literal_absent_from_census": 1}
    assert summary["field_reference_paths"] == 4
    assert len(result["rows"]) == 4 and summary["occurrences_with_status"]["med_exact"] == 2


def test_external_doi_bound_to_record_pointer_and_reference():
    source = pair(1, "a")
    alias = {"identification": "external_citation_identity_only", "external_citation_identity": {
        "indexed_doi": "b", "raw_reference_id": 5,
        "raw_items": [{"bacdive_id": 3, "doi_pointer": "/1/Reference/2/doi~1url"}],
    }}
    assert classify(source, alias)["external_indexed_doi"] == "b"
    source["source_paths"].append({**source["source_paths"][0], "field_raw_reference_id": 8})
    partial = classify(source, alias)
    assert partial["status"] == "alias_matches_some_paths" and partial["alias_matched_paths"] == 1
    for different in ({**source, "bacdive_id": 6}, {**source, "source_paths": [source["source_paths"][1]]}):
        missed = classify(different, alias)
        assert missed["status"] == "alias_outside_raw_item" and "external_indexed_doi" not in missed


@pytest.mark.parametrize("error", ["duplicate_occurrence", "duplicate_pair", "wrong_identity", "linked_without_pair"])
def test_broken_occurrence_links_refuse(error):
    rows, pairs = [occurrence(1)], [pair(1, "a")]
    if error == "duplicate_occurrence":
        rows *= 2
    elif error == "duplicate_pair":
        pairs *= 2
    elif error == "wrong_identity":
        pairs[0]["occurrence_id"] = "other"
    else:
        pairs.clear()
    with pytest.raises(ValueError):
        join(rows, pairs, {})

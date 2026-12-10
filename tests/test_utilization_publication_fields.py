"""Check field-owned citation boundaries on synthetic BacDive inputs, 2026-12-10."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from check_utilization_publication_fields_20261210 import field_rows, scan_table, sha  # noqa: E402


@pytest.mark.parametrize(("owner", "duplicate", "expected"), [(1, False, True), (2, False, False), (1, True, False)])
def test_same_observation_sign_and_unique_record_local_reference(owner, duplicate, expected):
    doi = "10.1000/example"
    item = {"Chebi-ID": 1, "kind of utilization tested": "example", "utilization activity": "-", "@ref": owner}
    references = [{"@id": 1, "doi/url": doi}, {"@id": 2}]
    if duplicate:
        references.append({"@id": "01"})
    record = {"Reference": references, "Physiology and metabolism": {"metabolite utilization": [item]}}
    mention = {"pointer": "/0/Reference/0/doi~1url", "role": "reference_doi", "normalized_doi": doi,
               "reference_pointer": "/0/Reference/0", "raw_token": doi, "start_char": 0, "end_char": len(doi)}
    case = {"all_record_doi_mentions": [mention]}
    mapping = {("example", "-"): ("TEST:1", "negative"), ("example", "+"): ("TEST:2", "positive")}
    result = field_rows(record, 0, case, doi, mapping)
    assert list(result) == [("TEST:1", "CHEBI:1")]
    field, = result["TEST:1", "CHEBI:1"]
    assert bool(field["matched_doi_items"]) is expected
    assert field["ambiguous_or_missing_reference"] is duplicate


def test_filtered_table_still_authenticates_every_physical_byte(tmp_path):
    path = tmp_path / "nodes.tsv"
    data = b"id\tcategory\nA\tx\nAA\ty\nB\tz\n"
    path.write_bytes(data)
    assert scan_table(path, sha(data), {"A"}) == [(2, sha(b"A\tx\n"), {"id": "A", "category": "x"})]
    path.write_bytes(data.replace(b"B\tz", b"B\tw"))
    with pytest.raises(ValueError):
        scan_table(path, sha(data), {"A"})


@pytest.mark.parametrize("owner", [None, [], False, "invalid", [None, "invalid"]])
def test_invalid_reference_items_never_identify_a_field_owner(owner):
    doi = "10.1000/example"
    item = {"Chebi-ID": 8, "kind of utilization tested": "example", "utilization activity": "+"}
    if owner is not None:
        item["@ref"] = owner
    record = {"Reference": [{"@id": "invalid", "doi/url": doi}],
              "Physiology and metabolism": {"metabolite utilization": item}}
    case = {"all_record_doi_mentions": [{"pointer": "/0/Reference/0/doi~1url", "role": "reference_doi",
            "normalized_doi": doi, "reference_pointer": "/0/Reference/0", "raw_token": doi, "start_char": 0,
            "end_char": len(doi)}]}
    result = field_rows(record, 0, case, doi, {("example", "+"): ("TEST:1", "positive")})
    field, = result["TEST:1", "CHEBI:8"]
    assert field["ambiguous_or_missing_reference"]
    assert not field["matched_doi_items"]

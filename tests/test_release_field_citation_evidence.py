"""Test the per-original release/field evidence projection, 2026-12-12."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from index_release_field_citation_evidence_20261212 import map_evidence

DOI = "10.1234/work"
OWNER = "/17/Reference/2"


def binding(ref="31", choices=(OWNER,)):
    return {"reference_id": ref, "candidate_items": list(choices)}


def candidate(pos, references, dois):
    return {"position": pos, "reference_bindings": references, "doi": dois}


def record(field=OWNER + "/doi~1url", token="10.1234/Work", role="reference_doi"):
    return {"record_index": 17, "citation_items": {OWNER: {"role": role, "dois": [[field, token, DOI]]}}}


def test_some_alternatives_keeps_positions_and_unresolved_reference():
    row = {"source_class": "multiple_entry", "candidates": [
        candidate([2, None, 4], [binding()], [DOI]),
        candidate([2, 0, 4], [binding("52", (OWNER, "/17/Reference/9")), binding("4", ())], []),
    ]}
    status, positions = map_evidence(record(), row, DOI)
    assert status == "matched_some_alternative_positions"
    assert [p["position"] for p in positions] == [[2, None, 4], [2, 0, 4]]
    assert positions[0]["bindings"] == [dict(binding(), matching_doi_fields=[OWNER + "/doi~1url"])]
    assert positions[1]["bindings"] == [
        dict(binding("52", (OWNER, "/17/Reference/9")), matching_doi_fields=[]),
        dict(binding("4", ()), matching_doi_fields=[]),
    ]


def test_all_positions_retains_which_item_supplied_the_common_doi():
    row = {"source_class": "multiple_entry", "candidates": [
        candidate([1], [binding()], [DOI]), candidate([2], [binding()], [DOI]),
    ]}
    status, positions = map_evidence(record(), row, DOI)
    assert status == "matched_all_alternative_positions"
    assert [p["bindings"][0]["reference_id"] for p in positions] == ["31", "31"]
    status, positions = map_evidence(record(), {"source_class": "unresolved", "candidates": []}, DOI)
    assert status == "unresolved_source_position" and positions == []


@pytest.mark.parametrize("source", [record(field=OWNER + "/title"), record(token="10.1234/another"),
                                   record(role="bibliography_doi")])
def test_reference_requires_the_items_typed_field_and_literal(source):
    row = {"source_class": "unique_entry", "candidates": [candidate([1], [binding()], [DOI])]}
    with pytest.raises(ValueError, match="typed field"):
        map_evidence(source, row, DOI)


def test_ambiguous_item_choices_cannot_cross_records():
    row = {"source_class": "unique_entry", "candidates": [
        candidate([1], [binding("1", (OWNER, "/18/Reference/2"))], []),
    ]}
    with pytest.raises(ValueError, match="outside its record"):
        map_evidence(record(), row, DOI)

"""Check occurrence-to-work support in the September BacDive citation complement."""

import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from index_bacdive_field_dois_outside_release_20261212 import (
    catalogue_reader,
    flattened_works,
    mapped_works,
)

ITEM = "/17/Reference/2"
KEY = "10.1234/letter"
OTHER = "10.1234/other"


@pytest.fixture
def fields():
    with sqlite3.connect(":memory:") as db:
        db.execute(
            "CREATE TABLE doi_occurrences (record_index,role,reference_pointer,"
            "normalized_doi,reference_id,pointer)"
        )
        db.executemany(
            "INSERT INTO doi_occurrences VALUES(?,?,?,?,?,?)",
            [
                (17, "reference_doi", ITEM, KEY, "31", ITEM + "/doi~1url"),
                (17, "bibliography_doi", ITEM, OTHER, "32", ITEM + "/doi~1url"),
            ],
        )
        yield catalogue_reader(db)


def matching_position(pos, key=KEY, ref="31"):
    return {
        "position": [pos],
        "reference_bindings": [{"reference_id": ref, "candidate_items": [ITEM]}],
        "doi": [key],
    }


def project(positions, fields, released=None, key=KEY):
    row = {
        "source_class": "unique_entry" if len(positions) == 1 else "multiple_entry",
        "candidates": positions,
    }
    record = {
        "record_index": 17,
        "citation_items": {
            ITEM: {"role": "reference_doi", "dois": [[ITEM + "/doi~1url", key, key]]}
        },
    }
    return list(mapped_works(row, record, released, fields))


def test_same_release_key_excluded_but_different_release_key_keeps_witness(fields):
    candidate = matching_position(3)
    assert project([candidate], fields, released=KEY) == []
    assert project([candidate], fields, released=OTHER) == project([candidate], fields)
    doi, support, evidence = project([candidate], fields)[0]
    assert (doi, support) == (KEY, "matched_unique_position")
    assert evidence["bindings"] == [
        {
            "position": [3],
            "reference_id": "31",
            "item": ITEM,
            "doi_field": ITEM + "/doi~1url",
        }
    ]


def test_common_and_possible_only_preserve_distinct_source_positions(fields):
    positions = [matching_position(3), matching_position(4)]
    [(doi, status, evidence)] = project(positions, fields)
    assert (doi, status) == (KEY, "matched_all_alternative_positions")
    assert [b["position"] for b in evidence["bindings"]] == [[3], [4]]
    positions[1] = {"position": [4], "reference_bindings": [], "doi": []}
    [(doi, status, evidence)] = project(positions, fields)
    assert (doi, status) == (KEY, "matched_some_alternative_positions")
    assert evidence["candidate_positions"] == [[3], [4]]
    assert [b["position"] for b in evidence["bindings"]] == [[3]]


def test_same_key_on_wrong_numbered_reference_is_rejected(fields):
    with pytest.raises(ValueError, match="Wrong numbered citation"):
        project([matching_position(3, ref="32")], fields)


def test_record_bibliography_cannot_substitute_for_numbered_reference(fields):
    with pytest.raises(ValueError, match="Expected one typed native citation"):
        project([matching_position(3, key=OTHER, ref="32")], fields, key=OTHER)


def test_direct_dois_keep_work_specific_coverage_of_all_matching_fields():
    positions = [f"/17/Morphology/cell morphology/{i}/motility" for i in (0, 1)]
    other_item = "/17/Reference/3"
    row = dict(
        transform="motility",
        field_status="matching_field_with_doi",
        field_pointers=positions,
        direct_dois=sorted([KEY, OTHER]),
        field_to_reference_item_and_doi=[
            [positions[0], ITEM, KEY],
            [positions[1], ITEM, KEY],
            [positions[1], other_item, OTHER],
        ],
    )
    native = {
        (ITEM, KEY): {("31", ITEM + "/doi~1url")},
        (other_item, OTHER): {("32", other_item + "/doi~1url")},
    }
    result = {key: evidence for key, _, evidence in flattened_works(row, None, lambda _: native)}
    assert result[KEY]["position_extent"] == "all_matching_fields"
    assert result[OTHER]["position_extent"] == "some_matching_fields"
    assert result[OTHER]["candidate_positions"] == positions
    assert [b["position"] for b in result[OTHER]["bindings"]] == [positions[1]]

    row["field_to_reference_item_and_doi"] = [
        [positions[0], ITEM, KEY],
        [positions[1], other_item, None],
    ]
    row["direct_dois"] = [KEY]
    [(_, _, partial)] = flattened_works(row, None, lambda _: native)
    assert partial["position_extent"] == "some_matching_fields"
    assert partial["candidate_positions"] == positions
    assert [b["position"] for b in partial["bindings"]] == positions[:1]

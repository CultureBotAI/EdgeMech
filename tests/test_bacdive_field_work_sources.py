"""Field-to-numbered-item scope and DOI equivalence in the four-family projection."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from bacdive_field_work_sources_20261212 import flat_bindings  # noqa: E402

FIELD = "/5/External links/culture collection no."
OWNER = "/5/Reference/1"
DOI = "10.1234/example"


def deposit(**updates):
    row = dict(transform="deposit", field_status="unique_reference_items", field_pointers=[FIELD],
               field_to_reference_item_and_doi=[[FIELD, OWNER, DOI]], direct_dois=[DOI])
    return {**row, **updates}


def test_uniquely_resolved_numbered_item_and_null_item():
    row = deposit(field_to_reference_item_and_doi=[[FIELD, OWNER, DOI], [FIELD, "/5/Reference/2", None]])
    assert list(flat_bindings(row)) == [(DOI, FIELD, OWNER)]


def test_candidate_only_and_record_bibliography_do_not_supply_direct_doi():
    row = deposit(field_status="historical_encoding_ambiguous_tokens", field_to_reference_item_and_doi=[],
                  direct_dois=[], record_doi_roles=["bibliography_doi"],
                  historical_deposit_encoding={"candidate_field_to_reference_item_and_doi": [[FIELD, OWNER, DOI]]})
    assert list(flat_bindings(row)) == []
    row.update(direct_dois=[DOI], field_to_reference_item_and_doi=[[FIELD, OWNER, DOI]])
    with pytest.raises(ValueError, match="does not qualify"):
        list(flat_bindings(row))


def test_retain_distinct_field_and_owner_positions_for_the_same_work():
    fields = ["/5/Morphology/cell morphology/0/cell shape", "/5/Morphology/cell morphology/1/cell shape"]
    links = [[fields[0], "/5/Reference", DOI], [fields[1], "/5/Reference", DOI]]
    row = dict(transform="shape", field_status="shape_field_with_linked_bibliographic_doi",
               field_pointers=fields, field_to_reference_item_and_doi=links, direct_dois=[DOI])
    assert list(flat_bindings(row)) == [(DOI, f, "/5/Reference") for f in fields]


@pytest.mark.parametrize(("field", "item"), [
    (FIELD, "/6/Reference/1"),
    (FIELD, "/5/External links/literature/1"),
    ("/5/General/doi", OWNER),
    ("/5/Morphology/cell morphology/cell shape", OWNER),
])
def test_field_and_numbered_reference_must_have_their_own_roles_on_one_record(field, item):
    row = deposit(field_pointers=[field], field_to_reference_item_and_doi=[[field, item, DOI]])
    with pytest.raises(ValueError, match="Wrong field"):
        list(flat_bindings(row))


@pytest.mark.parametrize("direct", [[], [DOI, DOI], ["10.1234/other"]])
def test_contradictory_direct_set_fails_before_first_result(direct):
    with pytest.raises(ValueError, match="set differs"):
        next(flat_bindings(deposit(direct_dois=direct)))


def test_repeated_position_fails_before_first_result():
    with pytest.raises(ValueError, match="Repeated"):
        next(flat_bindings(deposit(field_to_reference_item_and_doi=[[FIELD, OWNER, DOI], [FIELD, OWNER, DOI]])))


@pytest.mark.parametrize("extra", [FIELD, "/6/External links/culture collection no.", "/5/Reference/3"])
def test_matching_field_denominator_includes_only_unique_fields_on_source_record(extra):
    with pytest.raises(ValueError, match="position denominator"):
        next(flat_bindings(deposit(field_pointers=[FIELD, extra])))

"""Check record-role separation and exact observation linkage in the citation extension."""

import importlib
from collections import defaultdict
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("extend_authored_citation_index_20261210")


def example():
    owner = "/0/property/1"
    ref = "/0/Reference/1"
    field = dict(
        observation_pointer=owner,
        raw_activity="-",
        source_property="property",
        ambiguous_or_missing_reference=False,
        raw_ref=[3],
        candidate_reference_items=[[ref]],
        matched_doi_items=[ref],
    )
    mention = dict(
        role="reference_doi",
        normalized_doi="a",
        reference_id="3",
        pointer=ref + "/doi~1url",
        reference_pointer=ref,
        identity={"acquisition_doi": "a"},
    )
    record = dict(
        record_internal_field_reference_links=[
            dict(owner_pointer=owner, ref_pointer=owner + "/@ref", reference_id="3")
        ],
        doi_occurrences=[
            mention,
            dict(
                role="bibliography_doi",
                normalized_doi="b",
                reference_id=None,
                reference_pointer=None,
                identity={"acquisition_doi": "b"},
            ),
            dict(role="record_doi", normalized_doi="v"),
            dict(
                role="reference_doi",
                reference_pointer="/0/Reference/2",
                reference_id="4",
                normalized_doi="d",
                identity={"dataset_doi": "d"},
            ),
        ],
    )
    return field, record


def test_only_field_owner_contributes(reader):
    field, record = example()
    (observed,) = reader.match_utilization(record, [field])
    assert [p["source_mention"]["normalized_doi"] for p in observed["paths"]] == ["a"]
    assert observed["raw_activity"] == "-"
    keys = reader.role_keys({"strains": [{"records": [record]}]})
    assert keys["record_doi"] == {"v"}
    assert keys["dataset_doi"] == {"d"}
    assert keys["acquisition_doi"] == {"a", "b"}


@pytest.mark.parametrize(
    "change", ["ordinal_owner", "record_only", "different_id", "duplicated_link", "ambiguous"]
)
def test_unbound_utilization_fails(reader, change):
    field, record = example()
    if change == "ordinal_owner":
        record["record_internal_field_reference_links"][0]["owner_pointer"] = "/other"
    if change == "record_only":
        record["doi_occurrences"][0]["role"] = "bibliography_doi"
    if change == "different_id":
        record["doi_occurrences"][0]["reference_id"] = "4"
    if change == "duplicated_link":
        record["record_internal_field_reference_links"] *= 2
    if change == "ambiguous":
        field["candidate_reference_items"][0].append("/0/Reference/2")
    with pytest.raises(ValueError):
        reader.match_utilization(record, [field])


def test_deduplication_across_predecessor(reader):
    previous = defaultdict(set, acquisition_doi={"a", "b"}, record_doi={"version-one"})
    addition = defaultdict(set, acquisition_doi={"b", "c"}, dataset_doi={"deposit"})
    result = reader.compare_keys(previous, addition)
    assert result["acquisition_doi"] == dict(previous=2, addition=2, shared=1, new=1, combined=3)
    assert result["record_doi"]["addition"] == 0
    assert result["dataset_doi"]["new"] == 1

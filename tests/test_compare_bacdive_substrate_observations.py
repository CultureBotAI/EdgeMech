import importlib
from pathlib import Path

import pytest


@pytest.fixture
def projection(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("compare_bacdive_substrate_observations_20261212")


def test_complete_source_array_retains_native_values_and_immediate_references(projection):
    p = projection
    first = {
        "@ref": 23,
        "Chebi-ID": 3,
        "metabolite": "a",
        p.ACTIVITY: "+",
        "kind of utilization tested": "growth",
    }
    second = {
        p.ACTIVITY: "-",
        "kind of utilization tested": "growth",
        "@ref": 24,
        "metabolite": "b",
    }
    data = {
        "General": {"BacDive-ID": 295},
        "Name and taxonomic classification": {
            "species": "Tolumonas osonensis",
            "type strain": "yes",
        },
        p.SECTION: {"other": None, p.BLOCK: [first, second, {"@ref": 100, "metabolite": "c"}]},
        "Reference": [{"@id": 24, "doi/url": "second"}, {"@id": 23, "doi/url": "first"}],
    }
    rows = p.project(207, data, {("growth", "+"): "P", ("growth", "-"): "N"}, False)
    assert [r["position"] for r in rows] == [[1, 0, 3], [1, 1, 0], [1, 2, None]]
    assert rows[0]["numbered_references"][0]["pointer"] == "/207/Reference/1"
    assert [r["mapped_predicate"] for r in rows] == ["P", "N", None]
    assert rows[1]["chebi_raw"] is None
    assert rows[2]["reference_ids"] == [100] and rows[2]["numbered_references"] == []


def test_witness_requires_the_exact_field_tuple_position_reference_and_item(projection):
    row = {
        "bacdive_id": 295,
        "chebi_raw": 123,
        "mapped_predicate": "P",
        "position": [1, 33, 3],
        "numbered_references": [{"id": 8, "pointer": "/207/Reference/0", "doi_url": "10.1234/w"}],
    }
    good = {"position": [1, 33, 3], "item": "/207/Reference/0", "ref": "8"}
    owner = {"matched": [good], "doi": "10.1234/w", "producer_lines": [[99, "source"]]}
    original = {
        "subject": "kgmicrobe.strain:bacdive_295",
        "predicate": "P",
        "object": "CHEBI:123",
        "eligible": True,
        "occurrence_id": "urn",
        "row_sha256": "sha",
        "publications": "doi:10.1234/w",
    }
    released = {i: dict(original) for i in range(1, 9)}
    released[5]["eligible"] = False
    released[6]["object"] = "CHEBI:124"
    released[7]["predicate"] = "N"
    owners = {i: dict(owner) for i in released}
    owners[2] = {**owner, "matched": [{**good, "position": [1, 34, 3]}]}
    owners[3] = {**owner, "matched": [{**good, "item": "/207/Reference/1"}]}
    owners[4] = {**owner, "matched": [{**good, "ref": "9"}]}
    p = projection
    p.attach(row, released, owners, {8})
    assert row["status"] == "eligible_exact_position"
    assert [(w["ordinal"], w["in_exact_779"]) for w in row["release_witnesses"]] == [
        (1, False),
        (8, True),
    ]
    p.attach(row, released, {2: owners[2]}, set())
    assert row["status"] == "eligible_tuple_without_exact_position_witness"
    assert row["release_witnesses"] == []
    p.attach(row, {5: released[5]}, owners, set())
    assert row["status"] == "physical_tuple_excluded" and row["release_witnesses"] == []
    p.attach(row, {}, owners, set())
    assert row["status"] == "mapped_tuple_absent_from_release" and row["release_witnesses"] == []
    p.attach({**row, "chebi_raw": None}, released, owners, set())
    unknown = {**row, "mapped_predicate": None}
    p.attach(unknown, released, owners, set())
    assert unknown["status"] == "no_signed_predicate_mapping" and unknown["release_witnesses"] == []


def test_condition_and_activity_mapping_cannot_assign_a_sibling_sign(projection):
    header = "ID\tassay outcome\tsynonym property and value TUPLES\n"
    negative = "METPO:2\t-\trelated 'growth'\n"
    positive = "METPO:1\t+\trelated 'growth'\n"
    assert projection.predicate_map((header + negative + positive).encode()) == {
        ("growth", "-"): "METPO:2",
        ("growth", "+"): "METPO:1",
    }
    with pytest.raises(ValueError, match="Conflicting signed mapping"):
        projection.predicate_map(
            (header + positive + positive.replace("METPO:1", "METPO:2")).encode()
        )

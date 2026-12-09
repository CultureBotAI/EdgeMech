"""Exercise exact accession resolution and reference scope, EdgeMech issue 321."""

import importlib
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("lookup_release_collection_accession_20261209")


def record(strain, accession, *, duplicate_ref=False):
    refs = [
        {"@id": "009", "doi/url": "10.1234/paper", "pubmed": "123"},
        {"@id": 6, "doi/url": "10.1234/unlinked"},
    ]
    if duplicate_ref:
        refs.append({"@id": 9, "doi/url": "10.1234/ambiguous"})
    return {
        "General": {"BacDive-ID": strain, "doi": "10.1234/data"},
        "External links": {"culture collection no.": accession, "@ref": [9, 9]},
        "Reference": refs,
    }


def resolve(audit, records, direct=()):
    writer = importlib.import_module("catalog_bacdive_dois_20261209")
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(writer.SCHEMA)
        for i, rec in enumerate(records):
            writer.insert_record(db, i, rec)
        return audit.accession_route(db, enumerate(records), {}, "KACC 123", set(direct))


def test_exact_token_and_owner_attribution(audit):
    source = record(10, "ABC 5, KACC 123 ,KACC 123")
    result = resolve(audit, [source])
    assert (result["resolution"], result["selected_record_pointer"]) == (
        "unique_exact_accession",
        "/0",
    )
    (candidate,) = result["candidate_records"]
    (field,) = candidate["matched_collection_fields"]
    assert field["token_matches"] == [
        {"token_index": 1, "character_span": [7, 15]},
        {"token_index": 2, "character_span": [17, 25]},
    ]
    assert len(candidate["record_doi_observations"]) == 3
    assert [link["reference_id_pointer"] for link in field["field_owner_references"]] == [
        "/0/External links/@ref/0",
        "/0/External links/@ref/1",
    ]
    for link in field["field_owner_references"]:
        assert (link["reference_id"], link["raw_reference_id"], link["resolution"]) == (
            "9",
            9,
            "unique_reference",
        )
        (entry,) = link["reference_candidates"]
        assert (entry["reference_pointer"], entry["reference_entry_raw_id"], entry["pmid"]) == (
            "/0/Reference/0",
            "009",
            "123",
        )
        assert [d["normalized_doi"] for d in entry["literal_reference_dois"]] == ["10.1234/paper"]


def test_unmatched_ignores_partial_fuzzy_and_unstructured_values(audit):
    other = record(10, "KACC 1230,kacc 123,KACC-123,KACC 0123")
    other["General"]["designation"] = "KACC 123"
    assert resolve(audit, [other]) == {
        "resolution": "unmatched",
        "selected_record_pointer": None,
        "candidate_records": [],
    }


@pytest.mark.parametrize(
    ("strains", "values", "direct", "state", "n"),
    [
        ([10, 11], ["KACC 123", "KACC 123"], [], "ambiguous_raw_records", 2),
        ([10, 10], ["KACC 123", "ABC 2"], [], "ambiguous_raw_records", 1),
        ([10], ["KACC 123"], [11], "conflicts_with_explicit_locator", 1),
        ([10], ["KACC 123"], [10, 11], "conflicts_with_explicit_locator", 1),
    ],
)
def test_ambiguous_and_conflicting_routes_keep_all_candidates(
    audit, strains, values, direct, state, n
):
    result = resolve(audit, [record(s, v) for s, v in zip(strains, values, strict=True)], direct)
    assert result["resolution"] == state and result["selected_record_pointer"] is None
    assert len(result["candidate_records"]) == n


def test_reference_id_collisions_remain_ambiguous(audit):
    result = resolve(audit, [record(10, "KACC 123", duplicate_ref=True)])
    link = result["candidate_records"][0]["matched_collection_fields"][0]["field_owner_references"][
        0
    ]
    assert link["resolution"] == "ambiguous_reference"
    assert [item["reference_pointer"] for item in link["reference_candidates"]] == [
        "/0/Reference/0",
        "/0/Reference/2",
    ]


def test_other_record_bibliography_cannot_supply_collection_reference(audit):
    raw = record(10, "KACC 123")
    raw["External links"]["@ref"] = 55
    link = resolve(audit, [raw])["candidate_records"][0]["matched_collection_fields"][0][
        "field_owner_references"
    ][0]
    assert link["resolution"] == "unresolved_reference" and link["reference_candidates"] == []


def test_release_endpoint_role_and_exact_encoding(audit):
    from types import SimpleNamespace

    import pyarrow as pa

    table = pa.table({"source_row": [b"other:KACC-123\tkgmicrobe.strain:KACC-123\n"]})
    reader = SimpleNamespace(
        ends=[1],
        census={"source": {"header": ["subject", "object"]}, "partitions": [{"first_row": 1}]},
        shard=lambda _: (table, bytes([1])),
    )
    assert audit.graph_endpoints(reader, 1, "KACC 123") == ("kgmicrobe.strain:KACC-123", ["object"])
    for invalid in ("kacc 123", "KACC-123", "KACC 0123", "KACC 123 extra", "KACC 1234"):
        with pytest.raises(ValueError):
            audit.graph_endpoints(reader, 1, invalid)

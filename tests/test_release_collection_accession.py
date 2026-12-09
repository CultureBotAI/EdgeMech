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
        return audit.accession_route(db, enumerate(records), {}, "KACC 123", ["subject"], direct)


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
    other = record(10, "KACC 1230,kacc 123,KACC 0123")
    other["General"]["designation"] = "KACC 123"
    assert resolve(audit, [other]) == {
        "resolution": "unmatched",
        "selected_record_pointer": None,
        "candidate_records": [],
        "producer_encoding_alternatives": [],
        "explicit_locator_overlap": [],
    }


@pytest.mark.parametrize(
    ("strains", "values", "direct", "state", "n"),
    [
        ([10, 11], ["KACC 123", "KACC 123"], [], "ambiguous_raw_records", 2),
        ([10, 10], ["KACC 123", "ABC 2"], [], "ambiguous_raw_records", 1),
        (
            [10],
            ["KACC 123"],
            [dict(release_field="subject", token_index=0, bacdive_id=11)],
            "conflicts_with_same_endpoint_locator",
            1,
        ),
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


@pytest.mark.parametrize(
    "variant", ["KACC-123", "KACC:123", '"KACC 123"', "(KACC) 123", "KACC (123)"]
)
def test_distinct_producer_collision_never_becomes_an_exact_citation(audit, variant):
    result = resolve(audit, [record(10, "KACC 123"), record(11, "ABC 4, " + variant)])
    assert result["resolution"] == "ambiguous_producer_encoding"
    assert result["selected_record_pointer"] is None
    assert [r["bacdive_id"] for r in result["candidate_records"]] == [10]
    assert result["producer_encoding_alternatives"] == [
        dict(
            record_index=1,
            bacdive_id=11,
            collection_field_pointer="/1/External links/culture collection no.",
            source_token=variant,
            token_index=1,
            character_span=[7, 7 + len(variant)],
        )
    ]
    assert resolve(audit, [record(10, variant)])["resolution"] == "producer_encoding_only"
    own = resolve(audit, [record(10, "KACC 123," + variant)])
    assert (
        own["selected_record_pointer"] == "/0" and len(own["producer_encoding_alternatives"]) == 1
    )


@pytest.mark.parametrize(
    ("role", "expected"), [("object", "opposite_endpoint"), ("publications", "publication_source")]
)
def test_explicit_overlap_is_independent_of_accession_resolution(audit, role, expected):
    loc = dict(release_field=role, token_index=0, bacdive_id=11)
    single = resolve(audit, [record(10, "KACC 123")], [loc])
    assert single["resolution"] == "unique_exact_accession"
    assert single["explicit_locator_overlap"] == [
        dict(**loc, role_relative_to_accession=expected, id_among_exact_candidates=False)
    ]
    ambiguous = resolve(audit, [record(10, "KACC 123"), record(11, "KACC 123")], [loc])
    assert ambiguous["resolution"] == "ambiguous_raw_records"
    assert ambiguous["explicit_locator_overlap"] == [
        dict(**loc, role_relative_to_accession=expected, id_among_exact_candidates=True)
    ]


@pytest.mark.parametrize(
    ("content", "error"),
    [
        ('{"scientific_review_credit":1,"scientific_review_credit":0}', "Duplicate JSON key"),
        ('{"paper_support_verified":true}', "Unexpected accession report fields"),
        ('{"accession_route":{"a":1,"a":2}}', "Duplicate JSON key"),
    ],
)
def test_replay_refuses_ambiguous_or_additional_claims_before_source_open(
    audit, tmp_path, content, error
):
    replay = importlib.import_module("verify_release_accession_pilot_20261209")
    path = tmp_path / "lookup.json"
    path.write_text(content)
    with pytest.raises(ValueError, match=error):
        replay.verify(tmp_path / "raw-does-not-exist", path)


def test_pilot_rejects_unrecognized_field_even_when_all_expected_fields_present(audit, tmp_path):
    import json

    replay = importlib.import_module("verify_release_accession_pilot_20261209")
    report = dict.fromkeys(replay.OUTER_KEYS)
    report["paper_support_verified"] = True
    path = tmp_path / "lookup.json"
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="Unexpected accession report fields"):
        replay.verify(tmp_path / "raw-does-not-exist", path)


def test_independent_pilot_detects_nonliteral_producer_inputs(audit):
    replay = importlib.import_module("verify_release_accession_pilot_20261209")
    raw = {
        "External links": [
            {"culture collection no.": "ABC 1, (KACC):16954, KACC-16954, KACC 16954"}
        ]
    }
    hits = list(replay.independently_find_tokens(4, raw))
    assert [(token, pos["token_index"]) for _, _, token, pos in hits] == [
        ("(KACC):16954", 1),
        ("KACC-16954", 2),
        ("KACC 16954", 3),
    ]

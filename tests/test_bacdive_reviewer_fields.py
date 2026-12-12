"""Regressions for the 2026-12-12 reviewer field-DOI merge, EdgeMech #321."""

import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import bacdive_reviewer_fields_20261212 as fields  # noqa: E402

PIN = "a" * 64
POINTER = "/20"
ITEM = "/20/Reference/2"
KEY = "10.1000/release"
OTHER = "10.1000/other"


@pytest.fixture
def connections():
    out, released, inverse = [sqlite3.connect(":memory:") for _ in range(3)]
    for db in (out, released, inverse):
        db.row_factory = sqlite3.Row
    out.executescript("""
        CREATE TABLE originals(ordinal PRIMARY KEY,occurrence_id,row_sha256,predicate,release_doi,census_role);
        CREATE TABLE field_citations(ordinal,doi,origin,support,source_class,source_sha256,record_pointer,
                                     evidence_json,PRIMARY KEY(ordinal,doi));""")
    released.execute("""CREATE TABLE originals(ordinal PRIMARY KEY,occurrence_id,row_sha256,predicate,doi,
                        map_status,map_source_class,map_sha256,record_pointer,candidates,later_raw_owner)""")
    inverse.executescript("""
        CREATE TABLE originals(ordinal PRIMARY KEY,occurrence_id,row_sha256,predicate,source_id,
                               record_index,source_class,release_doi);
        CREATE TABLE works(ordinal,doi,support,witnesses,PRIMARY KEY(ordinal,doi));
        CREATE TABLE sources(source_id PRIMARY KEY,path,sha256);""")
    inverse.execute("INSERT INTO sources VALUES(1, 'pinned-map.jsonl.gz', ?)", (PIN,))
    try:
        yield out, released, inverse
    finally:
        for db in (out, released, inverse):
            db.close()


def physical(n):
    return n, fields.identity(n, {"row_sha256": PIN}), PIN, "test:predicate"


def add_example(released, inverse, n=7):
    binding = {
        "matching_doi_fields": [ITEM + "/doi~1url"],
        "candidate_items": [ITEM],
        "reference_id": "22",
    }
    candidates = [
        {"position": [2], "bindings": [binding]},
        {"position": [3], "bindings": [dict(binding, matching_doi_fields=[])]},
    ]
    released.execute(
        "INSERT INTO originals VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (
            *physical(n),
            KEY,
            "matched_some_alternative_positions",
            "multiple_entry",
            PIN,
            POINTER,
            json.dumps(candidates),
            None,
        ),
    )
    inverse.execute(
        "INSERT INTO originals VALUES(?,?,?,?,?,?,?,?)",
        (*physical(n), 1, 20, "multiple_entry", KEY),
    )
    evidence = {
        "candidate_positions": [[2], [3]],
        "bindings": [
            {"item": ITEM, "doi_field": ITEM + "/doi~1url", "position": [3], "reference_id": "22"}
        ],
    }
    inverse.execute(
        "INSERT INTO works VALUES(?,?,?,?)",
        (n, OTHER, "matched_some_alternative_positions", json.dumps(evidence)),
    )
    return candidates, evidence


def test_shared_original_keeps_both_work_specific_positions(connections):
    out, released, inverse = connections
    candidates, inverse_evidence = add_example(released, inverse)
    fields.populate_fields(
        out, released, inverse, {}, {7: (*physical(7)[1:3], "authored")}, ordinal=7
    )
    (original,) = out.execute("SELECT * FROM originals")
    assert original["release_doi"] == KEY and original["census_role"] == "authored"
    rows = {r["origin"]: r for r in out.execute("SELECT * FROM field_citations")}
    assert {(r["doi"], r["support"], r["source_sha256"]) for r in rows.values()} == {
        (KEY, "some", PIN),
        (OTHER, "some", PIN),
    }
    assert json.loads(rows["release"]["evidence_json"])["candidates"] == candidates
    saved = json.loads(rows["inverse"]["evidence_json"])
    assert saved["source_path"] == "pinned-map.jsonl.gz"
    assert all(saved[k] == v for k, v in inverse_evidence.items())
    out.rollback()
    assert out.execute("SELECT count(*) FROM originals").fetchone()[0] == 0


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE sources SET sha256='different'",
        "UPDATE originals SET row_sha256='different'",
        "UPDATE originals SET record_index=21",
        "UPDATE works SET support='matched_all_alternative_positions'",
        "UPDATE works SET doi='10.1000/release'",
    ],
)
def test_rejects_conflicting_origins_or_unsupported_alternatives(connections, change):
    out, released, inverse = connections
    add_example(released, inverse)
    inverse.execute(change)
    with pytest.raises(ValueError):
        fields.populate_fields(out, released, inverse, {}, {})
    assert out.execute("SELECT count(*) FROM originals").fetchone()[0] == 0


def test_census_identity_failure_rolls_back_partial_merge(connections):
    out, released, inverse = connections
    add_example(released, inverse, 6)
    add_example(released, inverse, 7)
    out.execute("BEGIN")
    with pytest.raises(ValueError, match="Census occurrence identity"):
        fields.populate_fields(
            out, released, inverse, {}, {7: ("other urn", PIN, "historical_only")}
        )
    assert out.in_transaction
    assert out.execute("SELECT count(*) FROM field_citations").fetchone()[0] == 0


def test_flat_work_recomputes_extent_from_all_original_fields(connections):
    out, released, inverse = connections
    flat = ["/20/General/first", "/20/General/second"]
    inverse.execute(
        "INSERT INTO originals VALUES(?,?,?,?,?,?,?,?)",
        (*physical(12), 1, 20, "matching_field_with_doi", None),
    )
    witness = {
        "item": ITEM,
        "doi_field": ITEM + "/doi~1url",
        "position": flat[1],
        "reference_id": "22",
    }
    evidence = {
        "candidate_positions": flat,
        "bindings": [witness],
        "position_extent": "all_matching_fields",
    }
    inverse.execute(
        "INSERT INTO works VALUES(?,?,?,?)", (12, OTHER, "direct_field", json.dumps(evidence))
    )
    with pytest.raises(ValueError, match="support differs"):
        fields.populate_fields(out, released, inverse, {}, {})
    evidence["position_extent"] = "some_matching_fields"
    inverse.execute("UPDATE works SET witnesses=?", (json.dumps(evidence),))
    fields.populate_fields(out, released, inverse, {}, {})
    row = out.execute("SELECT support,evidence_json FROM field_citations").fetchone()
    assert (
        row["support"] == "some" and json.loads(row["evidence_json"])["candidate_positions"] == flat
    )


def test_later_raw_and_held_diagnostic_have_distinct_evidence(connections):
    out, released, inverse = connections
    owner = {
        "numbered_item_pointer": ITEM,
        "numbered_doi_pointer": ITEM + "/doi~1url",
        "numbered_reference_id": 22,
        "status": "exact_raw_item_and_immediate_numbered_doi",
        "retained_diagnostic_row_sha256": PIN,
    }
    released.execute(
        "INSERT INTO originals VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (
            *physical(50),
            KEY,
            "outside_physically_mapped_population",
            None,
            None,
            POINTER,
            "[]",
            json.dumps(owner),
        ),
    )
    n = fields.HELD
    released.execute(
        "INSERT INTO originals VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (
            *physical(n),
            KEY,
            "unresolved_source_position",
            "unresolved_finalization",
            PIN,
            POINTER,
            "[]",
            None,
        ),
    )
    diagnostic = dict(
        ordinal=n,
        occurrence_id=physical(n)[1],
        row_sha256=PIN,
        generic_field_candidates=0,
        generic_class="unresolved_finalization",
        diagnostic=dict(record_index=20, item_publication_doi=KEY),
        frozen_source=dict(
            unique_reference_item=ITEM,
            reference_doi_pointer=ITEM + "/doi~1url",
            same_literal_in_both=KEY,
        ),
    )
    with pytest.raises(ValueError, match="Held diagnostic"):
        fields.populate_fields(out, released, inverse, dict(diagnostic, row_sha256="wrong"), {})
    fields.populate_fields(out, released, inverse, diagnostic, {})
    rows = {r["support"]: r for r in out.execute("SELECT * FROM field_citations")}
    assert json.loads(rows["later_raw"]["evidence_json"])["later_raw_owner"] == owner
    assert rows["later_raw"]["source_sha256"] == fields.RAW_OWNERS[1]
    assert json.loads(rows["held"]["evidence_json"])["diagnostic"] == diagnostic

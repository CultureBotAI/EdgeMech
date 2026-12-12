"""Exercise work-table alignment and the original-scoped DOI projection."""

import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import build_bacdive_reviewer_work_index_20261212 as index  # noqa: E402

FIRST, SHARED, LAST = ("10.1000/first", "10.1000/shared", "10.1000/third")
COVERAGE_FIELDS = tuple(
    f"{role}_{route}"
    for role in ("authored", "historical_only", "reported_only")
    for route in (
        "any_saved_link",
        "numbered",
        "bibliography",
        "release_publications",
        "record_pmid_only_reference",
        "record_pmid_only_bibliography",
        "record_numbered_title",
        "release_publications_attributed_pmid",
    )
) + ("direct_field_literal", "direct_field_work")


@pytest.fixture
def db():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.executescript(index.SCHEMA)
    try:
        yield connection
    finally:
        connection.close()


def lookup(doi):
    return {
        "doi": doi,
        "literal_numbered_reference_mentions": "2",
        "literal_bibliography_mentions": "3",
        "v10_source_routes": "literal",
    }


def coverage(doi):
    return {"doi": doi, **{name: str(i) for i, name in enumerate(COVERAGE_FIELDS)}}


def test_selected_work_keeps_original_lookup_ordinal_and_all_coverage_columns(db):
    keys = [FIRST, SHARED, LAST]
    index.insert_works(db, map(lookup, keys), map(coverage, keys), selected={SHARED})
    (row,) = db.execute("SELECT * FROM works")
    assert (row["doi"], row["lookup_row"]) == (SHARED, 2)
    assert (row["numbered_mentions"], row["bibliography_mentions"], row["source_routes"]) == (
        2,
        3,
        "literal",
    )
    assert json.loads(row["coverage_json"]) == dict(zip(COVERAGE_FIELDS, range(26), strict=True))
    assert (
        row["authored_link_count"],
        row["historical_link_count"],
        row["reported_link_count"],
    ) == (0, 8, 16)


@pytest.mark.parametrize(
    "left,right",
    [
        ([FIRST, SHARED, LAST], [LAST, SHARED, FIRST]),
        ([FIRST, SHARED], [FIRST, SHARED, LAST]),
        ([FIRST, SHARED, LAST], [FIRST, SHARED]),
    ],
)
def test_both_rosters_must_align_even_outside_selected_work(db, left, right):
    with pytest.raises(ValueError):
        index.insert_works(db, map(lookup, left), map(coverage, right), selected={SHARED})


def test_missing_requested_work_rejected_when_both_input_rosters_omit_it(db):
    with pytest.raises(ValueError):
        index.insert_works(db, [lookup(FIRST)], [coverage(FIRST)], selected={FIRST, SHARED})


def test_matching_duplicate_outside_selected_work_is_rejected(db):
    keys = [FIRST, FIRST, SHARED]
    with pytest.raises(ValueError):
        index.insert_works(db, map(lookup, keys), map(coverage, keys), selected={SHARED})


def test_coverage_cannot_replace_a_required_column_with_another_name(db):
    row = coverage(FIRST)
    row["unknown_route"] = row.pop("direct_field_work")
    with pytest.raises(ValueError):
        index.insert_works(db, [lookup(FIRST)], [row])


def test_coverage_column_order_is_validated_outside_selection(db):
    changed = coverage(FIRST)
    changed["authored_numbered"] = changed.pop("authored_numbered")
    with pytest.raises(ValueError):
        index.insert_works(
            db, [lookup(FIRST), lookup(SHARED)], [changed, coverage(SHARED)], {SHARED}
        )


@pytest.mark.parametrize("swap", [False, True])
def test_native_roster_matches_exact_literal_keys_across_the_whole_work_table(db, swap):
    keys = [FIRST, SHARED, LAST]
    rows = [lookup(doi) for doi in keys]
    rows[0]["literal_numbered_reference_mentions"] = "0"
    rows[1]["literal_bibliography_mentions"] = "0"
    rows[2].update(
        literal_numbered_reference_mentions="0",
        literal_bibliography_mentions="0",
        v10_source_routes="external",
    )
    if swap:
        # Equal cardinality, but the external-only DOI displaces a native key
        # outside the selected pilot. Counts alone cannot detect this change.
        with pytest.raises(ValueError):
            index.insert_works(
                db, rows, map(coverage, keys), {SHARED}, native_roster={LAST, SHARED}
            )
    else:
        index.insert_works(db, rows, map(coverage, keys), {SHARED}, native_roster={FIRST, SHARED})
        assert [row["doi"] for row in db.execute("SELECT doi FROM works")] == [SHARED]


def test_pilot_projects_one_original_and_all_observations_for_its_work_keys(db):
    keys = [FIRST, SHARED, LAST]
    index.insert_works(db, map(lookup, keys), map(coverage, keys))
    other = index.PILOT + 1
    for ordinal, released in ((index.PILOT, FIRST), (other, LAST)):
        db.execute(
            "INSERT INTO originals VALUES(?,?,?,?,?,?)",
            (ordinal, f"urn:original:{ordinal}", "a" * 64, "example", released, None),
        )
    fields = [
        (other, LAST, "release"),
        (index.PILOT, SHARED, "inverse"),
        (other, SHARED, "inverse"),
        (index.PILOT, FIRST, "release"),
    ]
    db.executemany("INSERT INTO field_citations VALUES(?,?,?,'sole',NULL,NULL,NULL,'{}')", fields)
    holdings = [("m5", LAST, "c"), ("m5", SHARED, "b"), ("m1", SHARED, "a"), ("m5", FIRST, "d")]
    for host, doi, record in holdings:
        db.execute(
            "INSERT INTO holdings VALUES(?,?,'catalog_only','metadata',?,?,1,'now')",
            (host, doi, record, record),
        )
    for doi, pmid in ((LAST, "3"), (SHARED, "7"), (SHARED, "2")):
        db.execute("INSERT INTO external_lookup VALUES('m1',?,?,0,0,'now')", (doi, pmid))
    projected = index.pilot_projection(db)
    assert [r["ordinal"] for r in projected["original"]] == [index.PILOT]
    assert [(r["ordinal"], r["doi"], r["origin"]) for r in projected["fields"]] == [
        (index.PILOT, FIRST, "release"),
        (index.PILOT, SHARED, "inverse"),
    ]
    assert [r["doi"] for r in projected["works"]] == [FIRST, SHARED]
    assert [(r["host"], r["doi"], r["record_sha256"]) for r in projected["holdings"]] == [
        ("m1", SHARED, "a"),
        ("m5", FIRST, "d"),
        ("m5", SHARED, "b"),
    ]
    assert [(r["doi"], r["pmid"]) for r in projected["external"]] == [(SHARED, "2"), (SHARED, "7")]

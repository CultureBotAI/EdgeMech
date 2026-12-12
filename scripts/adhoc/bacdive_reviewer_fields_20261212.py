"""Merge the pinned September release and inverse DOI field evidence for EdgeMech #321.

2026-12-12. Inputs are two authenticated SQLite snapshots, the 5990711 diagnostic
and the exact census. Output goes into the caller's originals and field_citations
tables. A one-ordinal invocation follows the same projection as the full merge.
"""

import json
from heapq import merge
from itertools import groupby
from operator import itemgetter

from index_release_field_citation_evidence_20261212 import (
    DIAGNOSTICS,
    RAW_OWNERS,
    identity,
    json_text,
)
from verify_bacdive_med_completeness_20261210 import require

MAPPED = {
    "matched_unique_position": "sole",
    "matched_all_alternative_positions": "all",
    "matched_some_alternative_positions": "some",
}
FLAT = {
    "single_matching_field": "sole",
    "all_matching_fields": "all",
    "some_matching_fields": "some",
}
HELD = 5990711


def extent(total, matched):
    require(0 < matched <= total, "Missing or impossible matching position count")
    if total == 1:
        return "sole"
    return "all" if matched == total else "some"


def check_item(pointer, item, field):
    base = pointer + "/Reference"
    require(
        item == base or (item.rpartition("/")[0] == base and item.rpartition("/")[2].isdigit()),
        "Numbered reference outside the source record",
    )
    require(field == item + "/doi~1url", "DOI does not belong to its numbered item")


def released_rows(conn, diagnostic, ordinal):
    where = "" if ordinal is None else " WHERE ordinal=?"
    for row in conn.execute(
        "SELECT * FROM originals" + where + " ORDER BY ordinal",
        () if ordinal is None else (ordinal,),
    ):
        n, key, pointer = row["ordinal"], row["doi"], row["record_pointer"]
        status, source_class, pin = row["map_status"], row["map_source_class"], row["map_sha256"]
        candidates = json.loads(row["candidates"])
        evidence = {"map_status": status, "candidates": candidates}
        if n == HELD or status == "unresolved_source_position":
            details = diagnostic["diagnostic"]
            require(
                n == diagnostic["ordinal"] == HELD
                and status == "unresolved_source_position"
                and source_class == diagnostic["generic_class"] == "unresolved_finalization"
                and diagnostic["generic_field_candidates"] == 0
                and not candidates
                and row["later_raw_owner"] is None
                and diagnostic["row_sha256"] == row["row_sha256"]
                and diagnostic["occurrence_id"] == row["occurrence_id"]
                and pointer == f"/{details['record_index']}"
                and details["item_publication_doi"]
                == key
                == diagnostic["frozen_source"]["same_literal_in_both"],
                "Held diagnostic differs from the exact released occurrence",
            )
            check_item(
                pointer,
                diagnostic["frozen_source"]["unique_reference_item"],
                diagnostic["frozen_source"]["reference_doi_pointer"],
            )
            evidence["diagnostic"] = diagnostic
            support = "held"
        elif status == "outside_physically_mapped_population":
            require(
                not candidates
                and row["later_raw_owner"] is not None
                and pin is None
                and source_class is None,
                "Unexpected evidence on later raw-owner row",
            )
            owner = json.loads(row["later_raw_owner"])
            check_item(pointer, owner["numbered_item_pointer"], owner["numbered_doi_pointer"])
            require(
                owner["status"] == "exact_raw_item_and_immediate_numbered_doi"
                and owner["numbered_reference_id"] is not None,
                "Missing immediate raw owner",
            )
            evidence.update(
                later_raw_owner=owner,
                raw_owner_source=RAW_OWNERS,
                producer_diagnostic_source=DIAGNOSTICS,
            )
            support, source_class, pin = "later_raw", owner["status"], RAW_OWNERS[1]
        else:
            require(
                status in MAPPED and row["later_raw_owner"] is None, "Unknown mapped release role"
            )
            positions = set()
            matched = 0
            for candidate in candidates:
                position = tuple(candidate["position"])
                require(position not in positions, "Repeated released candidate position")
                positions.add(position)
                hit = False
                for binding in candidate["bindings"]:
                    fields = binding["matching_doi_fields"]
                    if fields:
                        require(
                            len(fields) == len(binding["candidate_items"]) == 1
                            and binding["reference_id"] is not None,
                            "Ambiguous released DOI owner",
                        )
                        check_item(pointer, binding["candidate_items"][0], fields[0])
                        hit = True
                matched += hit
            support = extent(len(positions), matched)
            require(
                MAPPED[status] == support, "Released map support differs from candidate evidence"
            )
        require(source_class and pin and pointer, "Missing released source provenance")
        physical = (n, row["occurrence_id"], row["row_sha256"], row["predicate"], key)
        yield (
            n,
            physical,
            (n, key, "release", support, source_class, pin, pointer, json_text(evidence)),
        )


def inverse_rows(conn, ordinal):
    where = "" if ordinal is None else " WHERE o.ordinal=?"
    sql = (
        "SELECT o.*, s.path,s.sha256, w.doi,w.support,w.witnesses FROM originals o "
        "LEFT JOIN sources s USING(source_id) LEFT JOIN works w USING(ordinal)"
        + where
        + " ORDER BY o.ordinal,w.doi"
    )
    for row in conn.execute(sql, () if ordinal is None else (ordinal,)):
        n, key = row["ordinal"], row["doi"]
        pointer, status = f"/{row['record_index']}", row["support"]
        require(
            key
            and key == key.lower()
            and key != row["release_doi"]
            and n != HELD
            and row["source_class"]
            and row["path"]
            and row["sha256"],
            "Unbound inverse work",
        )
        data = json.loads(row["witnesses"])
        positions = data["candidate_positions"]
        flat = status == "direct_field"
        coordinates = set(positions) if flat else {tuple(p) for p in positions}
        require(len(coordinates) == len(positions), "Duplicate inverse candidate position")
        covered = set()
        for binding in data["bindings"]:
            check_item(pointer, binding["item"], binding["doi_field"])
            require(binding["reference_id"] is not None, "Inverse DOI lacks a reference ID")
            position = binding["position"] if flat else tuple(binding["position"])
            require(position in coordinates, "Inverse DOI position outside its candidates")
            covered.add(position)
        actual = extent(len(coordinates), len(covered))
        expected = FLAT.get(data.get("position_extent")) if flat else MAPPED.get(status)
        require(expected == actual, "Inverse source support differs from candidate evidence")
        evidence = dict(data, source_path=row["path"], source_support=status)
        physical = (
            n,
            row["occurrence_id"],
            row["row_sha256"],
            row["predicate"],
            row["release_doi"],
        )
        yield (
            n,
            physical,
            (
                n,
                key,
                "inverse",
                actual,
                row["source_class"],
                row["sha256"],
                pointer,
                json_text(evidence),
            ),
        )


def populate_fields(db, released, inverse, diagnostic, census, ordinal=None):
    """Verify and write original/work evidence without committing the caller's transaction."""
    require(ordinal is None or (type(ordinal) is int and ordinal > 0), "Invalid selected ordinal")
    rows = merge(
        released_rows(released, diagnostic, ordinal),
        inverse_rows(inverse, ordinal),
        key=itemgetter(0),
    )
    began = not db.in_transaction
    if began:
        db.execute("BEGIN")
    db.execute("SAVEPOINT reviewer_fields")
    try:
        found = False
        for n, group in groupby(rows, key=itemgetter(0)):
            entries = list(group)
            _, physical, first = entries[0]
            _, urn, row_hash, _, released_doi = physical
            require(urn == identity(n, {"row_sha256": row_hash}), "Invalid physical occurrence ID")
            require(
                (first[2] == "release") == (released_doi is not None),
                "Missing release-index original for a published DOI",
            )
            require(
                len({entry[2][1] for entry in entries}) == len(entries), "Repeated ordinal/DOI pair"
            )
            citations = []
            for _, other, citation in entries:
                require(
                    other == physical and citation[4:7] == first[4:7],
                    "Conflicting physical row, source class, map or record pointer",
                )
                citations.append(citation)
            role = None
            if n in census:
                saved_urn, saved_hash, role = census[n]
                require(
                    (saved_urn, saved_hash) == (urn, row_hash), "Census occurrence identity differs"
                )
            db.execute("INSERT INTO originals VALUES(?,?,?,?,?,?)", (*physical, role))
            db.executemany("INSERT INTO field_citations VALUES(?,?,?,?,?,?,?,?)", citations)
            found = True
        require(ordinal is None or found, "Selected ordinal absent from both field indexes")
    except BaseException:
        db.execute("ROLLBACK TO reviewer_fields")
        db.execute("RELEASE reviewer_fields")
        if began:
            db.rollback()
        raise
    db.execute("RELEASE reviewer_fields")

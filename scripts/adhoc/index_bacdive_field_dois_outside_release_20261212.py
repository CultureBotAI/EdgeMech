"""Index field citations whose work DOI is absent from an original's release cell.

EdgeMech #321, 2026-12-12. Input: frozen September released DOI roster, native
DOI catalogue, and pinned field maps. Output: private per-original, per-work
SQLite evidence and an accounting receipt. Run both supported source controls
before the population. No article reading or scientific assessment is counted.
"""

import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from functools import lru_cache
from pathlib import Path

from bacdive_direct_field_population_20261211 import encode, protected
from bacdive_field_work_sources_20261212 import EXTRA_MAPS, FOUR_SOURCE, flat_bindings
from bacdive_private_report_20261210 import publish
from bacdive_seven_family_key_union_20261211 import candidates, lines
from compare_release_doi_field_candidates_20261211 import physical_roster, sources
from index_release_field_citation_evidence_20261212 import (
    FULL_ROSTER,
    identity,
    json_text,
    map_evidence,
)
from lookup_release_bacdive_citations_20261209 import CATALOG
from verify_bacdive_med_completeness_20261210 import checked_file, digest, require

RELEASE_ROWS = 17637435
CONTROLS = {
    "mapped": (
        7120307,
        "METPO:2000302",
        [3, 0, 2],
        "/20/Reference/2",
        "22963",
        "10.1099/ijs.0.64412-0",
    ),
    "flat": (
        4391464,
        "biolink:close_match",
        "/63545/External links/culture collection no.",
        "/63545/Reference/1",
        "43307",
        "10.1099/ijsem.0.001930",
    ),
}
SCHEMA = """
CREATE TABLE sources (source_id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, sha256 TEXT NOT NULL);
CREATE TABLE originals (ordinal INTEGER PRIMARY KEY, occurrence_id TEXT NOT NULL, row_sha256 TEXT NOT NULL,
    predicate TEXT NOT NULL, source_id INTEGER NOT NULL REFERENCES sources, record_index INTEGER NOT NULL,
    source_class TEXT NOT NULL, release_doi TEXT);
CREATE TABLE works (ordinal INTEGER NOT NULL REFERENCES originals, doi TEXT NOT NULL,
    support TEXT NOT NULL, witnesses TEXT NOT NULL, PRIMARY KEY (ordinal, doi)) WITHOUT ROWID;
CREATE INDEX by_work ON works(doi, ordinal);
"""


def catalogue_reader(db):
    @lru_cache(maxsize=256)
    def fields(index):
        out = defaultdict(set)
        for item, key, ref, field in db.execute(
            "SELECT reference_pointer,normalized_doi,reference_id,pointer FROM doi_occurrences "
            "WHERE record_index=? AND role='reference_doi'",
            (index,),
        ):
            out[item, key].add((ref, field))
        return out

    return fields


def native_witness(native, key, owner, coordinate, expected_ref=None):
    fields = native.get((owner, key), ())
    require(len(fields) == 1, f"Expected one typed native citation field at {owner} for {key}")
    ((ref, field),) = fields
    require(
        ref is not None and field == owner + "/doi~1url" and expected_ref in (None, ref),
        f"Wrong numbered citation at {owner}",
    )
    return dict(position=coordinate, reference_id=ref, item=owner, doi_field=field)


def mapped_works(row, record, released, fields):
    _, _, possible = candidates(row)
    for key in sorted(possible - {released}):
        status, positions = map_evidence(record, row, key)
        require(
            status
            in {
                "matched_unique_position",
                "matched_all_alternative_positions",
                "matched_some_alternative_positions",
            },
            "Unexpected source-position class",
        )
        native = fields(record["record_index"])
        witnesses = []
        for candidate in positions:
            for binding in candidate["bindings"]:
                if binding["matching_doi_fields"]:
                    (owner,) = binding["candidate_items"]
                    require(binding["reference_id"] is not None, "Missing mapped reference ID")
                    witness = native_witness(
                        native, key, owner, candidate["position"], binding["reference_id"]
                    )
                    require(
                        binding["matching_doi_fields"] == [witness["doi_field"]],
                        "Map differs from catalogue",
                    )
                    witnesses.append(witness)
        require(witnesses, "No native witness for the possible work")
        yield (
            key,
            status,
            dict(candidate_positions=[p["position"] for p in positions], bindings=witnesses),
        )


def flattened_works(row, released, fields):
    by_key = defaultdict(list)
    for key, position, owner in flat_bindings(row):
        if key != released:
            index = int(owner.split("/")[1])
            require(position.split("/")[1] == str(index), "Field and numbered item cross records")
            by_key[key].append(native_witness(fields(index), key, owner, position))
    for key, bindings in sorted(by_key.items()):
        positions = row["field_pointers"]
        covered = {binding["position"] for binding in bindings}
        if len(positions) == 1:
            extent = "single_matching_field"
        elif covered == set(positions):
            extent = "all_matching_fields"
        else:
            extent = "some_matching_fields"
        yield (
            key,
            "direct_field",
            dict(candidate_positions=positions, position_extent=extent, bindings=bindings),
        )


def control(db, mode):
    n, predicate, position, item, ref, key = CONTROLS[mode]
    record = db.execute(
        "SELECT predicate,release_doi FROM originals WHERE ordinal=?", (n,)
    ).fetchone()
    require(record == (predicate, None), f"Different {mode} control publication or predicate")
    links = db.execute(
        "SELECT doi,support,witnesses FROM works WHERE ordinal=? ORDER BY doi", (n,)
    ).fetchall()
    require(
        len(links) == 1
        and links[0][0] == key
        and links[0][1] == ("direct_field" if mode == "flat" else "matched_unique_position"),
        f"Missing work on {mode} control",
    )
    evidence = json.loads(links[0][2])
    require(
        evidence["bindings"]
        == [dict(position=position, reference_id=ref, item=item, doi_field=item + "/doi~1url")],
        f"Different {mode} control bibliographic locator",
    )
    return dict(ordinal=n, doi=key, support=links[0][1], evidence=evidence)


def build(root, mode):
    target = CONTROLS[mode][0] if mode in CONTROLS else None
    roster, _, _ = physical_roster(root, FULL_ROSTER, False)
    maps = {**sources(root), **EXTRA_MAPS}
    require(len(maps) == 51, "Unexpected number of source-position maps")
    selected = list(maps.items()) + [(None, FOUR_SOURCE)]
    if target is not None:
        selected = (
            [(None, FOUR_SOURCE)]
            if mode == "flat"
            else [(CONTROLS[mode][1], maps[CONTROLS[mode][1]])]
        )
    seen = bytearray(RELEASE_ROWS + 1)
    counts = Counter()
    with (
        closing(sqlite3.connect(":memory:")) as native,
        closing(sqlite3.connect(":memory:")) as out,
    ):
        native.deserialize(checked_file(root / "doi-full.sqlite", CATALOG))
        fields = catalogue_reader(native)
        record_ids = dict(native.execute("SELECT record_index,bacdive_id FROM records"))
        out.execute("PRAGMA foreign_keys=ON")
        out.executescript(SCHEMA)
        for source_id, (predicate, source) in enumerate(selected, 1):
            out.execute("INSERT INTO sources VALUES(?,?,?)", (source_id, *source))
            for record in lines(root, source):
                for row in [record] if predicate is None else record["originals"]:
                    n = row["ordinal"]
                    if target is not None and n != target:
                        continue
                    require(
                        type(n) is int and 1 <= n <= RELEASE_ROWS and not seen[n],
                        f"Out-of-scope ordinal or duplicate {n}",
                    )
                    seen[n] = 1
                    counts["originals_screened"] += 1
                    pred = predicate or row["predicate"]
                    released = roster.get(n)
                    if released:
                        require(
                            (released["row_sha256"], released["predicate"])
                            == (row["row_sha256"], pred),
                            f"Physical release roster mismatch on {n}",
                        )
                    key = released["doi"] if released else None
                    if predicate is None:
                        links = list(flattened_works(row, key, fields))
                    else:
                        links = list(mapped_works(row, record, key, fields))
                    if not links:
                        continue
                    require(
                        row["occurrence_id"] == identity(n, row),
                        f"Occurrence identity mismatch on {n}",
                    )
                    index = int(links[0][2]["bindings"][0]["item"].split("/")[1])
                    if predicate is None:
                        require(
                            row["record_identity"] == "unique_record"
                            and record_ids.get(index) == row["bacdive_id"],
                            f"Numbered item belongs to a different native record at {n}",
                        )
                    require(
                        all(
                            w["item"].startswith(f"/{index}/")
                            for _, _, e in links
                            for w in e["bindings"]
                        ),
                        f"Source records differ on {n}",
                    )
                    source_class = row["field_status"] if predicate is None else row["source_class"]
                    out.execute(
                        "INSERT INTO originals VALUES(?,?,?,?,?,?,?,?)",
                        (
                            n,
                            row["occurrence_id"],
                            row["row_sha256"],
                            pred,
                            source_id,
                            index,
                            source_class,
                            key,
                        ),
                    )
                    out.executemany(
                        "INSERT INTO works VALUES(?,?,?,?)",
                        (
                            (n, doi, status, json_text(witnesses))
                            for doi, status, witnesses in links
                        ),
                    )
                    counts["with_another_release_doi" if key else "without_a_release_doi"] += 1
        controls = {name: control(out, name) for name in (CONTROLS if target is None else [mode])}
        require(
            target is None or counts["originals_screened"] == 1, "Control input cardinality differs"
        )
        (counts["originals_indexed"],) = out.execute("SELECT count(*) FROM originals").fetchone()
        counts["work_pairs"], counts["distinct_dois"] = out.execute(
            "SELECT count(*),count(DISTINCT doi) FROM works"
        ).fetchone()
        require(
            counts["originals_indexed"]
            == counts["without_a_release_doi"] + counts["with_another_release_doi"]
            and out.execute("PRAGMA foreign_key_check").fetchone() is None,
            "Index membership differs",
        )
        support = dict(out.execute("SELECT support,count(*) FROM works GROUP BY support"))
        direct_extent = dict(
            out.execute(
                "SELECT json_extract(witnesses,'$.position_extent') AS extent,count(*) "
                "FROM works WHERE support='direct_field' GROUP BY extent"
            )
        )
        out.commit()
        image = out.serialize()
    return image, dict(
        scope="field DOI differs from every literal DOI in the same physical release cell",
        mode=mode,
        release_roster_manifest_sha256=FULL_ROSTER,
        native_catalogue_sha256=CATALOG,
        sources={path: pin for _, (path, pin) in selected},
        controls=controls,
        counts=counts,
        work_pairs_by_support=support,
        direct_field_pairs_by_position_extent=direct_extent,
        index_sha256=digest(image),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=[*CONTROLS, "full"])
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    if args.mode == "full":
        for name in CONTROLS:
            saved = protected(args.out / (name + ".json"))
            previous = protected(args.out / (name + ".sqlite"))
            pilot, summary = build(args.root, name)
            require(
                saved == encode(summary) and previous == pilot, f"Changed {name} source control"
            )
    image, summary = build(args.root, args.mode)
    publish(args.out / (args.mode + ".sqlite"), image, allow_identical=True)
    publish(args.out / (args.mode + ".json"), encode(summary), allow_identical=True)


if __name__ == "__main__":
    main()

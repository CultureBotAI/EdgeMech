"""Reopen the five literal Rhea endpoint differences on a selected September participant side.

Join each original to producer and database replacement evidence, source/target sides
and exact native RDF witnesses. Write a private canary or five-row supplement, 2026-12-10.
"""

import argparse
import csv
import hashlib
import io
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from collections import Counter
from contextlib import closing, contextmanager
from pathlib import Path

import audit_rhea_release_inputs_20261210 as audit
from verify_native_local_assessment_delta_20261210 import publish

core = audit.core
FULL = "a5614e7efafc83d8c8506b2865ac2e253fff3029a1f98cfdc0ad354f6da35f9f"
PARENT_DIGESTS = {
    "input": FULL,
    "output": "b97ab706ede95512952683685f840c51a9852a47be324d065dc74c55aafa1b05",
}
RESOLUTIONS = "f7d0f815484d71a8435425fb63e75a0337aa0a28ff76a42e87246c4fede306de"
CHEBI = "081d065c12487e567fac48ab8c5ee87cc533b2ac89e22f47c119be4ee37ff0b7"


def replacement_evidence(data, side=audit.INPUT):
    result = {}
    reader = csv.DictReader(io.StringIO(data.decode()), delimiter="\t")
    for row in reader:
        edge = json.loads(row["original_edge_json"])
        if edge["predicate"] != side.predicate:
            continue
        key = edge["subject"], row["canonical_id"]
        core.require(key not in result and row["disposition"] == "retired_id_replaced" and
                     row["authority"] == "chebi.db" and row["authority_sha256"] == CHEBI and
                     edge["object"] == row["original_id"] and edge["primary_knowledge_source"] == audit.EDGE_SOURCE
                     and edge["relation"] == "RO:" + side.relation_id, "Replacement evidence disagrees")
        result[key] = (row["original_id"], reader.line_num)
    return result


def direct_authority(connection, old, current):
    matches = connection.execute("select object from statements where subject=? and predicate='IAO:0100001'",
                                 (old,)).fetchall()
    deprecated = connection.execute("select value from statements where subject=? and predicate='owl:deprecated'",
                                    (old,)).fetchall()
    core.require(set(matches) == {(current,)} and set(deprecated) == {("true",)},
                 "Retirement lacks a unique agreeing successor")


@contextmanager
def checked_database(source, directory, expected):
    """Keep the database used by SQLite independent of changes to the source path."""
    with tempfile.TemporaryDirectory(prefix=".rhea-check-", dir=directory) as private:
        snapshot = Path(private) / "authority.sqlite"
        if sys.platform == "darwin":
            subprocess.run(["/bin/cp", "-c", str(source.resolve(strict=True)), str(snapshot)], check=True)
        else:
            shutil.copyfile(source, snapshot)
        snapshot.chmod(0o400)
        with snapshot.open("rb") as stream:
            core.require(hashlib.file_digest(stream, "sha256").hexdigest() == expected, "ChEBI snapshot changed")
        uri = snapshot.as_uri() + "?mode=ro&immutable=1"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            yield db


def released_originals(path, wanted):
    digest = hashlib.sha256()
    found = {}
    with path.open("rb") as stream:
        header = next(stream)
        digest.update(header)
        fields = header.decode().rstrip("\r\n").split("\t")
        for n, line in enumerate(stream, 1):
            digest.update(line)
            if n in wanted:
                cells = dict(zip(fields, line.decode().rstrip("\r\n").split("\t"), strict=True))
                found[n] = (core.sha(line), cells)
    core.require(digest.hexdigest() == core.MEMBER_SHA and set(found) == wanted, "Physical source changed")
    return found


def product(rows, phase, side=audit.INPUT, parent_digest=FULL):
    return {"format": f"edgemech-rhea-native-{side.name}-endpoint-replacement/v1", "phase": phase, "rows": rows,
            "summary": dict(Counter(r["route"] for r in rows)), "scientific_review_credit": 0,
            "authorities": {"parent_full": parent_digest, "retirements": RESOLUTIONS, "chebi": CHEBI, "caches": audit.PINS,
                            "rdf": audit.RDF_SHA, "edge_member": core.MEMBER_SHA, "producer": audit.PRODUCER_SHA}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--side", choices=audit.SIDES, default="input")
    for name in ("full", "release", "producer-edges", "resolutions", "chebi", "cache", "kg-python", "kg-source", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--one", action="store_true")
    group.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    side = audit.SIDES[args.side]
    parent_digest = PARENT_DIGESTS[side.name]
    full = json.loads(core.pinned(args.full, parent_digest))
    core.require(full["format"] == f"edgemech-rhea-{side.name}-chemistry/v1", "Wrong participant side")
    missing = [r for r in full["rows"] if r["rdf"] is None]
    resolutions = replacement_evidence(core.pinned(args.resolutions, RESOLUTIONS), side)
    core.require(len(missing) == 5 and {(r["subject"], r["object"]) for r in missing} == resolutions.keys(),
                 "Native exceptions and named replacements differ")
    selected = missing[:1] if args.one else missing
    physical = released_originals(args.release / core.MEMBER, {r["ordinal"] for r in selected})
    producer_bytes = core.pinned(args.producer_edges, audit.PRODUCER_SHA)
    reader = csv.DictReader(io.StringIO(producer_bytes.decode()), delimiter="\t", quoting=csv.QUOTE_NONE)
    selected_lines = {n for r in selected for n, _ in r["producer_rows"]}
    producer = {n: cells for n, cells in enumerate(reader, 2) if n in selected_lines}
    first_key = selected[0]["subject"], resolutions[(selected[0]["subject"], selected[0]["object"])][0]
    native, _ = audit.rdf_report(args, first_key if args.one else None, side)
    wanted = {(r["subject"], resolutions[(r["subject"], r["object"])][0]) for r in selected}
    cached, directions = audit.reference_cache(args.cache, "142", wanted, side)
    earlier, earlier_directions = audit.reference_cache(args.cache, "141", wanted, side)
    rows = []
    with checked_database(args.chebi, args.out.absolute().parent, CHEBI) as db:
        for r in selected:
            subject, current = r["subject"], r["object"]
            old, audit_line = resolutions[(subject, current)]
            direct_authority(db, old, current)
            sha, cells = physical[r["ordinal"]]
            core.require(sha == r["row_sha256"], "Ordinal changed")
            fields = ("subject", "predicate", "object", "original_object", "relation", "primary_knowledge_source")
            for item in [cells, *(producer[n] for n, _ in r["producer_rows"])]:
                core.require(tuple(item[f] for f in fields) == (
                    subject, side.predicate, current, old, "RO:" + side.relation_id, audit.EDGE_SOURCE),
                    "Released or producer original field disagrees")
            key = subject, old
            master, direction, paths = native[key]
            core.require(cached[key] and directions[subject][:2] == [master, direction], "Native membership differs")
            rows.append({"ordinal": r["ordinal"], "occurrence_id": r["occurrence_id"], "row_sha256": sha,
                         "subject": subject, "released_object": current, "original_object": old,
                         "resolution_line": audit_line, "producer_rows": r["producer_rows"], "native": native[key],
                         "cached_relation_lines": cached[key], "direction_row": directions[subject],
                         "v141_original_relation_lines": earlier.get(key, []), "v141_direction": earlier_directions.get(subject),
                         "route": "+".join(sorted({p[0] for p in paths}))})
    report = product(rows, "one" if args.one else "full", side, parent_digest)
    if not args.one:
        report["pilot_sha256"] = audit.same_pilot(args.verified_pilot, product(rows[:1], "one", side, parent_digest))
    print(publish(args.release.resolve(), args.out.absolute(), report))


if __name__ == "__main__":
    main()

"""Trace September Rhea activity cross-references to historical sources and two RDF snapshots.

Join full physical rows, retaining duplicate producer lines and pre-normalization targets.
Write a private one-original report before the full cohort, 2026-12-10.
"""

import argparse
import csv
import hashlib
import io
import json
import os
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

import audit_rhea_release_inputs_20261210 as audit
from kg_microbe_curation.identity import occurrence_id
from rhea_native_xref_witnesses_20261210 import DIRECTIONS, RDF
from verify_native_local_assessment_delta_20261210 import publish

core = audit.core
PILOT = 14374707
PILOT_SHA = "34d1fab8ee9d7a88d196a5dd0c35b0c8a0523e652308d2758023e43d387cc41c"
PREDICATE = "biolink:close_match"
RELATION = "oboInOwl:hasDbXref"
EC = "2b449ac148ab155880fd0c751ba5a76b0448f05e42a5079e1877392304a7055a"
GO = "1a4b90336c6ba0e96bff8bb363544693e0dff51335b15a04fc684817aa3b3158"
TERMS = "273305bef30cd5df9667b850325a11dc84485ec5c86c5f9ab0f8fe57a9c34aed"
GO_RES = "338d57c6250634ca2688f8e8d32b3b6dddc9ee0bb665216c562866e4bd90df74"
GO_DB = "a3903d4ce168ac79b877891a595fc4ca1dda122e45d969e7b2948126090aa07a"
LEGACY = "5a6dfdb69e9657ae98e1fe3c5de30961e6b6a20bf2285a1fec81825005eaa5fa"
FINAL = "755e0b9824d04b3da78cbc945373b0f3886b98c6c203d68d8d59f27f5890729d"
ATTEMPT = {
    "raw-before.json": "750a2be31b966f79c77d979022526745d7cb84fccbcbc9653101ae4434263b9a",
    "raw-after.json": "d484a5102e060ea459634d253225188d1034e8735e180825c7799ed3fa8fddd6",
    "run-receipt.json": "d9425ee4838156fbfcc43e53c446c0ce77fc6e64ef022a98ded6c0f7f6849c13",
    "transform.log": "64c3e4c6a49ac1b5244b8e22a5a238adf812e961d03f5eb6c05f98b67ff4bd96",
}


def historical_run(directory):
    for name in ("raw-before.json", "raw-after.json"):
        entries = json.loads(core.pinned(directory / name, ATTEMPT[name]))["scientific"]
        for table_name, size, digest in (("rhea2ec.tsv", 193992, EC), ("rhea2go.tsv", 180913, GO)):
            entry = entries[table_name]
            core.require(
                entry["sha256"] == digest
                and entry["bytes"] == size
                and Path(entry["resolved"]).name == table_name,
                "Protected input differs",
            )
    receipt = json.loads(core.pinned(directory / "run-receipt.json", ATTEMPT["run-receipt.json"]))
    (command,) = (c for c in receipt["commands"] if c["argv"][1:4] == ["run", "kg", "transform"])
    core.require(
        command["exit_code"] == 0
        and command["log"]["sha256"] == ATTEMPT["transform.log"]
        and receipt["actual_producer_receipts"]["rhea_mappings"]["source_finalization.json"][
            "sha256"
        ]
        == FINAL,
        "Historical transform receipt differs",
    )
    lines = core.pinned(directory / "transform.log", ATTEMPT["transform.log"]).split(b"\n")
    core.require(
        b"rhea_mappings: starting" in lines[1477]
        and b"data/raw/rhea2go.tsv" in lines[1479]
        and b"rhea_mappings: done" in lines[1480]
        and b"edges.tsv: 227,297 rows" in lines[1480],
        "Historical Rhea log differs",
    )


def fields(line, header):
    return dict(zip(header, line.decode().rstrip("\r\n").split("\t"), strict=True))


def identity(cells):
    """Project both different physical layouts onto their populated, named KGX fields."""
    return tuple(sorted((name, value) for name, value in cells.items() if value))


def release(directory, one):
    expected = json.loads(core.pinned(directory / "manifest.json", core.MANIFEST))["members"][
        core.MEMBER
    ]
    digest = hashlib.sha256()
    rows, buckets = [], Counter()
    with (directory / core.MEMBER).open("rb") as stream:
        raw = next(stream)
        digest.update(raw)
        header = raw.decode().rstrip().split("\t")
        for n, line in enumerate(stream, 1):
            digest.update(line)
            if b"\tinfores:rhea\t" not in line:
                continue
            cells = fields(line, header)
            if cells["primary_knowledge_source"] != audit.EDGE_SOURCE:
                continue
            buckets[cells["predicate"]] += 1
            if cells["predicate"] == PREDICATE and (not one or n == PILOT):
                core.require(
                    cells["relation"] == RELATION, "Released cross-reference relation differs"
                )
                rows.append((n, core.sha(line), cells))
    core.require(
        n == expected["rows"] and digest.hexdigest() == core.MEMBER_SHA, "Physical release changed"
    )
    core.require(
        buckets == {PREDICATE: 15693, audit.INPUT.predicate: 90372, audit.OUTPUT.predicate: 90372},
        "Physical Rhea cohort differs",
    )
    core.require(
        [row[1] for row in rows if row[0] == PILOT] == [PILOT_SHA], "Pilot occurrence changed"
    )
    return rows, buckets


def producer(folder):
    final = json.loads(core.pinned(folder / "source_finalization.json", FINAL))
    core.require(
        final["members"]["edges.tsv"]["sha256"] == audit.PRODUCER_SHA
        and final["audit_members"]["go_reference_resolution.tsv"]["sha256"] == GO_RES,
        "Finalization does not enroll these members",
    )
    stream = io.BytesIO(core.pinned(folder / "edges.tsv", audit.PRODUCER_SHA))
    header = next(stream).decode().rstrip().split("\t")
    matches = defaultdict(list)
    for n, line in enumerate(stream, 2):
        cells = fields(line, header)
        if (
            cells["predicate"] == PREDICATE
            and cells["primary_knowledge_source"] == audit.EDGE_SOURCE
        ):
            matches[identity(cells)].append([n, core.sha(line)])
    return matches


def table(path, digest):
    reader = csv.DictReader(io.StringIO(core.pinned(path, digest).decode()), delimiter="\t")
    for line, row in enumerate(reader, 2):
        core.require(reader.line_num == line, "Source row spans multiple physical lines")
        yield row


def source_tables(args):
    tables, terms, replacements, legacy = defaultdict(list), defaultdict(list), {}, {}
    for ns, digest in (("ec", EC), ("go", GO)):
        name = f"rhea2{ns}.tsv"
        for n, row in enumerate(table(args.raw / name, digest), 2):
            obj = "EC:" + row["ID"] if ns == "ec" else row["ID"]
            tables["RHEA:" + row["RHEA_ID"], obj].append(
                [name, n, row["DIRECTION"], row["MASTER_ID"]]
            )
    for n, row in enumerate(table(args.terms, TERMS), 2):
        if row["object_id"].startswith(("EC:", "GO:")):
            terms[row["subject_id"], row["object_id"]].append([n, row["predicate_id"]])
    for n, row in enumerate(table(args.producer / "go_reference_resolution.tsv", GO_RES), 2):
        if row["source_file"] != "edges.tsv" or row["disposition"] != "exact_replacement":
            continue
        edge = json.loads(row["original_record_json"])
        if edge["predicate"] == PREDICATE and edge["primary_knowledge_source"] == audit.EDGE_SOURCE:
            key = edge["subject"], row["original_id"], row["canonical_id"]
            core.require(
                key not in replacements
                and edge["object"] == key[1]
                and edge["relation"] == RELATION
                and row["authority_sha256"] == GO_DB
                and json.loads(row["replacement_chain"]) == list(key[1:]),
                "GO replacement does not bind the claimed edge",
            )
            replacements[key] = n
    for n, row in enumerate(table(args.legacy, LEGACY), 2):
        key = row["subject"], row["original_object"], row["legacy_normalized_object"]
        core.require(
            key not in legacy
            and row["historical_rdf_sha256"] == RDF["141"]
            and row["selected_rdf_sha256"] == RDF["142"],
            "Legacy disposition enrollment differs",
        )
        legacy[key] = [n, row["disposition"], row["reason"]]
    return tables, terms, replacements, legacy


def native(args, subject):
    helper = Path(__file__).with_name("rhea_native_xref_witnesses_20261210.py")
    cmd = [str(args.kg_python), str(helper), "--cache", str(args.cache)]
    if subject is not None:
        cmd += ["--subject", subject]
    env = os.environ | {"PYTHONPATH": str(args.kg_source.resolve(strict=True))}
    data = json.loads(subprocess.run(cmd, stdout=subprocess.PIPE, check=True, env=env).stdout)
    result = {}
    for v in RDF:
        part = data[v]
        core.require(
            part["rdf"] == RDF[v]
            and part["directions"] == DIRECTIONS[v]
            and part["modules"] == {k: audit.KG_MODULES[k] for k in ("native_graph", "native_rdf")},
            "Native data or reader changed",
        )
        rows = {(s, o): witness for s, o, *witness in part["rows"]}
        core.require(len(rows) == len(part["rows"]), "Repeated normalized native cross-reference")
        result[v] = rows
    return result


def describe(item, producer_rows, sources, snapshots):
    ordinal, digest, cells = item
    subject, obj = cells["subject"], cells["object"]
    old = cells["original_object"] or obj
    raw_key, released_key = (subject, old), (subject, obj)
    tables, terms, replacements, legacy = sources
    rows = producer_rows.get(identity(cells), [])
    core.require(rows, "Released populated fields lack an exact producer row")
    old_key = subject, old, obj
    retirement = replacements.get(old_key)
    if old != obj:
        (context,) = json.loads(cells["go_reference_context"])
        core.require(
            retirement
            and context["original_id"] == old
            and context["canonical_id"] == obj
            and context["authority_sha256"] == GO_DB,
            "Unbound GO normalization",
        )
    native_rows = {
        v: {"released": snapshot.get(released_key), "original": snapshot.get(raw_key)}
        for v, snapshot in snapshots.items()
    }
    return {
        "ordinal": ordinal,
        "row_sha256": digest,
        "occurrence_id": occurrence_id(
            manifest_sha256=core.MANIFEST,
            member=core.MEMBER,
            member_sha256=core.MEMBER_SHA,
            row_number=ordinal,
            row_sha256=digest,
        ),
        "subject": subject,
        "object": obj,
        "original_object": cells["original_object"],
        "producer_rows": rows,
        "raw_mapping_rows": tables.get(raw_key, []),
        "pyobo_rows": terms.get(raw_key, []),
        "native": native_rows,
        "go_resolution_line": retirement,
        "legacy_disposition": legacy.get(old_key),
    }


def summarize(rows):
    counts = {
        k: Counter()
        for k in (
            "namespace",
            "row_sources",
            "producer_multiplicity",
            "literal_pair_v142",
            "original_pair_v141",
            "original_pair_v142",
            "normalization",
            "legacy_disposition",
        )
    }
    for row in rows:
        counts["namespace"][row["object"].split(":", 1)[0]] += 1
        counts["producer_multiplicity"][str(len(row["producer_rows"]))] += 1
        counts["row_sources"][
            "+".join(k for k in ("raw_mapping_rows", "pyobo_rows") if row[k]) or "neither"
        ] += 1
        counts["literal_pair_v142"][str(bool(row["native"]["142"]["released"]))] += 1
        for v in RDF:
            counts["original_pair_v" + v][str(bool(row["native"][v]["original"]))] += 1
        counts["normalization"]["replaced" if row["original_object"] else "literal"] += 1
        counts["legacy_disposition"]["enrolled" if row["legacy_disposition"] else "none"] += 1
    return counts


def report(rows, buckets, one):
    return {
        "phase": "one" if one else "full",
        "format": "edgemech-rhea-release-xrefs/v1",
        "all_rhea_predicates": buckets,
        "selected": len(rows),
        "distinct_released_pairs": len({(r["subject"], r["object"]) for r in rows}),
        "sources": {
            "release": core.MANIFEST,
            "edge_member": core.MEMBER_SHA,
            "producer": audit.PRODUCER_SHA,
            "finalizer": FINAL,
            "rhea2ec": EC,
            "rhea2go": GO,
            "all_terms": TERMS,
            "native_rdf": RDF,
            "directions": DIRECTIONS,
            "go_resolution": GO_RES,
            "go_authority": GO_DB,
            "legacy_dispositions": LEGACY,
            "historical_run": ATTEMPT,
        },
        "summary": summarize(rows),
        "rows": rows,
        "individual_assessments_added": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "release",
        "raw",
        "producer",
        "terms",
        "legacy",
        "cache",
        "kg-python",
        "kg-source",
        "attempt",
        "out",
    ):
        parser.add_argument("--" + name, type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--one", action="store_true")
    group.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    historical_run(args.attempt)
    selected, buckets = release(args.release, args.one)
    producer_rows, sources = producer(args.producer), source_tables(args)
    snapshots = native(args, selected[0][2]["subject"] if args.one else None)
    rows = [describe(item, producer_rows, sources, snapshots) for item in selected]
    result = report(rows, buckets, args.one)
    if not args.one:
        core.require(
            {identity(cells) for _, _, cells in selected} == producer_rows.keys(),
            "Producer has a populated assertion absent from the release",
        )
        pilots = [r for r in rows if r["ordinal"] == PILOT]
        result["pilot_sha256"] = audit.same_pilot(
            args.verified_pilot, report(pilots, buckets, True)
        )
    print(publish(args.release.resolve(), args.out.absolute(), result))


if __name__ == "__main__":
    main()

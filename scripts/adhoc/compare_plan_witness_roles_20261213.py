"""Aggregate sealed paper/record witness roles on a frozen KG release, 2026-12-13.

For the EdgeMech shared-witness audit. Inputs are a three-unit planning
certificate, eligibility manifest and signed four-column class-typing keys.
Output contains counts by role, source, predicate, relation and typing-key hit.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from compare_field_witness_groups_20261213 import check_physical, file_hash, identity, require, rows
from match_field_witnesses_to_records_20261213 import sealed_inputs

UNITS = ("doi-key", "indexed-work", "case-supported-work")


def witness_table(path, identifier):
    witnesses = {}
    identifiers = set()
    for row in rows(path):
        number, oid, digest = identity(row)
        key = row[identifier]
        if identifier == "bacdive_id":
            require(key.isascii() and key.isdecimal() and not key.startswith("0"),
                    f"Invalid BacDive record identifier: {key}")
        require(number > 0 and key and number not in witnesses and key not in identifiers,
                f"Repeated or invalid {identifier} or ordinal in {path.name}")
        witnesses[number] = (oid, digest, key)
        identifiers.add(key)
    return witnesses


def read_unit(member, unit, identities):
    prefix = f"full-{unit}/"
    summary = json.loads(member(prefix + "summary.json").read_text())
    require(summary["unit"] == unit and summary["only"] is None, "Incorrect plan unit or scope")
    works = witness_table(member(prefix + "work-witnesses.tsv"), "identifier")
    records = witness_table(member(prefix + "record-witnesses.tsv"), "bacdive_id")
    overlap = works.keys() & records.keys()
    expected = {(n, works[n][2], records[n][2]) for n in overlap}
    matched = [(int(r["ordinal"]), r["identifier"], r["bacdive_id"])
               for r in rows(member(prefix + "matching.tsv"))]
    require(len(matched) == len(overlap) == summary["maximum_overlap"] and set(matched) == expected,
            f"Physical overlap differs from matching in {unit}")
    require(len(works) == summary["obligations"] and len(records) == summary["missing_records"]
            and len(works.keys() | records.keys()) == summary["minimum_originals"],
            f"Certificate cardinality mismatch in {unit}")
    for table in (works, records):
        for n, (oid, digest, _) in table.items():
            require(identities.setdefault(n, (oid, digest)) == (oid, digest),
                    f"Conflicting identity for {n}")
    roles = {n: "both" if n in overlap else "work_only" if n in works else "record_only"
             for n in works.keys() | records.keys()}
    return summary, roles, {n: record[2] for n, record in records.items()}


def check_record_routes(routes, missing, record_by_ordinal):
    require(set(routes.values()) == missing, "Different missing-record membership across units")
    for ordinal, record in routes.items():
        require(record_by_ordinal.setdefault(ordinal, record) == record,
                f"Conflicting native record for physical ordinal {ordinal}")


def run(args):
    member = sealed_inputs(args.plan, args.plan_sha256)
    require(file_hash(args.scope) == args.scope_sha256, "Wrong scope pin")
    require(file_hash(args.typed_keys) == args.typed_sha256, "Wrong class-typing keys pin")
    keys = [tuple(line.split(b"\t")) for line in args.typed_keys.read_bytes().splitlines()]
    typed = set(keys)
    require(len(typed) == len(keys) and typed and all(len(k) == 4 and all(k) for k in typed),
            "Invalid class-typing key table")
    identities = {}
    roles = defaultdict(dict)
    upstream = set()
    missing_records = None
    record_by_ordinal = {}
    for unit in UNITS:
        summary, selected, routes = read_unit(member, unit, identities)
        if missing_records is None:
            missing_records = set(routes.values())
        check_record_routes(routes, missing_records, record_by_ordinal)
        upstream.add((summary["census"], summary["census_sha256"],
                      summary["plan_sha256"], summary["coverage_sha256"], summary["alias_sha256"]))
        for n, role in selected.items():
            if args.only_ordinal is None or args.only_ordinal == n:
                roles[n][unit] = role
    require(len(upstream) == 1 and roles, "Input plans differ or control ordinal is absent")
    selected = {n: identities[n] for n in roles}
    require(len({oid for oid, _ in selected.values()}) == len(selected), "Reused occurrence ID")
    scope = json.loads(args.scope.read_text())
    manifest = json.loads(args.release_manifest.read_text())
    names = [name for name, spec in manifest["members"].items()
             if spec["sha256"] == scope["edge_member_sha256"]]
    require(len(names) == 1, "No unique physical edge member")
    with (args.release_manifest.parent / names[0]).open("rb") as stream:
        header = stream.readline().rstrip(b"\r\n").split(b"\t")
    columns = [header.index(name) for name in
               (b"subject", b"predicate", b"object", b"primary_knowledge_source", b"relation")]
    counts = Counter()

    def observe(number, raw):
        cells = raw.rstrip(b"\r\n").split(b"\t", max(columns) + 1)
        subject, predicate, obj, source, relation = (cells[i] for i in columns)
        hit = (subject, predicate, obj, source) in typed
        for unit, role in roles[number].items():
            counts[unit, role, source.decode(), predicate.decode(), relation.decode(), hit] += 1

    check_physical(args.release_manifest, names[0], args.scope, selected, {}, on_verified=observe)
    fields = ("unit", "role", "source", "predicate", "relation", "class_typing_key", "originals")
    return {"only_ordinal": args.only_ordinal, "census": next(iter(upstream))[0],
            "plan_sha256": args.plan_sha256, "scope_sha256": args.scope_sha256,
            "typed_sha256": args.typed_sha256, "distinct_typing_keys": len(typed),
            "release_manifest_sha256": file_hash(args.release_manifest),
            "distinct_physical_rows": len(selected),
            "groups": [dict(zip(fields, (*group, count), strict=True))
                       for group, count in sorted(counts.items())]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("plan", "release-manifest", "scope", "typed-keys", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("plan-sha256", "scope-sha256", "typed-sha256"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--only-ordinal", type=int)
    arguments = parser.parse_args()
    result = run(arguments)
    with arguments.output.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")

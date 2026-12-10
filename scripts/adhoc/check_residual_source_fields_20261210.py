"""Trace #733's remaining original-field questions to their release source, 2026-12-10.

Join the frozen 191/51 inventories, physical release, producer and consumed
assay mapping/audit. Write a private aggregate with per-original provenance.
"""

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import checked, digest
from trace_unchecked_authored_fields_20261210 import assembly_summary

ORIGINALS = "a72decd6019160f681c6f79474ea0f815b3ab950b49fcc50ee55edf8ae2874de"
FIELDS = "370ac93655b73728f822c27c28897777a7dfc4973e656c68e39b8eb2282b3c75"
UNCHECKED = "574a4ec7bb0f1e853c587ae294aad7a57ebacabbd8fd5ebaa7678a51160d4226"
FINAL = "149e31f40cbec682e80752e6e19f5fac8e4767e96af28846e5e8fad843db8725"
AUDIT = "2bacffd5a45300f6a18155369b6453b2581da477cbe62660cff71774131cd854"
PRODUCER = "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591"
APPROVED = "bound_with_unique_own_reference"
PENDING = "no_additional_field_bound_by_this_route"


def mapping_index(data, audit, mapping_hash, policy_hash):
    corrections = {}
    for row in csv.DictReader(audit.decode().splitlines(), delimiter="\t"):
        n = int(row["source_line"])
        if n in corrections or (row["source_sha256"], row["policy_sha256"]) != (mapping_hash, policy_hash):
            raise ValueError("Correction has ambiguous mapping or policy identity")
        corrections[n] = row
    lines = data.splitlines(keepends=True)
    index = defaultdict(list)
    for n, row in enumerate(csv.DictReader([line.decode() for line in lines], delimiter="\t"), 2):
        if not row["EC_ID"] or not row["CHEBI_ID"]:
            continue
        correction = corrections.pop(n, None)
        pair = row["EC_ID"], row["CHEBI_ID"]
        if correction:
            original = json.loads(correction["source_row_json"])
            if original != row:
                raise ValueError("Correction belongs to another physical mapping row")
            emitted = json.loads(correction["emitted_edge_json"])
            pair = emitted["subject"], emitted["object"]
        index[pair].append({"line": n, "sha256": digest(lines[n-1]), "source": row,
                            "correction": correction["correction_id"] if correction else None})
    if corrections:
        raise ValueError("Unresolved correction row")
    return index


def select_rows(originals, fields, unchecked):
    current = {row["ordinal"]: (row["row_sha256"], row["occurrence_id"]) for row in originals["rows"]}
    old = {row["ordinal"]: row for row in fields["rows"] if not row["bindings"]}
    rows = {}
    if set(old) != {row["ordinal"] for row in unchecked["rows"]}:
        raise ValueError("The two field inventories disagree on the initial unchecked population")
    for row in unchecked["rows"]:
        n = row["ordinal"]
        for source in (old[n], row):
            if current[n] != (source["row_sha256"], source["occurrence_id"]):
                raise ValueError("Original identity changed between inventories")
        disposition = row["field"]["disposition"]
        if disposition == PENDING:
            rows[n] = row
        elif disposition != APPROVED:
            raise ValueError("Unknown previous field disposition")
    return rows


def physical_rows(path, rows):
    last = max(rows)
    with path.open("rb") as stream:
        header = stream.readline().decode().rstrip("\r\n").split("\t")
        for n, line in enumerate(stream, 1):
            if n in rows:
                original = rows[n]
                if digest(line) != original["row_sha256"]:
                    raise ValueError("Physical release original changed")
                values = dict(zip(header, line.decode().rstrip("\r\n").split("\t"), strict=True))
                if any(values[k] != v for k, v in original["graph"].items()):
                    raise ValueError("Physical release graph columns differ")
                yield n, original
            if n == last:
                break


def producer_rows(path, pairs):
    result = defaultdict(list)
    whole = hashlib.sha256()
    with path.open("rb") as stream:
        whole.update(stream.readline())
        for n, line in enumerate(stream, 1):
            whole.update(line)
            if line.startswith(b"EC:"):
                source, predicate, target, relation, owner = line.split(b"\t", 5)[:5]
                pair = source.decode(), target.decode()
                if pair in pairs and (predicate, relation, owner) == (b"biolink:has_input", b"RO:0002233", b"infores:bacdive"):
                    result[pair].append({"ordinal": n, "sha256": digest(line)})
    if whole.hexdigest() != PRODUCER:
        raise ValueError("Producer member changed")
    return result


def render(rows, release, mappings, producer, single):
    chosen = rows if single is None else {single: rows[single]}
    result = []
    for n, original in physical_rows(release, chosen):
        graph = original["graph"]
        source = graph["primary_knowledge_source"]
        row = {key: original[key] for key in ("ordinal", "occurrence_id", "row_sha256", "graph")}
        if source == "infores:bacdive":
            pair = graph["subject"], graph["object"]
            if not mappings.get(pair) or not producer.get(pair) or graph["predicate"] != "biolink:has_input":
                raise ValueError("The BacDive residue must resolve to the retained EC mapping and producer edge")
            row.update(basis="kit_mapping_without_strain_record", mappings=mappings[pair], producer=producer[pair])
        else:
            row["basis"] = "external_primary_source"
            if "assembly_source" in original:
                row["earlier_assembly_comparison"] = next(iter(assembly_summary([original])))
        result.append(row)
    if len(result) != len(chosen):
        raise ValueError("One or more selected release rows are absent")
    return {"one_ordinal": single, "rows": result, "counts_by_release_source": dict(Counter(
        row["graph"]["primary_knowledge_source"] for row in result)), "scientific_reviews_added": 0}


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def verify_pilot(data, rows, release, mapping, edges):
    ordinal = json.loads(data)["one_ordinal"]
    if type(ordinal) is not int or ordinal not in rows:
        raise ValueError("Pilot must select one enrolled original")
    pilot = render(rows, release, mapping, edges, ordinal)
    if pilot["rows"][0]["basis"] != "kit_mapping_without_strain_record":
        raise ValueError("Full run requires a pilot with an authenticated kit mapping")
    if data != encoded(pilot):
        raise ValueError("Complete pilot does not reproduce")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("originals", "fields", "unchecked", "release", "producer", "mappings", "corrections", "finalization", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--one-ordinal", type=int)
    mode.add_argument("--pilot", type=Path)
    args = parser.parse_args()
    rows = select_rows(json.loads(checked(args.originals, ORIGINALS)), json.loads(checked(args.fields, FIELDS)),
                       json.loads(checked(args.unchecked, UNCHECKED)))
    inputs = json.loads(checked(args.finalization, FINAL))["consumed_inputs"]
    mapping_hash = inputs["ec_substrate_legacy_mapping"]["sha256"]
    policy_hash = inputs["ec_substrate_correction_policy"]["sha256"]
    mapping = mapping_index(checked(args.mappings, mapping_hash), checked(args.corrections, AUDIT), mapping_hash, policy_hash)
    edges = producer_rows(args.producer, mapping)
    if args.pilot:
        verify_pilot(args.pilot.read_bytes(), rows, args.release, mapping, edges)
    data = encoded(render(rows, args.release, mapping, edges, args.one_ordinal))
    publish(args.out, data, allow_identical=True)
    print(digest(data))


if __name__ == "__main__":
    main()

"""Prepare case-local evidence for September Madin habitat–quality edges, 2026-12-11.

Inputs are pinned September graph members, the Madin source tables and the saved
eleven-original physical census. The output is one private JSON per selected
original and an index. Run one ordinal, reopen its file, then use --all.
"""

import argparse
import base64
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path

from bacdive_private_report_20261210 import publish
from lookup_release_bacdive_citations_20261209 import MEMBER, RELEASE, checked, digest
from prepare_bactotraits_gc_1698245_20261211 import (
    as_fields,
    checked_identity,
    json_bytes,
    require,
    select_lines,
)

GROUP = "dfbd34d4f56f9e86a3cde2abb410315f8f85901ff9c7a87f445b068191ae1c2d"
ENV = "99299fe635159712f95568783ad3b484230fb31781262f1f6f8bd84db4bc3048"
COMPENDIUM = "6100fc11679cd9facae65cad37a2969978bc64c3e57984d896f8147f78db6440"
REFERENCES = "728a55c552d5cb6d0311a9103efc159de32b676288e6405996a1bbde00ce0cea"
PRODUCER = "dda2348623819c328f0424aa89552e0bd2996bfe1f1c131917da831304248f3a"
SOURCE = "infores:madin_etal"
PREDICATE = "biolink:has_attribute"


def csv_rows(path, pin, encoding="utf-8"):
    return csv.DictReader(io.StringIO(checked(path, pin).decode(encoding), newline=""))


def selected_nodes(path, expected, endpoints):
    found = {}
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        header = stream.readline()
        hasher.update(header)
        for line_number, raw in enumerate(stream, 2):
            hasher.update(raw)
            node = raw.split(b"\t", 1)[0].decode()
            if node in endpoints:
                require(node not in found, "Duplicate endpoint in release")
                found[node] = {
                    "physical_line": line_number,
                    "row_sha256": digest(raw),
                    "fields": as_fields(header, raw),
                }
    require(hasher.hexdigest() == expected and found.keys() == endpoints, "Released nodes differ")
    return found


def matching_mapping_rows(path, pairs):
    matches = defaultdict(list)
    reader = csv_rows(path, ENV)
    for row in reader:
        identifiers = {value.strip() for value in row["ENVO_ids"].split(",")}
        for subj, obj in pairs:
            if {subj, obj} <= identifiers:
                matches[subj, obj].append({"csv_end_line": reader.line_num, "fields": row})
    require(matches.keys() == pairs, "Missing environment mapping")
    return matches


def compendium_sources(raw_dir, references, categories):
    counts = defaultdict(Counter)
    for row in csv_rows(raw_dir / "madin_etal.csv", COMPENDIUM):
        habitat = row["isolation_source"]
        if habitat in categories:
            counts[habitat][row["data_source"], row["ref_id"]] += 1
    used = {ref for counts_here in counts.values() for _, ref in counts_here}
    refs = {}
    # Latin-1 preserves input bytes through CSV tokenization. Decode only selected
    # reference values and retain the literal bytes when their encoding is unknown.
    for row in csv_rows(references, REFERENCES, encoding="latin-1"):
        if row["ref_id"] not in used:
            continue
        require(row["ref_id"] not in refs, "Duplicate compendium reference ID")
        value = row.pop("reference").encode("latin-1")
        try:
            row["reference"] = value.decode("utf-8")
        except UnicodeDecodeError:
            row["reference_bytes_base64"] = base64.b64encode(value).decode("ascii")
        refs[row["ref_id"]] = row
    return {
        habitat: [
            {
                "data_source": source,
                "ref_id": ref,
                "matching_records": count,
                "reference_entry": refs.get(ref),
            }
            for (source, ref), count in sorted(counts[habitat].items())
        ]
        for habitat in categories
    }


def prepare(args):
    identities = {r["ordinal"]: r for r in json.loads(checked(args.group, GROUP))["rows"]}
    require(
        len(identities) == 11 and all(r["eligible"] for r in identities.values()),
        "Expected the eleven eligible physical originals",
    )
    wanted = set(identities) if args.all else {args.ordinal}
    require(wanted <= identities.keys(), "Original outside the frozen group")
    release = args.data / "merged/20260929"
    members = json.loads(checked(release / "manifest.json", RELEASE))["members"]
    nodes_pin = members["merged-kg_nodes.tsv"]["sha256"]
    header, raw_rows = select_lines(release / "merged-kg_edges.tsv", MEMBER, wanted)
    fields = {n: as_fields(header, raw) for n, raw in raw_rows.items()}
    pairs = {(f["subject"], f["object"]) for f in fields.values()}
    producer_rows = {}
    lines = checked(args.data / "transformed/madin_etal/edges.tsv", PRODUCER).splitlines(True)
    for line_number, line in enumerate(lines[1:], 2):
        f = as_fields(lines[0], line)
        pair = (f["subject"], f["object"])
        if pair in pairs and f["predicate"] == PREDICATE:
            require(pair not in producer_rows, "Ambiguous producer row")
            producer_rows[pair] = {
                "physical_line": line_number,
                "row_sha256": digest(line),
                "fields": f,
            }
    require(producer_rows.keys() == pairs, "Incomplete producer comparison")
    endpoints = {v for pair in pairs for v in pair}
    nodes = selected_nodes(release / "merged-kg_nodes.tsv", nodes_pin, endpoints)
    mappings = matching_mapping_rows(args.data / "raw/environments.csv", pairs)
    categories = {row["fields"]["Type"] for rows in mappings.values() for row in rows}
    contexts = compendium_sources(args.data / "raw", args.references, categories)
    pins = {
        "release_manifest": RELEASE,
        "release_edges": MEMBER,
        "release_nodes": nodes_pin,
        "producer_edges": PRODUCER,
        "environments": ENV,
        "compendium": COMPENDIUM,
        "references": REFERENCES,
    }
    files = {}
    for n in sorted(wanted):
        f = fields[n]
        urn, sha = checked_identity(n, raw_rows[n])
        require(
            (urn, sha) == (identities[n]["occurrence_id"], identities[n]["row_sha256"]),
            "Physical original differs",
        )
        pair = (f["subject"], f["object"])
        producer = producer_rows[pair]
        require(
            f["primary_knowledge_source"] == SOURCE
            and f["predicate"] == PREDICATE
            and f["relation"] == "RO:0000086"
            and f["publications"] == ""
            and all(f[k] == value for k, value in producer["fields"].items()),
            "Released and producer fields differ",
        )
        category_context = {
            m["fields"]["Type"]: contexts[m["fields"]["Type"]] for m in mappings[pair]
        }
        packet = {
            "ordinal": n,
            "occurrence_id": urn,
            "release_physical_line": n + 1,
            "release_row_sha256": sha,
            "release": f,
            "producer": producer,
            "mapping_rows": mappings[pair],
            "endpoints": {key: nodes[key] for key in pair},
            "compendium_context_by_literal_isolation_source": category_context,
            "citation_scope": "Each ref_id belongs to its matching compendium records. "
            "The habitat mapping has no reference column. "
            "The released publications field is empty.",
            "input_sha256": pins,
        }
        output = json_bytes(packet)
        name = f"case-{n}.json"
        publish(args.out / name, output, allow_identical=True)
        files[name] = digest(output)
    index = "INDEX.json" if args.all else f"INDEX-{args.ordinal}.json"
    publish(args.out / index, json_bytes(files), allow_identical=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("data", "references", "group", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--ordinal", type=int)
    scope.add_argument("--all", action="store_true")
    prepare(parser.parse_args())

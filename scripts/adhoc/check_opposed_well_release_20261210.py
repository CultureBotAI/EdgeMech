"""Check the complete release edge member for the signed controls of #572 / #640.

2026-12-10. Supply an independently pinned release manifest and its edge TSV
on stdin. Write physical row witnesses and a private source-specific disposition.
"""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import replay_opposed_bacdive_wells_20261210 as native
from prepare_bacdive_citation_20261208 import encoded, save_once

MEMBER = "merged-kg_edges.tsv"
WELLS = set(native.ASSAYS)
MOLECULAR = {native.EC, native.GO, native.ACID_EC, native.ACID_GO}
TARGETS = WELLS | MOLECULAR
SOURCES = {native.SUBJECT: "infores:bacdive", **dict.fromkeys(WELLS, "infores:assay-metadata")}
PREFIXES = tuple((s + "\t").encode() for s in SOURCES)
COLUMNS = {
    "subject",
    "predicate",
    "object",
    "relation",
    "primary_knowledge_source",
    "knowledge_level",
    "publications",
}


def expected(arm):
    rows = [(native.SUBJECT, pred, obj) for obj, pred in native.expected_edges(arm)]
    kit_targets = [(native.EC, native.GO), (native.ACID_EC, native.ACID_GO), ()]
    if arm == "september":
        kit_targets[2] = (native.EC, native.GO)
    rows.extend(
        (well, "MICRO:0001206", obj)
        for well, targets in zip(native.ASSAYS, kit_targets, strict=True)
        for obj in targets
    )
    return Counter(rows)


def disposition(rows):
    counts = Counter((r["subject"], r["predicate"], r["object"]) for r in rows)
    if all(r["metadata_matches"] for r in rows):
        for arm, label in [
            ("fixed-new", "corrected_signature"),
            ("september", "historical_signature"),
        ]:
            if counts == expected(arm):
                return label
    return "different_or_incomplete_signature"


def project(stream):
    header = stream.readline()
    names = header.decode().rstrip("\r\n").split("\t")
    if names[0] != "subject" or len(set(names)) != len(names) or not COLUMNS.issubset(names):
        raise ValueError("Unrecognized edge header")
    content = hashlib.sha256(header)
    total, ordinal = len(header), 0
    witnesses = []
    for ordinal, line in enumerate(stream, 1):
        total += len(line)
        content.update(line)
        if not line.startswith(PREFIXES):
            continue
        row = dict(zip(names, line.decode().rstrip("\r\n").split("\t"), strict=True))
        subject, predicate, obj = row["subject"], row["predicate"], row["object"]
        if row["primary_knowledge_source"] != SOURCES[subject]:
            continue
        if subject == native.SUBJECT:
            if predicate not in (native.POS, native.NEG) or obj not in TARGETS:
                continue
            metadata = row[
                "knowledge_level"
            ] == "observation" and "https://bacdive.dsmz.de/strain/6810" in row[
                "publications"
            ].split("|")
        else:
            if predicate != "MICRO:0001206" or obj not in MOLECULAR:
                continue
            metadata = row["knowledge_level"] == "knowledge_assertion"
        witnesses.append(
            {
                "ordinal": ordinal,
                "row_sha256": hashlib.sha256(line).hexdigest(),
                "subject": subject,
                "predicate": predicate,
                "object": obj,
                "primary_knowledge_source": row["primary_knowledge_source"],
                "metadata_matches": metadata and row["relation"] == predicate,
            }
        )
    return {"rows": ordinal, "bytes": total, "sha256": content.hexdigest()}, witnesses


def verify(manifest_bytes, manifest_sha256, stream):
    if hashlib.sha256(manifest_bytes).hexdigest() != manifest_sha256:
        raise ValueError("Release manifest differs from its independent pin")
    manifest = json.loads(manifest_bytes)
    members = manifest["members"]
    if (
        type(manifest.get("manifest_version")) is not int
        or manifest["manifest_version"] != 1
        or "merged-kg_nodes.tsv" not in members
        or not manifest["provenance"].get("commit")
    ):
        raise ValueError("Expected a versioned merged release manifest")
    declared = members[MEMBER]
    if any(type(declared.get(key)) is not int for key in ("rows", "bytes")):
        raise ValueError("Invalid release member counts")
    measured, rows = project(stream)
    if measured != declared:
        raise ValueError("Complete edge member differs from the pinned manifest")
    return {
        "format": "edgemech-opposed-well-release/v1",
        "manifest_sha256": manifest_sha256,
        "edge_member": measured,
        "disposition": disposition(rows),
        "witnesses": rows,
        "new_scientific_credit": 0,
        "new_production_credit": 0,
        "new_calibration_credit": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.manifest.read_bytes(), args.manifest_sha256, sys.stdin.buffer)
    data = encoded(result)
    save_once(args.out, data)
    native.replay.read_private(args.out, data)
    print(result["disposition"], hashlib.sha256(data).hexdigest())
    return 0 if result["disposition"] == "corrected_signature" else 1


if __name__ == "__main__":
    sys.exit(main())

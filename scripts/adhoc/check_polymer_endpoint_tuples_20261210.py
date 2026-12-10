"""Independently count September polymer endpoint incidence from raw TSV and ontology keys.

This 2026-12-10 source check counts physical rows by exact four-field ontology
membership, and distinguishes two endpoint roles from their incident-row union.
"""

import argparse
import hashlib
import io
import json
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq
from prepare_bacdive_citation_20261208 import save_once

EDGE_SHA = "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a"
TUPLE_SHA = "c5fc7f5fd88f85b4fe70fb87c690884125b348b72d084cdb1a5b398fa031ebc0"
CANARY_SHA = "2e4ca9cfe978d3a86d59388901feac2297ab27bedc08214958ac7096afc05100"
IDS = ["CHEBI:15443", "CHEBI:28017", "CHEBI:28087"]
SCOPES = ("physical", "eligible", "excluded")
KEY = ["subject", "predicate", "object", "primary_knowledge_source"]


def classify(edges, ontology, ids):
    selected = set(ids)
    pending = tuple((target + "\t").encode() for target in ids)
    empty = dict.fromkeys(("incident", "subject", "object", "self_loop", "cross_target"), 0)
    counters = {key: {s: Counter(empty) for s in SCOPES} for key in [*ids, "union"]}
    header = edges.readline()
    columns = header.decode().rstrip("\r\n").split("\t")
    if len(columns) < 5 or columns[:3] != KEY[:3] or columns[4] != KEY[3]:
        raise ValueError("Unexpected edge header")
    edge_hash = hashlib.sha256(header)
    ordinal = 0
    for ordinal, line in enumerate(edges, 1):
        edge_hash.update(line)
        if not any(token in line for token in pending):
            continue
        fields = line.decode().split("\t", 5)
        subject, predicate, obj, source = fields[0], fields[1], fields[2], fields[4].rstrip("\r\n")
        matching = selected.intersection((subject, obj))
        if not matching:
            continue
        scope = "excluded" if (subject, predicate, obj, source) in ontology else "eligible"
        for population in ("physical", scope):
            union = counters["union"][population]
            union["incident"] += 1
            union["subject"] += subject in selected
            union["object"] += obj in selected
            union["cross_target"] += len(matching) == 2
            union["self_loop"] += subject == obj
            for target in matching:
                entry = counters[target][population]
                entry["incident"] += 1
                entry["subject"] += target == subject
                entry["object"] += target == obj
                entry["cross_target"] += len(matching) == 2
                entry["self_loop"] += subject == obj
    return {"edge_rows": ordinal, "edge_sha256": edge_hash.hexdigest(), "counts": counters}


def accepted_canary(path):
    if path is None:
        raise ValueError("Three-target run requires the saved one-target receipt")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != CANARY_SHA:
        raise ValueError("Different one-target receipt")
    return json.loads(data)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--edges", type=Path, required=True)
    ap.add_argument("--ontology", type=Path, required=True)
    ap.add_argument("--phase", choices=["one", "three"], required=True)
    ap.add_argument("--canary", type=Path, help="Saved one-target receipt for the three-target phase")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    canary = accepted_canary(args.canary) if args.phase == "three" else None
    ids = IDS[:1] if args.phase == "one" else IDS
    raw = args.ontology.read_bytes()
    if hashlib.sha256(raw).hexdigest() != TUPLE_SHA:
        raise ValueError("Different ontology key data")
    selected = pq.read_table(io.BytesIO(raw), columns=KEY,
                             filters=[[("subject", "in", ids)], [("object", "in", ids)]])
    keys = {tuple(r[k] for k in KEY) for r in selected.to_pylist()}
    with args.edges.open("rb") as edges:
        report = classify(edges, keys, ids)
    if report["edge_sha256"] != EDGE_SHA or report["edge_rows"] != 17637435:
        raise ValueError("Different September edge member")
    if canary and canary["counts"][IDS[0]] != report["counts"][IDS[0]]:
        raise ValueError("First target differs from the retained one-target result")
    report.update(phase=args.phase, ontology_sha256=TUPLE_SHA, ontology_keys=len(keys), formal_credit=0)
    data = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
    save_once(args.out, data)
    if args.out.read_bytes() != data:
        raise ValueError("Persisted receipt differs")
    print(hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()

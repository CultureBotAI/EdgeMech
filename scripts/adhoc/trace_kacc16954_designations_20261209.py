"""Trace nomenclature of BacDive 140893 in the raw snapshot and merged KG (2026-12-09).

Each invocation writes one release-bound, identifier-only receipt to stdout.
"""

import argparse
import base64
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from verify_bacdive_citation_sidecars_20261208 import (
    RAW_SHA,
    iter_records,
    qualified_field,
    raw_accessions,
)

MANIFEST_SHA = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
ALIASES = {"suspect": "5GH218-14", "type_sentence": "5GH18-14", "abstract_opening": "5GH22-11"}
ACCESSIONS = {"kacc": "KACC 16954", "jcm": "JCM 30862"}
SEPARATOR = rb"[ _:-]?"
SPELLINGS = {
    **{k: v.encode().replace(b"-", SEPARATOR) for k, v in ALIASES.items()},
    **{k: v.encode().replace(b" ", SEPARATOR) for k, v in ACCESSIONS.items()},
}
MATCH = re.compile(
    rb"(?<![a-z0-9])(?:"
    + b"|".join(b"(?P<" + k.encode() + b">" + v + b")" for k, v in SPELLINGS.items())
    + rb")(?=T?(?:[^a-z0-9]|$))", re.IGNORECASE,
)
TARGET_ORDINAL = 3_019_806
BACDIVE_NODE = b"kgmicrobe.strain:bacdive_140893"
DEPOSITS = {b"kgmicrobe.strain:JCM-30862", b"kgmicrobe.strain:KACC-16954"}
TARGET_EDGE = {
    "subject": "kgmicrobe.strain:KACC-16954", "predicate": "biolink:subclass_of",
    "object": "NCBITaxon:1743261", "relation": "rdfs:subClassOf",
    "primary_knowledge_source": "infores:bacdive",
}


def raw_record(path):
    selected = []
    count = 0
    for idx, record in iter_records(path):
        count += 1
        if record["General"]["BacDive-ID"] != 140893:
            continue
        accessions, references = {}, []
        for ptr, val, parent in raw_accessions(record, idx):
            accessions[ptr] = val
            for ref in qualified_field(ptr, val, parent, idx, record)["refs"]:
                doi = ref["entry"].get("doi/url")
                if isinstance(doi, str) and doi.strip().lower() == "10.1099/ijsem.0.000893":
                    references.append({"accession_pointer": ptr, "reference_id": ref["id"],
                                       "doi_pointer": ref["pointer"] + "/doi~1url", "doi": doi})
        if len(references) != 1:
            raise ValueError("Expected one field-linked reference to the primary description")
        selected.append({
            "index": idx,
            "designation": record["Name and taxonomic classification"]["strain designation"],
            "history": record["General"]["strain history"],
            "accessions": accessions, "primary_description_reference": references[0],
        })
    if len(selected) != 1 or count != 99_392:
        raise ValueError("Expected one record 140893 in the complete pinned snapshot")
    return {"sha256": RAW_SHA, "records": count, "record": selected[0]}


def find_names(value):
    if b"5gh" not in value.lower() and b"16954" not in value and b"30862" not in value:
        return set()
    return {match.lastgroup for match in MATCH.finditer(value)}


def graph_member(directory, kind):
    manifest = (directory / "manifest.json").read_bytes()
    if hashlib.sha256(manifest).hexdigest() != MANIFEST_SHA:
        raise ValueError("Unexpected merged-release manifest")
    name = f"merged-kg_{kind}.tsv"
    pin = json.loads(manifest)["members"][name]
    counts = {label: Counter() for label in SPELLINGS}
    rows = {label: [] for label in SPELLINGS}
    suspect_ids = []
    affected_node_name = None
    incident = Counter({"subject": 0, "object": 0, "either": 0})
    deposit_links = []
    target = None
    digest = hashlib.sha256()
    encoded_cells = 0
    with (directory / name).open("rb") as source:
        header = next(source)
        digest.update(header)
        columns = header.rstrip(b"\r\n").decode().split("\t")
        b64 = columns.index("source_citation_base64") if kind == "edges" else None
        positions = {field: idx for idx, field in enumerate(columns)}
        for ordinal, raw in enumerate(source, 1):
            digest.update(raw)
            fields = raw.rstrip(b"\r\n").split(b"\t")
            if len(fields) != len(columns):
                raise ValueError(f"Unexpected column count at {name} row {ordinal}")
            decoded = []
            if b64 is not None and fields[b64]:
                encoded_cells += 1
                decoded = [base64.b64decode(part, validate=True) for part in fields[b64].split(b"|")]
            if BACDIVE_NODE in raw:
                if kind == "nodes" and fields[positions["id"]] == BACDIVE_NODE:
                    affected_node_name = fields[positions["name"]].decode()
                if kind == "edges":
                    subject, obj = (fields[positions[key]] for key in ("subject", "object"))
                    if BACDIVE_NODE in (subject, obj):
                        incident["subject"] += (subject == BACDIVE_NODE)
                        incident["object"] += (obj == BACDIVE_NODE)
                        incident["either"] += 1
                        if subject in DEPOSITS or obj in DEPOSITS:
                            deposit_links.append({"ordinal": ordinal, **{
                                key: fields[positions[key]].decode()
                                for key in ("subject", "predicate", "object")
                            }})
            if ordinal == TARGET_ORDINAL and kind == "edges":
                target = {key: fields[columns.index(key)].decode() for key in TARGET_EDGE}
                if target != TARGET_EDGE:
                    raise ValueError("Target edge identifier or relation differs")
            if not find_names(raw) and not any(find_names(part) for part in decoded):
                continue
            hits = set()
            for index, (column, cell) in enumerate(zip(columns, fields, strict=True)):
                if index == b64:
                    found = {label for part in decoded for label in find_names(part)}
                    column += " (decoded)"
                else:
                    found = find_names(cell)
                for label in found:
                    counts[label][column] += 1
                hits.update(found)
            for label in hits:
                rows[label].append(ordinal)
            if "suspect" in hits and kind == "nodes":
                suspect_ids.append(fields[columns.index("id")].decode())
    if digest.hexdigest() != pin["sha256"] or ordinal != pin["rows"]:
        raise ValueError(f"Scanned {name} differs from pinned release")
    return {
        "member": name, "manifest_sha256": MANIFEST_SHA, "sha256": digest.hexdigest(),
        "rows": ordinal, "decoded_citation_cells": encoded_cells, "field_counts": counts,
        "matching_row_ordinals": rows, "nodes_containing_suspect_spelling": suspect_ids,
        "affected_node_name": affected_node_name, "edge_incidence": incident,
        "direct_deposit_links": deposit_links, "target_edge": target,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("part", choices=["raw", "nodes", "edges"])
    parser.add_argument("input", type=Path, help="Raw JSON file or merged-release directory")
    opts = parser.parse_args()
    result = raw_record(opts.input) if opts.part == "raw" else graph_member(opts.input, opts.part)
    print(json.dumps(result, indent=2, sort_keys=True))

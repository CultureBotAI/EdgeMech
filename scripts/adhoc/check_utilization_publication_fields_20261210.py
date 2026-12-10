"""Check September BacDive publication cells against original utilization items (2026-12-10).

Inputs are frozen release/producer tables, private case and selection files, and raw
BacDive. Output is a private row-level citation audit. No publication text is consumed.
"""

import argparse
import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from count_bacdive_gram_oppositions_20261210 import private_read
from join_opposed_gram_references_20261210 import reference_key
from join_signed_gram_citations_20261210 import canonical, require
from lookup_signed_gram_paper_20261210 import raw_value
from prepare_bacdive_citation_20261208 import save_once
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, nested_entries

PINS = {
    "lines": "6308d54437ab65826f150ba602069e0b256a458ddb162cf06ea36fc2908850f3",
    "roles": "743d9931fb41bd623674528e6687020b693609c9d4386bd3979a0c004522fe01",
    "properties": "8ef8929f3f8d3ed61ba41f062548a3d4d2e058932c522b7ddb3a01d1e06cef63",
    "producer": "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591",
    "nodes": "0e5aa4e0c510e1ad3476d4298f21189a61f20b73b385d6c1ba60bbb36dd8b3a5",
    "raw": RAW_SHA,
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_small(args, name):
    data = getattr(args, name).read_bytes()
    require(sha(data) == PINS[name], "Different " + name)
    return data


def scan_table(path, expected, ids):
    prefixes = tuple((key + "\t").encode() for key in ids)
    with path.open("rb") as stream:
        header = stream.readline()
        digest = hashlib.sha256(header)
        columns = header.decode().rstrip("\r\n").split("\t")
        matches = []
        for line_no, raw in enumerate(stream, 2):
            digest.update(raw)
            if raw.startswith(prefixes):
                row = dict(zip(columns, raw.decode().rstrip("\r\n").split("\t"), strict=True))
                matches.append((line_no, sha(raw), row))
        require(digest.hexdigest() == expected, "Frozen table differs")
    return matches


def predicate_map(properties):
    reader = csv.DictReader(io.StringIO(properties.decode()), delimiter="\t")
    return {(synonym, r["assay outcome"]): (r["ID"], r["label"]) for r in reader
            for synonym in re.findall(r"'([^']+)'", r["synonym property and value TUPLES"])
            if r["assay outcome"] in {"+", "-"}}


def field_rows(record, index, case, doi, mappings):
    references = defaultdict(list)
    for ptr, item in nested_entries(record, "Reference", f"/{index}"):
        key = reference_key(item.get("@id"))
        if key is not None:
            references[key].append(ptr)
    doi_items = set()
    for m in case["all_record_doi_mentions"]:
        token = raw_value(record, index, m["pointer"])[m["start_char"]:m["end_char"]]
        require(token == m["raw_token"], "Typed DOI span differs")
        if m["role"] == "reference_doi" and m["normalized_doi"] == doi:
            doi_items.add(m["reference_pointer"])
    rows = defaultdict(list)
    for parent, block in nested_entries(record, "Physiology and metabolism", f"/{index}"):
        for ptr, item in nested_entries(block, "metabolite utilization", parent):
            test = (item.get("kind of utilization tested"), item.get("utilization activity"))
            if test not in mappings or not item.get("Chebi-ID"):
                continue
            ids = item.get("@ref")
            ids = ids if isinstance(ids, list) else [ids]
            owners = [references.get(reference_key(k), []) for k in ids]
            rows[(mappings[test][0], f"CHEBI:{item['Chebi-ID']}")].append({
                "observation_pointer": ptr, "raw_ref": ids, "candidate_reference_items": owners,
                "matched_doi_items": sorted({p[0] for p in owners if len(p) == 1 and p[0] in doi_items}),
                "ambiguous_or_missing_reference": not owners or any(len(p) != 1 for p in owners),
                "raw_activity": test[1], "source_property": test[0],
            })
    return rows


def run(args):
    pilot_rows = None
    if args.phase == "full":
        pilot_bytes = private_read(args.canary)
        require(sha(pilot_bytes) == CANARY_SHA, "Unexpected accepted canary")
        pilot_rows = json.loads(pilot_bytes)["rows"]
    roles = json.loads(read_small(args, "roles"))
    doi = roles["doi"]
    by_id = {r["original"]["bacdive_id"]: r for r in roles["rows"]}
    rows = []
    for physical in read_small(args, "lines").splitlines(keepends=True):
        number, raw = physical.split(b":", 1)
        fields = raw.decode().rstrip("\r\n").split("\t")
        require(len(fields) == 30, "Unexpected release width")
        if fields[4] == "infores:bacdive" and "doi:" + doi in fields[21].split("|"):
            rows.append({"ordinal": int(number)-1, "row_sha256": sha(raw), "subject": fields[0],
                         "predicate": fields[1], "object": fields[2], "publications": fields[21]})
    require(len(rows) == len({r["ordinal"] for r in rows}) == 485, "Release citation scope differs")
    if args.phase == "canary":
        rows = [r for r in rows if r["ordinal"] == args.ordinal]
        require(len(rows) == 1, "Pilot original absent")
    mapping = predicate_map(read_small(args, "properties"))
    subjects = {r["subject"] for r in rows}
    nodes = defaultdict(list)
    for line, digest, node in scan_table(args.nodes, PINS["nodes"], {r["object"] for r in rows}):
        nodes[node["id"]].append({"physical_line": line, "row_sha256": digest, "category": node["category"]})
    producer = defaultdict(list)
    for line, digest, row in scan_table(args.producer, PINS["producer"], subjects):
        producer[(row["subject"], row["predicate"], row["object"], row["publications"])].append(
            {"physical_line": line, "row_sha256": digest})
    source = {}
    for index, record in iter_records(args.raw):
        strain = record["General"]["BacDive-ID"]
        subject = f"kgmicrobe.strain:bacdive_{strain}"
        if subject in subjects:
            require(subject not in source and by_id[strain]["raw_index"] == index, "Raw record identity differs")
            source[subject] = field_rows(record, index, by_id[strain], doi, mapping)
    for r in rows:
        require(len(nodes[r["object"]]) == 1, "Expected one released object node")
        r["object_node"] = nodes[r["object"]][0]
        r["producer_rows"] = producer[(r["subject"], r["predicate"], r["object"], r["publications"])]
        r["raw_items"] = source[r["subject"]].get((r["predicate"], r["object"]), [])
    if pilot_rows is not None:
        require(pilot_rows == [r for r in rows if r["ordinal"] == args.ordinal], "Cohort differs from pilot")
    return {"phase": args.phase, "source_pins": PINS, "rows": rows, "new_assessments": 0,
            "predicate_counts": dict(Counter(r["predicate"] for r in rows)),
            "object_category_counts": dict(Counter(r["object_node"]["category"] for r in rows)),
            "unique_objects": len(nodes), "unique_subjects": len(subjects)}


CANARY_SHA = "530fb38fe473a59cce0b4fbba2b51b92fdd23cf1d03e35b01eb898d2dfeebacd"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in PINS:
        ap.add_argument("--" + name, type=Path, required=True)
    ap.add_argument("--phase", choices=("canary", "full"), required=True)
    ap.add_argument("--ordinal", type=int, required=True)
    ap.add_argument("--canary", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    require(args.phase != "full" or args.canary, "Full requires the accepted pilot")
    data = canonical(run(args))
    save_once(args.out, data)
    require(private_read(args.out) == data, "Private readback differs")
    print(sha(data))


if __name__ == "__main__":
    main()

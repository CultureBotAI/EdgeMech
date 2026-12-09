"""Check two named September MetaTraits nodes against retained BacDive identifiers, 2026-12-09.

Inputs are the original KG data root, accession and DOI indexes, and selected scope.
Print only taxonomy and citation-role evidence for the requested case to stdout.
"""

import argparse
import hashlib
import json
import re
import sqlite3
import zlib
from contextlib import closing
from pathlib import Path

from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records, raw_accessions

NODES = {"13985": "Pseudomonas_sp_ATCC_13985", "35155": "Stella_sp_ATCC_35155"}
ACCESSIONS = "eed7c10103e5c81929520d6d0e06d75294d6505e32376bc94eca7f8fd1c8c4bc"
CATALOG = "06c23fde6361dfb83cb9223b1f9db2ae0c3bfa8e9e95b049471630813663c8f8"
SCOPE = "cf35f1bbcae2014d2afd786863fb436cc5800207ad34dcd00be65069456fd6e8"
MEMBERS = {
    "transformed/metatraits/nodes.tsv": "e5eb64cb9d484d545d2e196a1357e462f15455659c1c153930dd5b07357776bb",
    "transformed/metatraits/edges.tsv": "dcadfddf484594715e76bd2a75425b0b8056bea14f02d75e54cbcc2c6edeed28",
    "merged/20260929/merged-kg_edges.tsv": "e6a846112ff8c769a8daa8a3c509c3390bd7b5e341c7998ce9188ebece9d4c9a",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checked(data, expected):
    if sha(data) != expected:
        raise ValueError("Source SHA256 differs")
    return data


def snapshot(file, digest):
    db = sqlite3.connect(":memory:")
    db.deserialize(checked(file.read_bytes(), digest))
    db.execute("PRAGMA query_only=ON")
    db.row_factory = sqlite3.Row
    return db


def resolve(value, path):
    for part in path:
        key = part.replace("~1", "/").replace("~0", "~")
        value = value[int(key) if isinstance(value, list) else key]
    return value


def original_records(raw, index, catalog, number):
    alias = "ATCC " + number
    with closing(snapshot(index, ACCESSIONS)) as db:
        matches = [r[0] for r in db.execute(
            "SELECT record_index FROM tokens WHERE encoded=? ORDER BY record_index", ("ATCC-" + number,)
        )]
    selected = {}
    designations = []
    count = 0
    with closing(snapshot(catalog, CATALOG)) as db:
        for position, record in iter_records(raw):
            count += 1
            tax = record.get("Name and taxonomic classification", {})
            designation = tax.get("strain designation") or ""
            if isinstance(designation, str) and re.search(
                rf"(?<![A-Za-z0-9])ATCC[ -]?{number}(?![A-Za-z0-9])", designation, re.I
            ):
                designations.append({"record_index": position, "bacdive_id": record["General"]["BacDive-ID"],
                                     "strain_designation": designation})
            fields = [{"pointer": ptr, "literal": alias, "collection_field": value, "ref": link.get("@ref")}
                      for ptr, value, link in raw_accessions(record, position)
                      if alias in (piece.strip() for piece in value.split(","))]
            if not fields:
                continue
            bid = record["General"]["BacDive-ID"]
            catalog_ids = [r[0] for r in db.execute("SELECT bacdive_id FROM records WHERE record_index=?", (position,))]
            if catalog_ids != [bid]:
                raise ValueError("Catalogue record identity differs")
            mentions = []
            for row in db.execute("SELECT * FROM doi_occurrences WHERE record_index=? ORDER BY pointer,start_char", (position,)):
                parts = row["pointer"].split("/")[1:]
                if parts[0] != str(position):
                    raise ValueError("Wrong original record in DOI pointer")
                literal = resolve(record, parts[1:])
                if literal[row["start_char"]:row["end_char"]] != row["raw_token"]:
                    raise ValueError("DOI text differs from the original source span")
                if row["reference_pointer"]:
                    link = row["reference_pointer"].split("/")[1:]
                    if link[0] != str(position) or str(resolve(record, link[1:])["@id"]) != str(row["reference_id"]):
                        raise ValueError("Original reference owner differs")
                mentions.append(dict(row))
            refs = record.get("Reference", [])
            refs = [refs] if isinstance(refs, dict) else refs
            owners = {str(f["ref"]) for f in fields}
            field_refs = [{key: ref[key] for key in ("@id", "catalogue", "doi/url") if key in ref}
                          for ref in refs if str(ref.get("@id")) in owners]
            selected[position] = {"record_index": position, "bacdive_id": bid, "collection_fields": fields,
                                  "collection_reference": field_refs, "genus": tax.get("genus"),
                                  "species": tax.get("species"), "strain_designation": designation,
                                  "record_doi_mentions": mentions}
    if count != 99392 or sorted(selected) != matches:
        raise ValueError("Original collection-field matches disagree with the certified accession index")
    return {"raw_record_count": count, "exact_collection_matches": list(selected.values()),
            "strain_designation_token_matches": designations}


def selected_graph_members(root, name):
    needle = ("kgmicrobe.strain:" + name).encode()
    graph = {}
    for relative, digest in MEMBERS.items():
        hasher = hashlib.sha256()
        retained = []
        total = 0
        with (root / "data" / relative).open("rb") as stream:
            header = stream.readline()
            hasher.update(header)
            for ordinal, line in enumerate(stream, 1):
                hasher.update(line)
                if needle not in line:
                    continue
                pieces = line.rstrip(b"\r\n").split(b"\t")
                if relative.endswith("nodes.tsv"):
                    if pieces[0] != needle:
                        continue
                    row = dict(zip(("id", "category", "name"), (p.decode() for p in pieces[:3]), strict=True))
                else:
                    if pieces[4] != b"infores:metatraits" or needle not in (pieces[0], pieces[2]):
                        continue
                    total += 1
                    if pieces[1] != b"biolink:subclass_of":
                        continue
                    row = dict(zip(("subject", "predicate", "object", "relation", "primary_source"),
                                   (p.decode() for p in pieces[:5]), strict=True))
                retained.append({"data_ordinal": ordinal, "original_row_sha256": sha(line), **row})
        if hasher.hexdigest() != digest:
            raise ValueError(f"Frozen graph member differs: {relative}")
        graph[relative] = {"sha256": digest, "selected": retained}
        if not relative.endswith("nodes.tsv"):
            graph[relative]["all_incident_source_rows_count_only"] = total
    return graph


def eligibility(scope, rows):
    manifest = json.loads(checked((scope / "selected-scope-manifest.json").read_bytes(), SCOPE))
    for row in rows:
        ordinal = row["data_ordinal"]
        part, = (p for p in manifest["partitions"] if p["first"] <= ordinal <= p["last"])
        raw = checked((scope / part["file"]).read_bytes(), part["sha256"])
        bits = checked(zlib.decompress(raw), part["bitmap_sha256"])
        offset = ordinal - part["first"]
        row["eligible"] = bool(bits[offset // 8] & (1 << (offset % 8)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("kg", "accessions", "catalog", "scope"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--atcc-number", choices=NODES, required=True)
    args = parser.parse_args()
    raw = original_records(args.kg / "data/raw/bacdive_strains.json", args.accessions, args.catalog, args.atcc_number)
    graph = selected_graph_members(args.kg, NODES[args.atcc_number])
    eligibility(args.scope, graph["merged/20260929/merged-kg_edges.tsv"]["selected"])
    print(json.dumps({"format": "edgemech-metatraits-embedded-atcc-identity/v1", "atcc": args.atcc_number,
                      "inputs": {"raw": RAW_SHA, "accession_index": ACCESSIONS, "catalog": CATALOG, "scope": SCOPE},
                      "raw_identity": raw, "graph": graph, "scientific_review_credit": 0, "production_credit": 0,
                      "citation_union_increment": 0}, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()

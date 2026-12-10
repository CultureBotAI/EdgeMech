"""Trace four September negative sulfur-source assertions to private source files.

Inputs are the physical release, producer rows, native strain/summary files, and
previously archived CORE pages. Output is a private, per-occurrence evidence
inventory. Canary 5774913 has no prior November assessment. 2026-12-10.
"""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from prepare_bacdive_citation_20261208 import save_once
from verify_bacdive_citation_sidecars_20261208 import iter_records

PREDICATE = "METPO:2000047"
CANARY = 5774913
FOLDERS = {754391: "metatraits", 754393: "metatraits_gtdb", 3396752: "bacdive", CANARY: "bacdive"}
MANIFEST = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
FIELD_INDEX = "e71c4b66f71ba80c9d3983e7b2720f92c9b91e3f215045baf9bc6bbacc54502a"
REGISTRATION = "8ef8929f3f8d3ed61ba41f062548a3d4d2e058932c522b7ddb3a01d1e06cef63"
PRODUCERS = {
    "bacdive": "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591",
    "metatraits": "dcadfddf484594715e76bd2a75425b0b8056bea14f02d75e54cbcc2c6edeed28",
    "metatraits_gtdb": "5e6fa7e941838b8ed3280f159d52fdbf431a2e663bce6be0db549176aae0ff28",
}
RANKS = {
    "metatraits": ("ncbi_species_summary.jsonl.gz", "1881360fb0ae1f28bdbd7d307ed0f7815044b0aa8ad0d769e0ee68f64d431ce7"),
    "metatraits_gtdb": ("gtdb_species_summary.jsonl.gz", "cb2fa59208200105a9473b792c94a45ae41abc24583a37eeaec4c5e4c3d84a63"),
}


def require(value, message):
    if not value:
        raise ValueError(message)


def checked(path, expected):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, f"Digest differs: {path.name}")
    return data


def matched_rows(path, expected, needles):
    """Hash the whole physical TSV while reading only potentially relevant fields."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        header = next(stream)
        digest.update(header)
        columns = header.decode().rstrip("\r\n").split("\t")
        for physical_line, line in enumerate(stream, 2):
            digest.update(line)
            if any(needle in line for needle in needles):
                fields = dict(zip(columns, line.decode().rstrip("\r\n").split("\t"), strict=True))
                yield physical_line, hashlib.sha256(line).hexdigest(), fields
    require(digest.hexdigest() == expected, f"Member digest differs: {path.name}")


def entries(value):
    return [value] if isinstance(value, dict) else value or []


def articles(evidence, key):
    root = evidence / "bacdive-field-med-abstracts-20261210"
    item = json.loads(checked(root / "full.json", FIELD_INDEX))["field_keys"][key]
    pair, = item["pairs"]
    indexed = pair["indexed"]
    for path in sorted((root / "responses").glob("*.json")):
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() == indexed["response_sha256"]:
            record, = (r for r in json.loads(data)["resultList"]["result"]
                       if r.get("source") == "MED" and r["id"] == pair["pmid"] and r.get("doi") == key)
            require(hashlib.sha256(record["abstractText"].encode()).hexdigest() == indexed["abstract_sha256"],
                    "Incorrect abstract identity")
            return {"doi": key, "pmid": pair["pmid"], "title": record["title"],
                    "indexed_abstract": indexed, "archived_page_filename": path.name,
                    "prior_holdings": item["held_kinds"]}
    raise ValueError(f"Missing pinned page for {key}")


def strain_source(index, record, edge, evidence):
    chemistry = record["Physiology and metabolism"]["metabolite utilization"]
    compound = int(edge["object"].split(":")[1])
    contexts = [{"index": i, **v} for i, v in enumerate(entries(chemistry)) if v.get("Chebi-ID") == compound]
    field, = (v for v in contexts if v.get("kind of utilization tested") == "sulfur source"
              and v.get("utilization activity") == "-")
    key, = (x[4:] for x in edge["publications"].split("|") if x.startswith("doi:"))
    reference, = (v for v in entries(record["Reference"]) if v["@id"] == field["@ref"])
    require(reference["doi/url"].lower() == key, "Field and released citation differ")
    paper = articles(evidence, key)
    require(str(reference["pubmed"]) == paper["pmid"], "Field PMID differs")
    bibliography = [{"index": i, "doi": item.get("DOI"), "pmid": item.get("Pubmed-ID")}
                    for i, item in enumerate(entries(record.get("External links", {}).get("literature")))
                    if item.get("DOI")]
    references = [{"index": i, "id": item.get("@id"), "doi": item["doi/url"]}
                  for i, item in enumerate(entries(record["Reference"]))
                  if item.get("doi/url", "").lower().startswith("10.")]
    general = record["General"]
    return {"raw_record_index": index, "bacdive_id": general["BacDive-ID"],
            "record_version_doi": general.get("doi") or general.get("DOI"),
            "species": record["Name and taxonomic classification"]["species"],
            "same_compound_contexts": contexts, "field_reference_id": field["@ref"],
            "reference_dois": references, "bibliography_dois": bibliography, "field_article": paper}


def rank_source(raw, folder):
    name, expected = RANKS[folder]
    path = raw / name
    with path.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == expected, name)
        stream.seek(0)
        compressed = stream.read(2) == b"\x1f\x8b"
    matches = []
    opener = gzip.open if compressed else open
    with opener(path, "rb") as stream:
        for line_number, line in enumerate(stream, 1):
            if b"Sulfurirhabdus autotrophica" in line:
                taxon = json.loads(line)
                if taxon["tax_name"] == "Sulfurirhabdus autotrophica":
                    for trait in taxon["summaries"]:
                        if trait["name"] == "sulfur source: elemental sulfur":
                            matches.append({"line": line_number, "row_sha256": hashlib.sha256(line).hexdigest(),
                                            "tax_name": taxon["tax_name"], "summary": trait})
    row, = matches
    return {"file": name, "member_sha256": expected, **row}


def trace(data, evidence, selected):
    release = data / "merged/20260929"
    members = json.loads(checked(release / "manifest.json", MANIFEST))["members"]
    edges = "merged-kg_edges.tsv"
    token = b"\tMETPO:2000047\t"
    all_rows = {line - 1: (sha, row) for line, sha, row in matched_rows(release / edges, members[edges]["sha256"], [token])
                if row["predicate"] == PREDICATE}
    require(set(all_rows) == FOLDERS.keys(), "Unexpected physical predicate population")
    result = {i: {"ordinal": i, "row_sha256": all_rows[i][0], "release": all_rows[i][1]} for i in selected}
    node_ids = {PREDICATE}
    for case in result.values():
        node_ids.update((case["release"]["subject"], case["release"]["object"]))
    nodes = "merged-kg_nodes.tsv"
    node_rows = {row["id"]: {"line": line, "row_sha256": sha, "name": row["name"], "category": row["category"]}
                 for line, sha, row in matched_rows(release / nodes, members[nodes]["sha256"],
                                                    [x.encode() + b"\t" for x in node_ids]) if row["id"] in node_ids}
    require(set(node_rows) == node_ids, "Missing released endpoint")
    properties = checked(data / "raw/metpo-properties.tsv", REGISTRATION).decode().splitlines()
    property_row, = (r for r in properties if r.startswith(PREDICATE + "\t"))
    for case in result.values():
        edge = case["release"]
        case["endpoints"] = {key: node_rows[edge[key]] for key in ("subject", "predicate", "object")}
        case["predicate_authority_tsv"] = property_row
    for folder in sorted({FOLDERS[i] for i in selected}):
        matches = list(matched_rows(data / "transformed" / folder / "edges.tsv", PRODUCERS[folder], [token]))
        for i, case in result.items():
            if FOLDERS[i] == folder:
                edge = case["release"]
                line, sha, row = next_unique_producer(matches, edge)
                case["producer"] = {"folder": folder, "member_sha256": PRODUCERS[folder], "physical_line": line,
                                    "row_sha256": sha, "fields": row}
                if folder in RANKS:
                    case["rank_source"] = rank_source(data / "raw", folder)
    by_id = {int(c["release"]["subject"].split("_")[-1]): c for i, c in result.items() if FOLDERS[i] == "bacdive"}
    for index, record in iter_records(data / "raw/bacdive_strains.json") if by_id else ():
        case = by_id.get(record["General"]["BacDive-ID"])
        if case is not None:
            require("strain_source" not in case, "Duplicate strain identity")
            case["strain_source"] = strain_source(index, record, case["release"], evidence)
    require(all("strain_source" in c for c in by_id.values()), "Missing strain")
    return {"release_manifest_sha256": MANIFEST, "scientific_assessments_added": 0,
            "cases": [result[i] for i in sorted(result)]}


def next_unique_producer(matches, edge):
    row, = (p for p in matches if all(edge.get(k) == v for k, v in p[2].items()))
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("data", "evidence", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verified-canary", type=Path)
    mode.add_argument("--ordinal", type=int, choices=FOLDERS, default=CANARY)
    args = parser.parse_args()
    selection = [args.ordinal]
    if args.verified_canary:
        original = trace(args.data, args.evidence, selection)
        require(json.loads(args.verified_canary.read_bytes()) == original, "Unverified canary")
        selection = sorted(FOLDERS)
    result = trace(args.data, args.evidence, selection)
    if args.verified_canary:
        require([c for c in result["cases"] if c["ordinal"] == CANARY] == original["cases"], "Canary changed")
    encoded = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    save_once(args.out, encoded)
    require(args.out.read_bytes() == encoded, "Result readback failed")


if __name__ == "__main__":
    main()

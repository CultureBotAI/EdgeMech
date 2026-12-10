"""Trace a selected DOI and chemical through the September BacDive release and its producer.

For EdgeMech #659, 2026-12-10. Inputs are frozen release, scope, source tables,
DOI catalogue and an operator-selected DOI, chemical and canary ordinal. Output is
a private provenance report. Article content and scientific judgments are separate.
"""

import argparse
import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

from check_utilization_publication_fields_20261210 import (
    PINS,
    field_rows,
    predicate_map,
    scan_table,
    sha,
)
from count_bacdive_gram_oppositions_20261210 import STRAIN, private_read
from count_metatraits_accession_endpoints_20261209 import RELEASE_SHA
from intersect_bacdive_review_scope_20261209 import SCOPE, SCOPE_REPLAY, eligibility
from join_opposed_gram_references_20261210 import CATALOG_SHA, load_catalog, record_dois
from join_signed_gram_citations_20261210 import canonical, require
from kg_microbe_curation.identity import occurrence_id
from lookup_signed_gram_paper_20261210 import raw_value
from prepare_bacdive_citation_20261208 import save_once
from verify_bacdive_citation_sidecars_20261208 import iter_records

MEMBER = "merged-kg_edges.tsv"
PRODUCER_COLUMNS = (
    "subject", "predicate", "object", "relation", "primary_knowledge_source",
    "knowledge_level", "agent_type", "go_reference_context", "original_object",
    "original_subject", "publications", "unit", "value",
)
INPUTS = {k: PINS[k] for k in ("raw", "properties", "producer", "nodes")}
INPUTS.update(edges=RELEASE_SHA, catalogue=CATALOG_SHA, scope=SCOPE, scope_replay=SCOPE_REPLAY)


def key(row):
    return tuple(row[name] for name in PRODUCER_COLUMNS)


def matches(row, chemical, doi):
    return (row["object"] == chemical and row["primary_knowledge_source"] == "infores:bacdive"
            and "doi:" + doi in row["publications"].lower().split("|"))


def selected_originals(path, mask, first, last, manifest, doi, chemical, pilot_only):
    require(manifest["edge_member_sha256"] == RELEASE_SHA, "Wrong release in scope manifest")
    needle = b"\t" + chemical.encode("ascii") + b"\t"
    rows = []
    with path.open("rb") as stream:
        header = stream.readline()
        columns = header.decode().rstrip("\r\n").split("\t")
        digest = hashlib.sha256(header)
        ordinal = 0
        for ordinal, raw in enumerate(stream, 1):
            digest.update(raw)
            if (pilot_only is not None and ordinal != pilot_only) or needle not in raw:
                continue
            row = dict(zip(columns, raw.decode().rstrip("\r\n").split("\t"), strict=True))
            if not matches(row, chemical, doi):
                continue
            row_sha = sha(raw)
            original = occurrence_id(manifest_sha256=manifest["release_manifest_sha256"],
                                     member=MEMBER, member_sha256=RELEASE_SHA,
                                     row_number=ordinal, row_sha256=row_sha)
            rows.append({"ordinal": ordinal, "occurrence_id": original, "row_sha256": row_sha,
                         "eligible": bool(mask[ordinal-first]), "edge": row})
        require(first == 1 and ordinal == last and digest.hexdigest() == RELEASE_SHA,
                "Physical September member or scope extent differs")
    return rows


def source_records(raw_path, catalogue, selected, doi, mappings):
    records = defaultdict(list)
    with closing(sqlite3.connect(":memory:")) as db:
        load_catalog(db, catalogue, CATALOG_SHA)
        db.row_factory = sqlite3.Row
        expected = defaultdict(list)
        for line in db.execute("SELECT record_index, bacdive_id FROM records ORDER BY record_index"):
            if line["bacdive_id"] in selected:
                expected[line["bacdive_id"]].append(line["record_index"])
        for index, record in iter_records(raw_path):
            strain = record["General"]["BacDive-ID"]
            if strain not in selected:
                continue
            mentions = record_dois(db, index)
            fields = field_rows(record, index, {"all_record_doi_mentions": mentions}, doi, mappings)
            for group in fields.values():
                for field in group:
                    item = raw_value(record, index, field["observation_pointer"])
                    field["raw_metabolite"] = item.get("metabolite")
                    field["raw_chebi_id"] = item["Chebi-ID"]
                    field["source_item_sha256"] = sha(canonical(item))
                    field["matched_references"] = [
                        {"pointer": ptr, "raw_id": ref["@id"], "raw_doi_or_url": ref.get("doi/url"),
                         "same_item_pmid": ref.get("pubmed")}
                        for ptr in field["matched_doi_items"] for ref in [raw_value(record, index, ptr)]]
            records[strain].append((index, mentions, fields))
        for strain in selected:
            require([r[0] for r in records[strain]] == expected[strain], "Raw/catalogue records differ")
    return records


def enrich(args, rows, doi):
    props = args.properties.read_bytes()
    require(sha(props) == PINS["properties"], "Property mapping differs")
    mappings = predicate_map(props)
    subjects = {r["edge"]["subject"] for r in rows}
    ids = {s: int(m[1]) for s in subjects if (m := STRAIN.fullmatch(s.encode()))}
    records = source_records(args.raw, args.catalogue, set(ids.values()), doi, mappings)
    nodes = defaultdict(list)
    for line, digest, node in scan_table(args.nodes, PINS["nodes"], subjects | {args.chemical}):
        nodes[node["id"]].append({"physical_line": line, "row_sha256": digest,
                                  "name": node["name"], "category": node["category"]})
    producer = defaultdict(list)
    for line, digest, row in scan_table(args.producer, PINS["producer"], subjects):
        producer[key(row)].append({"physical_line": line, "row_sha256": digest})
    for r in rows:
        edge = r["edge"]
        r["subject_nodes"] = nodes[edge["subject"]]
        r["object_nodes"] = nodes[edge["object"]]
        r["producer_rows"] = producer[key(edge)]
        source = records.get(ids.get(edge["subject"]), [])
        r["record_resolution"] = {0: "missing", 1: "unique"}.get(len(source), "ambiguous")
        r["raw_records"] = [{"record_index": index, "doi_mentions": mentions,
                             "fields": fields.get((edge["predicate"], edge["object"]), [])}
                            for index, mentions, fields in source]


def field_counts(rows):
    any_match = unique_match = 0
    for row in rows:
        if row["record_resolution"] != "unique":
            continue
        record, = row["raw_records"]
        fields = record["fields"]
        any_match += any(field["matched_doi_items"] for field in fields)
        if len(fields) == 1:
            field, = fields
            matched = field["matched_doi_items"]
            unique_match += (len(matched) == 1 and not field["ambiguous_or_missing_reference"]
                             and field["candidate_reference_items"] == [matched])
    return {"unique_record_with_any_field_doi_match": any_match,
            "unique_record_and_field_doi_matches": unique_match}


def report(rows, doi, chemical, phase):
    return {"phase": phase, "doi": doi, "chemical": chemical, "input_sha256": INPUTS,
            "rows": rows, "eligible": sum(r["eligible"] for r in rows),
            "excluded": sum(not r["eligible"] for r in rows),
            "predicate_counts": dict(Counter(r["edge"]["predicate"] for r in rows)),
            "unique_producer_matches": sum(len(r["producer_rows"]) == 1 for r in rows),
            **field_counts(rows),
            "new_assessments": 0, "new_formal_credits": 0}


def run(args):
    doi = args.doi.lower()
    require(doi.isascii() and re.fullmatch(r"10\.[0-9]{4,9}/[^\s|]+", doi), "Expected one DOI key")
    require(re.fullmatch(r"CHEBI:[1-9][0-9]*", args.chemical), "Expected exact CHEBI identifier")
    previous = None
    if args.canary is not None:
        previous = private_read(args.canary)
        require(sha(previous) == args.canary_sha256, "Accepted canary digest differs")
    mask, first, last, manifest = eligibility(args.scope, None)
    require(first <= args.ordinal <= last, "Canary outside physical scope")
    rows = selected_originals(args.edges, mask, first, last, manifest, doi, args.chemical,
                              args.ordinal if previous is None else None)
    pilot = [r for r in rows if r["ordinal"] == args.ordinal]
    require(len(pilot) == 1 and pilot[0]["eligible"], "Expected an eligible pilot in the selected population")
    enrich(args, rows, doi)
    sample = canonical(report(pilot, doi, args.chemical, "canary"))
    data = sample
    if previous is not None:
        require(previous == sample, "Complete reconstructed canary differs")
        result = report(rows, doi, args.chemical, "full")
        result["canary_sha256"] = sha(sample)
        data = canonical(result)
    save_once(args.out, data)
    require(private_read(args.out) == data, "Private readback failed")
    print(sha(data), json.loads(data)["eligible"], "eligible")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("scope", "edges", "nodes", "producer", "raw", "catalogue", "properties", "out"):
        ap.add_argument("--" + name, type=Path, required=True)
    ap.add_argument("--doi", required=True)
    ap.add_argument("--chemical", required=True)
    ap.add_argument("--ordinal", required=True, type=int)
    ap.add_argument("--canary", type=Path)
    ap.add_argument("--canary-sha256")
    options = ap.parse_args()
    require(bool(options.canary) == bool(options.canary_sha256), "Supply the accepted pilot file and digest together")
    run(options)

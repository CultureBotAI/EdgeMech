"""Project one LPSN GSS species-to-genus assertion for private review, 2026-12-12.

A pinned local config names the September files, positive physical lookup and
current exclusion tables. Keep case evidence and operator screening separate.
"""

import argparse
import csv
import io
import json
import os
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
from project_lpsn_collection_original_20261211 import WRITER_SHA, selected_record

RANK_FIELDS = ("genus_name", "sp_epithet", "subsp_epithet")


def rank_parents(data, source_ids):
    require(len(source_ids) == len(set(source_ids)) == 2, "Two distinct LPSN identifiers required")
    reader = csv.DictReader(io.StringIO(data.decode(), newline=""))
    selected = [selected_record(data, rid) for rid in source_ids]
    keys = []
    for row in selected:
        del row["fields"]["nomenclatural_type"]
        keys.append(tuple(row["fields"][c].strip() for c in RANK_FIELDS))
    child, parent = keys
    require(child[0] and child[1] and not child[2] and parent == (child[0], "", ""),
            "Expected corresponding species/genus rank keys")
    name_counts = dict.fromkeys(keys, 0)
    for record in reader:
        key = tuple(record[c].strip() for c in RANK_FIELDS)
        if key in name_counts and record["record_no"].strip():
            name_counts[key] += 1
    require(all(n == 1 for n in name_counts.values()), "Ambiguous species/genus rank key")
    return selected


def registry_projection(records, native):
    result = []
    for record, row, rank in zip(records, native, ("species", "genus"), strict=True):
        fields = row["fields"]
        name = " ".join(fields[k].strip() for k in RANK_FIELDS if fields[k].strip())
        require(type(record["id"]) is int and str(record["id"]) == fields["record_no"]
                and record["category"] == rank and record["full_name"] == name, "Different registry endpoint")
        require(record["ijsem_list_kind"] == "Approved Lists" and record["ijsem_list_text"] == fields["reference"],
                "Different enclosing list citation")
        result.append({k: record[k] for k in ("id", "category", "full_name", "lpsn_parent_id", "publication_text",
                       "publication_kind", "publication_doi", "publication_pmid", "ijsem_list_text", "ijsem_list_kind",
                       "ijsem_list_doi") if k in record})
    require(type(result[0]["lpsn_parent_id"]) is int and result[0]["lpsn_parent_id"] == result[1]["id"],
            "Different registry parent field")
    return result


def run(config, pin, out):
    cfg = json.loads(checked(config, pin))
    base = Path(cfg["kg_data"])

    def source(name):
        path, sha = cfg["inputs"][name]
        return checked(Path(path), sha)

    def save(name, data):
        publish(out / name, data, allow_identical=True)

    (case,) = json.loads(source("physical"))["rows"]
    ordinal = case["ordinal"]
    require(type(ordinal) is int and case["eligible"] is True and all(case[k] is False for k in
            ("historical_overlap", "frozen_overlap", "already_observed")), "Different physical or eligibility state")
    manifest = json.loads(checked(base / "merged/20260929/manifest.json", RELEASE))
    merged = base / "merged/20260929"
    header, selected = select_lines(merged / "merged-kg_edges.tsv", MEMBER, {ordinal})
    line = selected[ordinal]
    require(checked_identity(ordinal, line) == (case["occurrence_id"], case["row_sha256"]), "Release identity differs")
    edge = as_fields(header, line)
    require(edge["primary_knowledge_source"] == "infores:lpsn" and edge["predicate"] == "biolink:subclass_of"
            and edge["relation"] == "rdfs:subClassOf" and edge["publications"] == "", "Release source or relation differs")
    ids = [edge[k] for k in ("subject", "object")]
    require(all(i.startswith("lpsn:") and i[5:].isascii() and i[5:].isdigit() for i in ids), "Invalid LPSN ID")
    final = json.loads(source("finalization"))
    require(final["source"] == "lpsn", "Different finalized source")
    n = cfg["producer_line"]
    producer = final["members"]["edges.tsv"]["sha256"]
    ph, prows = select_lines(base / "transformed/lpsn/edges.tsv", producer, {n - 1})
    prow = prows[n - 1]
    require(all(edge[k] == v for k, v in as_fields(ph, prow).items()), "Producer row differs")
    native = rank_parents(source("gss_csv"), [i[5:] for i in ids])
    archives = [json.loads(source(key)) for key in ("species_registry", "genus_registry")]
    registry = registry_projection(archives, native)
    nodes_pin = manifest["members"]["merged-kg_nodes.tsv"]["sha256"]
    node_lines = cfg["endpoint_lines"]
    nh, nrows = select_lines(merged / "merged-kg_nodes.tsv", nodes_pin, {i - 1 for i in node_lines})
    nodes = []
    for nid, item, i in zip(ids, native, node_lines, strict=True):
        row = nrows[i - 1]
        node = as_fields(nh, row)
        require(node["id"] == nid and node["category"] == "biolink:OrganismTaxon"
                and node["name"] == " ".join(item["fields"][k].strip() for k in RANK_FIELDS if item["fields"][k].strip()),
                "Endpoint and native rank name differ")
        nodes.append({"id": nid, "label": node["name"], "category": node["category"], "line": i, "row_sha256": digest(row)})
    coverage = json.loads(source("coverage"))
    (group,) = [g for g in coverage["groups"] if (g["source"], g["predicate"]) == (edge["primary_knowledge_source"], edge["predicate"])]
    require(type(group["authored"]) is int and group["authored"] == 0, "Source/predicate is already authored")
    for key in ("census", "exclusions", "supplemental", "holds"):
        require(str(ordinal) not in {line.split("\t")[0] for line in source(key).decode().splitlines()}, "Prior case or exclusion")
    writer = source("writer")
    require(digest(writer) == WRITER_SHA, "Different archived hierarchy writer")
    lines = writer.decode().splitlines()
    ranges = [(448, 455), (527, 546), (548, 565), (567, 584), (635, 659)]
    excerpts = [{"first_line": a, "last_line": b, "text": "\n".join(lines[a-1:b])} for a, b in ranges]
    save("neutral/RELEASE.tsv", header + line)
    save("neutral/PRODUCER.tsv", ph + prow)
    save("neutral/GSS-RANK-ROWS.json", json_bytes({"file": "lpsn_gss.csv", "sha256": cfg["inputs"]["gss_csv"][1],
                                                  "species": native[0], "genus": native[1]}))
    save("neutral/ENDPOINTS.json", json_bytes(nodes))
    save("neutral/WRITER.json", json_bytes({"module": "kg_microbe/transform_utils/lpsn/lpsn.py",
         "revision": "1408e7099d039026d7611c240938d8e177753406", "sha256": WRITER_SHA, "excerpts": excerpts,
         "release_revision": manifest["provenance"]["commit"], "producer_line": n, "producer_row_sha256": digest(prow),
         "producer_member_sha256": producer, "release_member_sha256": MEMBER, "nodes_member_sha256": nodes_pin}))
    save("neutral/REGISTRY.json", json_bytes({"records": registry, "species_parent_pointer": "/lpsn_parent_id",
        "source_sha256": [cfg["inputs"][k][1] for k in ("species_registry", "genus_registry")]}))
    save("operator/CONTROL.json", json_bytes({"input_manifest_sha256": pin, "physical": case, "group": group,
                                              "new_scientific_assessments": 0}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    run(args.config, args.sha256, args.out)

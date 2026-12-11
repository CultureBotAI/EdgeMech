"""Prepare one private compiled continuous-summary case, December 11, 2026.

Use a pinned configuration of previously identified physical and native positions.
Write the selected summary, release and producer rows, endpoint metadata, and
retained writer excerpts. Keep identification and group controls in a separate file.
"""

import argparse
import gzip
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


def compiled_item(data, taxon, synonym):
    records = []
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as archive:
        for line, raw in enumerate(archive, 1):
            if taxon.encode() not in raw:
                continue
            parsed = json.loads(raw)
            if parsed["tax_name"] == taxon:
                records.append((line, digest(raw), parsed))
    require(len(records) == 1, "Ambiguous or absent species source record")
    line, sha, record = records[0]
    items = [(i, s) for i, s in enumerate(record["summaries"]) if s["name"] == synonym]
    require(len(items) == 1, "Ambiguous or absent native summary")
    i, item = items[0]
    require(set(item) == {"name", "is_discrete", "majority_label", "num_observations",
                          "unique_databases", "percentages"} and item["is_discrete"] is False
            and type(item["percentages"]) is dict and not item["percentages"]
            and type(item["majority_label"]) is str and item["majority_label"].startswith("Median: ")
            and all(type(item[k]) is int and item[k] > 0 for k in ("num_observations", "unique_databases")),
            "Expected one continuous summary with an empty discrete distribution")
    return {"tax_name": taxon, "physical_jsonl_line": line, "raw_line_sha256": sha,
            "summary_pointer": f"/summaries/{i}", "source_item": item}


def excerpts(data, ranges):
    rows = data.decode().splitlines()
    return [{"lines": [start, end], "text": "\n".join(rows[start-1:end])}
            for start, end in ranges]


def run(config, expected, out):
    cfg = json.loads(checked(config, expected))
    inputs = cfg["inputs"]

    def source(name):
        path, sha = inputs[name]
        return checked(Path(path), sha)

    def put(name, content):
        publish(out / name, content, allow_identical=True)

    (case,) = json.loads(source("physical_pilot"))["rows"]
    ordinal = case["ordinal"]
    require(type(ordinal) is int and case["eligible"] is True and all(case[k] is False for k in (
        "already_observed", "historical_overlap", "frozen_overlap")), "Physical eligibility differs")
    data = Path(cfg["kg_data"])
    manifest = json.loads(checked(data / "merged/20260929/manifest.json", RELEASE))
    head, selected = select_lines(data / "merged/20260929/merged-kg_edges.tsv", MEMBER, {ordinal})
    row = selected[ordinal]
    require(checked_identity(ordinal, row) == (case["occurrence_id"], case["row_sha256"]), "Physical identity changed")
    edge = as_fields(head, row)
    producer = json.loads(source("source_receipt"))["producers"]
    gtdb = producer["metatraits_gtdb"]
    member = gtdb["members"]["edges.tsv"]["sha256"]
    producer_line = cfg["producer_tsv_line"]
    h, rows = select_lines(data / "transformed/metatraits_gtdb/edges.tsv", member, {producer_line - 1})
    raw_edge = rows[producer_line - 1]
    emitted = as_fields(h, raw_edge)
    require(all(edge[k] == v for k, v in emitted.items()) and emitted["primary_knowledge_source"] == "infores:gtdb-metatraits"
            and emitted["predicate"] == "biolink:has_attribute" and emitted["has_percentage"] == "0.0"
            and all(emitted[k] == "" for k in ("value", "unit", "publications")), "Producer or emitted fields differ")
    ids = (edge["subject"], edge["object"])
    node_lines = cfg["node_tsv_lines"]
    nodes_sha = manifest["members"]["merged-kg_nodes.tsv"]["sha256"]
    nh, nodes = select_lines(data / "merged/20260929/merged-kg_nodes.tsv", nodes_sha, {n-1 for n in node_lines})
    points = []
    for n, identifier in zip(node_lines, ids, strict=True):
        node = as_fields(nh, nodes[n-1])
        require(node["id"] == identifier, "Endpoint row differs")
        points.append({**{k: node[k] for k in ("id", "name", "category")}, "physical_tsv_line": n,
                       "row_sha256": digest(nodes[n-1])})
    table = source("term_sheet").splitlines(keepends=True)
    (term,) = (as_fields(table[0], r) for r in table[1:] if r.split(b"\t", 1)[0].decode() == ids[1])
    require(term["label"] == points[1]["name"] and term["metatraits synonym"], "Term or source mapping differs")
    file = gtdb["rank_files"]["species"]
    require(gtdb["configured_names"] == [file["name"]] and file["extent"] == "logged_species_input",
            "Different historical species input or configuration")
    item = compiled_item(checked(data / "raw" / file["name"], file["sha256"]), points[0]["name"], term["metatraits synonym"])
    module = source("parent_module")
    submodule = source("gtdb_module")
    require(digest(module) == producer["metatraits"]["runtime_module_sha256"]
            and digest(submodule) == gtdb["runtime_module_sha256"], "Writer source and run receipt differ")
    groups = json.loads(source("coverage"))["groups"]
    (group,) = (r for r in groups if (r["source"], r["predicate"]) == (edge["primary_knowledge_source"], edge["predicate"]))
    require(type(group["authored"]) is int and group["authored"] == 0, "Source group already has an authored review")
    for key in ("current_census", "exclusions", "remaining_holds"):
        require(str(ordinal) not in {line.split("\t")[0] for line in source(key).decode().splitlines()},
                "Original already in the documented census, exclusion set or holds")
    put("neutral/RELEASE.tsv", head + row)
    put("neutral/PRODUCER.tsv", h + raw_edge)
    put("neutral/ENDPOINTS.json", json_bytes(points))
    put("neutral/SPECIES-SUMMARY.json", json_bytes({**item, "archive": file["name"], "archive_sha256": file["sha256"]}))
    put("neutral/TERM-MAPPING.json", json_bytes({k: term[k] for k in (
        "ID", "label", "definition", "definition source", "metatraits synonym", "MetaTraits synonym source")}))
    put("neutral/PRODUCER-SOURCE.json", json_bytes({
        "revision": json.loads(source("source_receipt"))["git_revision"], "species_config_sha256": digest(submodule),
        "species_config": excerpts(submodule, [(47, 53)]), "writer_sha256": digest(module),
        "column_order": excerpts(module, [(2401, 2412)]), "row_writer": excerpts(module, [(2794, 2797), (2805, 2811),
        (3013, 3025)]), "producer_tsv_line": producer_line, "producer_row_sha256": digest(raw_edge),
        "producer_member_sha256": member, "release_member_sha256": MEMBER, "nodes_member_sha256": nodes_sha}))
    put("operator/SOURCE-CONTROL.json", json_bytes({"physical": case, "source_group": group,
        "input_manifest_sha256": expected, "new_scientific_reviews": 0}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    run(args.config, args.sha256, args.out)

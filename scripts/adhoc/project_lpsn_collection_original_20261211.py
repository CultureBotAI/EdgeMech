"""Prepare one LPSN collection identifier packet from pinned local inputs, 2026-12-11.

Read an eligible release occurrence, its retained producer and the two LPSN
representations. Write selected catalogue fields and keep work roles separate.
"""

import argparse
import ast
import csv
import io
import json
import os
import re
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

WRITER_SHA = "b09362c3ef403bf01c17a56d7f21537dfa3c46b6fd5e6f0b0d713206ae6f6f0f"
RANGES = [(89, 97), (461, 472), (527, 546), (670, 706), (842, 870)]


def selected_record(data, record_no):
    # csv.reader tracks the physical end line even for quoted multiline entries.
    raw = io.BytesIO(data).readlines()
    reader = csv.reader(io.StringIO(data.decode(), newline=""))
    header = next(reader)
    require(len(set(header)) == len(header), "Repeated CSV field")
    selected = []
    start = reader.line_num + 1
    for values in reader:
        if values:
            row = dict(zip(header, values, strict=True))
            if row["record_no"].strip() == record_no:
                selected.append((start, reader.line_num, row))
        start = reader.line_num + 1
    require(len(selected) == 1, "Expected one complete GSS record for this registry ID")
    first, last, row = selected[0]
    content = b"".join(raw[first - 1:last])
    require(list(csv.reader(io.StringIO(content.decode(), newline=""))) == [list(row.values())],
            "Selected physical CSV record differs")
    return {"first_line": first, "last_line": last, "row_sha256": digest(content), "fields": {
        key: row[key] for key in ("record_no", "genus_name", "sp_epithet", "subsp_epithet",
                                  "nomenclatural_type", "reference")}}


def matcher_patterns(source):
    require(digest(source) == WRITER_SHA, "Unrecognized historical LPSN writer")
    assignments = [n for n in ast.parse(source).body if isinstance(n, ast.Assign) and len(n.targets) == 1
                   and isinstance(n.targets[0], ast.Name)]
    patterns = {}
    for node in assignments:
        key = node.targets[0].id
        if key in {"_TYPE_STRAIN_SPLIT", "_CULTURE_CODE"}:
            patterns[key] = re.compile(ast.literal_eval(node.value.args[0]))
    return patterns["_TYPE_STRAIN_SPLIT"], patterns["_CULTURE_CODE"]


def check_deposit(row, archive, ids, label, patterns):
    gss = row["fields"]
    rec = gss["record_no"]
    name = " ".join(v for v in (gss["genus_name"], gss["sp_epithet"]) if v)
    require(re.fullmatch(r"[1-9][0-9]*", rec) and ids[0] == "lpsn:" + rec
            and type(archive["id"]) is int and str(archive["id"]) == rec
            and archive["category"] == "species" and not gss["subsp_epithet"]
            and archive["full_name"] == name == label and gss["reference"]
            and gss["reference"] == archive["publication_text"], "Registry record or enclosing publication differs")
    split, match = patterns
    target = [(index, token) for index, field in enumerate(split.split(gss["nomenclatural_type"].strip()))
              for hit in match.finditer(field) if len(token := hit.group(0).strip()) > 3
              and ids[1] == "kgmicrobe.strain:" + token.replace(" ", "-").replace(":", "-")]
    require(len(target) == 1, "Absent or repeated literal deposit for released endpoint")
    index, token = target[0]
    deposits = archive["type_strain_names"]
    require(isinstance(deposits, list) and all(isinstance(item, str) for item in deposits),
            "Expected a list of literal deposit names")
    positions = [i for i, item in enumerate(deposits) if item == token]
    require(len(positions) == 1 and isinstance(archive["publication_doi"], str)
            and re.fullmatch(r"10\.[0-9]{4,9}/\S+", archive["publication_doi"])
            and type(archive["publication_pmid"]) is int and archive["publication_pmid"] > 0,
            "Corroborating deposit or taxon-level work identity differs")
    return {"matched_deposit": token, "GSS_split_position_zero_based": index,
            "archive_deposit_pointer": f"/type_strain_names/{positions[0]}",
            "enclosing_taxon_publication": {k: archive[k] for k in (
                "publication_text", "publication_doi", "publication_pmid", "publication_kind")},
            "separate_list": {k: archive.get(k) for k in ("ijsem_list_kind", "ijsem_list_doi")}}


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
            ("historical_overlap", "frozen_overlap", "already_observed")), "Different eligibility state")
    manifest = json.loads(checked(base / "merged/20260929/manifest.json", RELEASE))
    merged = base / "merged/20260929"
    header, selected = select_lines(merged / "merged-kg_edges.tsv", MEMBER, {ordinal})
    line = selected[ordinal]
    require(checked_identity(ordinal, line) == (case["occurrence_id"], case["row_sha256"]), "Release identity differs")
    edge = as_fields(header, line)
    require(edge["primary_knowledge_source"] == "infores:lpsn" and edge["predicate"] == "biolink:close_match"
            and edge["relation"] == "skos:closeMatch" and edge["publications"] == ""
            and edge["knowledge_level"] == "knowledge_assertion" and edge["agent_type"] == "manual_agent",
            "Expected a curated collection mapping")
    ids = [edge[k] for k in ("subject", "object")]
    final = json.loads(source("finalization"))
    require(final["source"] == "lpsn", "Different finalized source")
    n = cfg["producer_line"]
    producer = final["members"]["edges.tsv"]["sha256"]
    ph, prows = select_lines(base / "transformed/lpsn/edges.tsv", producer, {n - 1})
    prow = prows[n - 1]
    require(all(edge[k] == v for k, v in as_fields(ph, prow).items()), "Producer row differs")
    nodes_pin = manifest["members"]["merged-kg_nodes.tsv"]["sha256"]
    indices = cfg["endpoint_lines"]
    nh, nrows = select_lines(merged / "merged-kg_nodes.tsv", nodes_pin, {i - 1 for i in indices})
    nodes = []
    for nid, i in zip(ids, indices, strict=True):
        row = nrows[i - 1]
        node = as_fields(nh, row)
        require(node["id"] == nid and node["category"] == "biolink:OrganismTaxon", "Endpoint differs")
        nodes.append({"id": nid, "label": node["name"], "category": node["category"], "line": i, "row_sha256": digest(row)})
    writer = source("writer")
    gss = selected_record(source("gss_csv"), ids[0].removeprefix("lpsn:"))
    archive = json.loads(source("record"))
    roles = check_deposit(gss, archive, ids, nodes[0]["label"], matcher_patterns(writer))
    require(roles["matched_deposit"] == nodes[1]["label"], "Different deposit endpoint label")
    coverage = json.loads(source("coverage"))
    (group,) = [g for g in coverage["groups"] if (g["source"], g["predicate"]) == (edge["primary_knowledge_source"], edge["predicate"])]
    for key in ("census", "exclusions", "supplemental", "holds"):
        require(str(ordinal) not in {r.split("\t")[0] for r in source(key).decode().splitlines()}, "Prior case or exclusion")
    excerpts = [{"first": a, "last": b, "text": "\n".join(writer.decode().splitlines()[a-1:b])} for a, b in RANGES]
    save("neutral/RELEASE.tsv", header + line)
    save("neutral/PRODUCER.tsv", ph + prow)
    save("neutral/ENDPOINTS.json", json_bytes(nodes))
    save("neutral/GSS.json", json_bytes({**gss, "file": "lpsn_gss.csv", "sha256": cfg["inputs"]["gss_csv"][1]}))
    save("neutral/REGISTRY.json", json_bytes({"id": archive["id"], "full_name": archive["full_name"],
         "archive_sha256": cfg["inputs"]["record"][1], "type_strain_names": archive["type_strain_names"], **roles}))
    save("neutral/PRODUCER-SOURCE.json", json_bytes({"module": "kg_microbe/transform_utils/lpsn/lpsn.py",
         "revision": "1408e7099d039026d7611c240938d8e177753406", "module_sha256": WRITER_SHA, "excerpts": excerpts,
         "release_revision": manifest["provenance"]["commit"], "producer_line": n, "producer_row_sha256": digest(prow),
         "producer_member_sha256": producer, "release_member_sha256": MEMBER, "nodes_member_sha256": nodes_pin}))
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

"""Trace the Lewin DOI and PMID to their September field and publication edges.

Inputs are the frozen raw, producer, release and coverage files. Write a private
pilot or full per-original source inventory for the #799 follow-up, 2026-12-10.
"""

import argparse
import json
from pathlib import Path

import nonblind_six_axis_coverage_20261209 as scope
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import save_once
from trace_sulfur_source_originals_20261210 import checked, matched_rows, next_unique_producer
from verify_bacdive_citation_sidecars_20261208 import RAW_SHA, iter_records

DOI = "10.1099/00221287-58-2-189"
PMID = "5360476"
DOI_NODE = "doi:" + DOI
PMID_NODE = "PMID:" + PMID
STRAIN = "kgmicrobe.strain:bacdive_5499"
PILOT = 6916420
PILOT_SHA = "a9b45b9bdbd093f26235639b7ae120de09b969b875f4e22e9ec835ade234ff1e"
INDEX = "a72decd6019160f681c6f79474ea0f815b3ab950b49fcc50ee55edf8ae2874de"
SOURCES = {
    "bacdive": "94ad93a5f610338a9eaf6df4cfd5114779e54d9b9a82197fd9b029c94f3e0591",
    "lpsn_api": "a632b41cd360b31e2104496d249ba872426e27b406c79e528823a620f85ad339",
}


def citation_role(edge):
    if (edge["primary_knowledge_source"] == "infores:bacdive" and edge["subject"] == STRAIN
            and edge["predicate"] == "METPO:2000002"
            and DOI_NODE in edge["publications"].split("|")):
        return "strain_assimilation_field"
    if (edge["primary_knowledge_source"] == "infores:lpsn" and edge["subject"].startswith("lpsn:")
            and edge["predicate"] == "biolink:close_match"
            and edge["object"] in (DOI_NODE, PMID_NODE)):
        return "lpsn_publication_endpoint"
    raise ValueError("Unexpected use of the selected DOI or PMID in a physical row")


def strain_fields(data):
    matches = [(i, record) for i, record in iter_records(data / "raw/bacdive_strains.json")
               if record["General"]["BacDive-ID"] == 5499]
    (index, record), = matches
    (ref_index, ref), = ((i, r) for i, r in enumerate(record["Reference"])
                         if r.get("doi/url") == DOI and str(r.get("pubmed")) == PMID)
    scope.require((index, ref_index, ref["@id"]) == (5295, 4, 43379), "Wrong citation item")
    uses = record["Physiology and metabolism"]["metabolite utilization"]
    fields = {}
    for i, value in enumerate(uses):
        if value.get("@ref") == ref["@id"]:
            key = "CHEBI:" + str(value["Chebi-ID"])
            scope.require(key not in fields and value.get("kind of utilization tested") == "assimilation"
                          and value.get("utilization activity") == "+", "Ambiguous field join")
            fields[key] = {"field_index": i, "value": value}
    scope.require(len(fields) == 5, "Unexpected number of fields")
    return {"record_index": index, "reference_index": ref_index, "reference": ref}, fields


def trace(data, root, expand):
    release = data / "merged/20260929"
    members = json.loads(checked(release / "manifest.json", scope.MANIFEST))["members"]
    tokens = [DOI_NODE.encode(), PMID_NODE.encode()]
    edges = [(n - 1, sha, edge, citation_role(edge))
             for n, sha, edge in matched_rows(release / scope.MEMBER, scope.MEMBER_SHA, tokens)
             if edge["object"] in (DOI_NODE, PMID_NODE) or DOI_NODE in edge["publications"].split("|")
             or PMID_NODE in edge["publications"].split("|")]
    strain_edges = [edge for _, _, edge, role in edges if role == "strain_assimilation_field"]
    endpoint_edges = [edge for _, _, edge, role in edges if role == "lpsn_publication_endpoint"]
    taxa = {edge["subject"] for edge in endpoint_edges}
    scope.require(len(strain_edges) == 5 and len(endpoint_edges) == 14 and len(taxa) == 7
                  and {(e["subject"], e["object"]) for e in endpoint_edges}
                  == {(taxon, node) for taxon in taxa for node in (DOI_NODE, PMID_NODE)}, "Release population differs")
    selected = edges if expand else [row for row in edges if row[0] == PILOT]
    scope.require(any(n == PILOT and e["object"] == "CHEBI:85146" for n, _, e, _ in selected), "Pilot mismatch")
    record, fields = strain_fields(data)
    scope.require(set(fields) == {e["object"] for e in strain_edges}, "Metabolites differ from the release")
    source_names = {"bacdive"} | ({"lpsn_api"} if expand else set())
    producers = {name: list(matched_rows(data / "transformed" / name / "edges.tsv", SOURCES[name], tokens))
                 for name in sorted(source_names)}
    ids = {edge[key] for _, _, edge, _ in selected for key in ("subject", "predicate", "object")}
    node_member = "merged-kg_nodes.tsv"
    nodes = {row["id"]: {"name": row["name"], "category": row["category"], "physical_line": n, "row_sha256": sha}
             for n, sha, row in matched_rows(release / node_member, members[node_member]["sha256"],
                                             [x.encode() + b"\t" for x in ids]) if row["id"] in ids}
    historical = scope.historical_pairs(root)
    frozen = set(checked(root / scope.FROZEN, scope.FROZEN_SHA).decode().splitlines())
    authored = json.loads(checked(root / "authored-task65-citations-191-20261210/final-724/index-191.json", INDEX))
    known = {r["ordinal"]: r for r in authored["rows"]}
    scope.require(len(known) == 191 and len(frozen) == 10, "Incomplete comparison sets")
    scope_dir = root / "selected-review-scope-v1"
    bitmap = json.loads(checked(scope_dir / "selected-scope-manifest.json", scope.SCOPE))
    results = []
    for ordinal, sha, edge, role in selected:
        source = "bacdive" if role == "strain_assimilation_field" else "lpsn_api"
        line, producer_sha, _ = next_unique_producer(producers[source], edge)
        ident = occurrence_id(manifest_sha256=scope.MANIFEST, member=scope.MEMBER, member_sha256=scope.MEMBER_SHA,
                              row_number=ordinal, row_sha256=sha)
        if ordinal in known:
            scope.require((known[ordinal]["occurrence_id"], known[ordinal]["row_sha256"]) == (ident, sha),
                          "Authored index refers to another physical row")
        if ordinal in historical:
            scope.require(historical[ordinal] == ident, "Historical index refers to another physical row")
        results.append({"ordinal": ordinal, "occurrence_id": ident, "row_sha256": sha, "edge": edge, "role": role,
                        "eligible": scope.eligible(scope_dir, bitmap, ordinal), "in_historical_488": ordinal in historical,
                        "in_authored_191": ordinal in known, "in_frozen_ten": ident in frozen,
                        "producer": {"source": source, "member_sha256": SOURCES[source], "physical_line": line,
                                     "row_sha256": producer_sha},
                        "nodes": {k: nodes.get(edge[k]) for k in ("subject", "predicate", "object")},
                        "raw_field": fields[edge["object"]] if source == "bacdive" else None})
    return {"release_manifest_sha256": scope.MANIFEST, "edge_member_sha256": scope.MEMBER_SHA,
            "node_member_sha256": members[node_member]["sha256"], "raw_sha256": RAW_SHA,
            "authored_index_sha256": INDEX, "strain_reference": record, "rows": results, "scientific_reviews_added": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "root", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--verified-pilot", type=Path)
    args = parser.parse_args()
    saved = None
    if args.verified_pilot is not None:
        pilot_bytes = checked(args.verified_pilot, PILOT_SHA)
        scope.private_readback(args.verified_pilot, pilot_bytes)
        saved = json.loads(pilot_bytes)
    result = trace(args.data, args.root, saved is not None)
    if saved is not None:
        pilot = {**result, "rows": [r for r in result["rows"] if r["ordinal"] == PILOT]}
        scope.require(pilot == saved, "Pilot differs from expanded result")
    raw = (json.dumps(result, sort_keys=True, indent=2) + "\n").encode()
    save_once(args.out, raw)
    scope.private_readback(args.out, raw)


if __name__ == "__main__":
    main()

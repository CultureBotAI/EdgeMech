"""Compare all producers' eligible signed Gram assertions using #616's two model authorities.

2026-12-10. Inputs are frozen release members, exact scope masks, one enrolled source
lookup and the #616 private result. Output is a private per-occurrence structural audit.
"""

import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

import compare_signed_gram_models_20261210 as gram
from count_metatraits_accession_endpoints_20261209 import authenticated_json, require
from intersect_bacdive_review_scope_20261209 import SCOPE, SCOPE_REPLAY, eligibility
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import save_once

LOOKUP = "fdc562743afc7da1eda4739f8476cebfbf9219d427da83f4c218b2feb7935bb2"
ENDPOINTS = "b332912a96122a9c447f706eead6bf249cfd72b3eddf645f688f9128c4ce3132"
BACDIVE = "abe5889f836c554a3912c523179acae2bc4333f15e0df5bac0aa088ce2d52eb1"
EDGE = "merged-kg_edges.tsv"
NODE = "merged-kg_nodes.tsv"
PRED = "biolink:has_phenotype"
MODES = ("strict", "project")
SIDES = ("subject", "object")


def selected_edges(directory, members, mask, ordinal=None):
    selected = []
    excluded = Counter()
    for n, raw in gram.member_rows(directory, EDGE, members[EDGE],
                                  [b"subject", b"predicate", b"object", b"relation", b"primary_knowledge_source"]):
        if ordinal is not None and n != ordinal:
            continue
        if b"\tbiolink:has_phenotype\tMETPO:100069" not in raw:
            continue
        subject, pred, term, relation, source, _ = raw.split(b"\t", 5)
        term = term.decode()
        if pred != gram.PREDICATE or term not in gram.SIGNED:
            continue
        source = source.decode()
        if not mask[n - 1]:
            excluded[source, gram.SIGNED[term]] += 1
            continue
        digest = gram.sha(raw)
        ident = occurrence_id(manifest_sha256=gram.MANIFEST, member=EDGE, member_sha256=members[EDGE]["sha256"],
                              row_number=n, row_sha256=digest)
        selected.append({"ordinal": n, "occurrence_id": ident, "row_sha256": digest,
                         "subject": subject.decode(), "predicate": PRED, "object": term,
                         "relation": relation.decode(), "primary_knowledge_source": source})
    return selected, excluded


def verify_original(row, nodes, sample, endpoint_sample):
    require((row["occurrence_id"], row["row_sha256"], row["ordinal"]) ==
            (sample["occurrence_id"], sample["row_sha256"], sample["ordinal"]), "Different original occurrence")
    observed = endpoint_sample["matches_by_id"]
    require(set(observed) == {row["subject"], row["object"]}, "Different original endpoints")
    for identifier, records in observed.items():
        expected = [(r["physical_line"] - 1, r["row_sha256"], r["fields"]["category"].split("|")) for r in records]
        measured = [(r["node_ordinal"], r["row_sha256"], r["categories"]) for r in nodes[identifier]]
        require(measured == expected, "Original endpoint identity or categories changed")


def projection(rows, nodes, excluded, pins, model, house):
    types = gram.biolink_types(model)
    slot = model["slots"]["has phenotype"]
    counts, node_counts = Counter(), Counter()
    outcomes, selected_nodes = {}, {}
    for row in rows:
        result = gram.classify(row, nodes, types, slot, house)
        key = "|".join(result[side][mode] for mode in MODES for side in SIDES)
        row["model_result"] = key
        outcomes[key] = result
        group = (row["primary_knowledge_source"], gram.SIGNED[row["object"]])
        counts[*group, key] += 1
        for side in SIDES:
            identifier = row[side]
            matches = nodes.get(identifier, [])
            selected_nodes[identifier] = matches
            status = "unique" if len(matches) == 1 else ("multiple" if matches else "missing")
            node_counts[*group, side, status] += 1
    return {"inputs": pins, "slot": {k: slot[k] for k in ("domain", "range", "is_a", "exact_mappings")},
            "eligible_originals": len(rows), "model_results": outcomes,
            "by_producer_sign": [{"source": src, "sign": sign, "model_result": key, "originals": value}
                                 for (src, sign, key), value in sorted(counts.items())],
            "endpoint_resolution": [{"source": src, "sign": sign, "side": side, "status": state, "originals": value}
                                    for (src, sign, side, state), value in sorted(node_counts.items())],
            "excluded": [{"source": src, "sign": sign, "originals": value}
                         for (src, sign), value in sorted(excluded.items())],
            "nodes": selected_nodes, "occurrences": rows, "individual_assessments_added": 0,
            "calibration_admissions_added": 0, "production_admissions_added": 0}


def compare_bacdive(rows, old):
    expected = {r["occurrence_id"]: r["model_result"] for r in old["occurrences"] if r["signed"]}
    current = {r["occurrence_id"]: r["model_result"] for r in rows if r["primary_knowledge_source"] == "infores:bacdive"}
    require(len(expected) == old["signed_occurrences"] and expected == current, "BacDive #616 membership/outcome changed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("kg", "release-base", "scope", "lookup", "endpoint-lookup", "bacdive", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--verified-canary", type=Path)
    a = parser.parse_args()
    directory = a.kg / "data/merged/20260929"
    manifest = authenticated_json(directory / "manifest.json", gram.MANIFEST)
    members = manifest["members"]
    lookup = authenticated_json(a.lookup, LOOKUP)
    endpoints = authenticated_json(a.endpoint_lookup, ENDPOINTS)
    require(lookup["scope_disposition"] == "eligible" and lookup["scope_manifest_sha256"] == SCOPE
            and lookup["release_manifest_sha256"] == endpoints["manifest_sha256"] == gram.MANIFEST
            and lookup["edge_member_sha256"] == members[EDGE]["sha256"]
            and endpoints["member_sha256"] == members[NODE]["sha256"], "Mismatched canary authorities")
    old = json.loads(gzip.decompress(gram.checked(a.bacdive, BACDIVE)))
    mask, first, last, scope = eligibility(a.scope, None)
    require((first, last) == (1, members[EDGE]["rows"]) and scope["release_manifest_sha256"] == gram.MANIFEST
            and scope["edge_member_sha256"] == members[EDGE]["sha256"], "Scope belongs to a different release")
    model, house = gram.model_inputs(a.kg, a.release_base, manifest["provenance"]["repository_schema"])
    pins = {"release_manifest": gram.MANIFEST, "edge_member": members[EDGE]["sha256"],
            "node_member": members[NODE]["sha256"], "selected_scope": SCOPE, "scope_replay": SCOPE_REPLAY,
            "schema": manifest["provenance"]["repository_schema"], "project_policy": gram.POLICY,
            "project_checker": gram.CHECKER, "canary_lookup": LOOKUP, "canary_endpoints": ENDPOINTS, "bacdive_616": BACDIVE}
    previous = gram.private_read(a.verified_canary) if a.verified_canary else None
    ordinal = lookup["ordinal"]
    rows, excluded = selected_edges(directory, members, mask, None if previous is not None else ordinal)
    nodes = gram.endpoint_rows(directory, members, rows)
    canary_rows = [row for row in rows if row["ordinal"] == ordinal]
    require(len(canary_rows) == 1, "Missing eligible selected original")
    verify_original(canary_rows[0], nodes, lookup, endpoints)
    result = projection(canary_rows, nodes, {}, pins, model, house)
    if previous is not None:
        require(gram.packed(result) == previous, "Complete earlier canary differs")
        result = projection(rows, nodes, excluded, pins, model, house)
        compare_bacdive(rows, old)
    payload = gram.packed(result)
    save_once(a.output, payload)
    require(gram.private_read(a.output) == payload, "Saved audit bytes changed")
    print(gram.sha(payload), result["eligible_originals"])


if __name__ == "__main__":
    main()

"""Count the two native ammonification predicates and check their object categories.

December 10, 2026. Inputs are September release TSVs, original eligibility and pinned
KG/METPO/Biolink sources. The output contains a public aggregate and one original.
"""

import argparse
import ast
import json
from collections import Counter
from pathlib import Path

import compare_signed_gram_models_20261210 as gram
from count_metatraits_accession_endpoints_20261209 import authenticated_json, require
from intersect_bacdive_review_scope_20261209 import SCOPE, SCOPE_REPLAY, eligibility
from kg_microbe_curation.identity import occurrence_id
from prepare_bacdive_citation_20261208 import encoded, save_once

EDGE, NODE = "merged-kg_edges.tsv", "merged-kg_nodes.tsv"
PILOT = 7900
PILOT_ROW = "82d9ea0872d48a9c2cdb120cc4bd96c8dd00eb9d6a0424c7ca971682a87ad02c"
PILOT_RECEIPT = "0156e1b3749c296831fa87df0923994b9c975d92dfe93cdc2ee62adebf051d18"
PREDICATES = {"METPO:2000603": "ammonifies", "METPO:2000604": "does not ammonify"}
WIRE = frozenset(p.encode() for p in PREDICATES)
NATIVE = "c1a260eacc20fb73c200a1f93ecba19c049ab24810074082d1caeccadeebdb00"
CONSTANTS = "c1c5fd66d8cdb1d897fc2e4a5eed7684c4fda13c90ce3041decde473faa59153"
RELATION = "RO:0002215"


def enrolled(scope, members):
    mask, first, last, authority = eligibility(scope, None)
    require(
        first == 1
        and last == members[EDGE]["rows"]
        and authority["release_manifest_sha256"] == gram.MANIFEST
        and authority["edge_member_sha256"] == members[EDGE]["sha256"],
        "Scope mismatch",
    )
    require(mask[PILOT - first], "Selected original is excluded")
    return mask


def declarations(kg, base, schema):
    model, _ = gram.model_inputs(kg, base, schema)
    slot = model["slots"]["capable of"]
    require(RELATION in slot["exact_mappings"] and slot["range"] == "occurrent", "Wrong RO mapping")
    [graph] = json.loads(gram.checked(kg / "data/raw/metpo.json", gram.METPO))["graphs"]
    prefix = "https://w3id.org/metpo/"
    names = {n["id"]: n.get("lbl") for n in graph["nodes"]}
    parent = prefix + "2000001"
    connections = {(e["sub"], e["pred"], e["obj"]) for e in graph["edges"]}
    [boundary] = [r for r in graph["domainRangeAxioms"] if r["predicateId"] == parent]
    native = ast.parse(gram.checked(base / "kg_microbe/utils/metpo_predicates.py", NATIVE))
    tables = {
        n.targets[0].id: n.value
        for n in native.body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and isinstance(n.value, ast.Dict)
    }
    mapping = ast.literal_eval(tables["METPO_TO_BIOLINK_PREDICATE"])
    relation_map = tables["PREDICATE_TO_RELATION"]
    [target] = [
        value
        for key, value in zip(relation_map.keys, relation_map.values, strict=True)
        if ast.literal_eval(key) == "biolink:capable_of"
    ]
    require(
        isinstance(target, ast.Name) and target.id == "BIOLOGICAL_PROCESS",
        "Unexpected KG relation projection",
    )
    constants_source = ast.parse(
        gram.checked(base / "kg_microbe/transform_utils/constants.py", CONSTANTS)
    )
    [actual] = [
        ast.literal_eval(n.value)
        for n in constants_source.body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id == target.id
    ]
    require(actual == RELATION, "KG qualifier differs from the observed RO mapping")
    for curie, label in PREDICATES.items():
        uri = prefix + curie.split(":")[1]
        require(
            names[uri] == label
            and (uri, "subPropertyOf", parent) in connections
            and mapping[curie] == "biolink:capable_of",
            "Native predicate authority differs",
        )
    domains = [names[i] for i in boundary["domainClassIds"]]
    ranges = [names[i] for i in boundary["rangeClassIds"]]
    require(
        domains == ["microbe"] and ranges == ["chemical entity"], "Native parent boundary differs"
    )
    return gram.biolink_types(model), {
        "metpo_release": graph["meta"]["version"],
        "native_predicates": PREDICATES,
        "native_parent": "METPO:2000001",
        "native_parent_label": names[parent],
        "native_parent_domain": domains,
        "native_parent_range": ranges,
        "biolink_version": model["version"],
        "kg_lookup": "biolink:capable_of",
        "biolink_slot_domain": slot["domain"],
        "biolink_slot_range": slot["range"],
        "biolink_exact_mappings": slot["exact_mappings"],
    }


def select(directory, members, mask, full):
    selected, excluded = [], Counter()
    for n, raw in gram.member_rows(
        directory,
        EDGE,
        members[EDGE],
        [b"subject", b"predicate", b"object", b"relation", b"primary_knowledge_source"],
    ):
        if (not full and n != PILOT) or b"\tMETPO:200060" not in raw:
            continue
        subject, pred, obj, relation, source, _ = raw.split(b"\t", 5)
        if pred not in WIRE:
            continue
        group = tuple(x.decode() for x in (pred, relation, source))
        if not mask[n - 1]:
            excluded[group] += 1
            continue
        selected.append(
            {
                "ordinal": n,
                "predicate": group[0],
                "relation": group[1],
                "source": group[2],
                "subject": subject.decode(),
                "object": obj.decode(),
                "row_sha256": gram.sha(raw),
            }
        )
    return selected, excluded


def endpoint(node_rows, classes, want):
    if len(node_rows) != 1:
        return ("missing" if not node_rows else "multiple"), (), ("unknown",) * len(want)
    categories = tuple(sorted(node_rows[0]["categories"]))
    return "unique", categories, tuple(gram.type_fit(categories, classes, t) for t in want)


def aggregate(rows, nodes, excluded, classes, authorities, pins):
    results = Counter()
    control = None
    for row in rows:
        subject = nodes.get(row["subject"], [])
        obj = nodes.get(row["object"], [])
        s_status, s_cats, (domain,) = endpoint(subject, classes, ["named thing"])
        o_status, o_cats, (occurrent, chemical) = endpoint(
            obj, classes, ["occurrent", "chemical entity"]
        )
        relation_domain = domain if row["relation"] == RELATION else "not_applicable"
        relation_range = occurrent if row["relation"] == RELATION else "not_applicable"
        results[
            row["predicate"],
            row["relation"],
            row["source"],
            s_status,
            s_cats,
            o_status,
            o_cats,
            occurrent,
            chemical,
            relation_domain,
            relation_range,
        ] += 1
        if row["ordinal"] == PILOT:
            require(
                row["row_sha256"] == PILOT_ROW
                and row["subject"] == "NCBITaxon:100"
                and row["object"] == "CHEBI:16301"
                and row["predicate"] == "METPO:2000604"
                and row["relation"] == RELATION
                and row["source"] == "infores:metatraits",
                "Wrong canary",
            )
            control = {
                **row,
                "physical_line": PILOT + 1,
                "eligible": True,
                "subject_rows": subject,
                "object_rows": obj,
                "strict_relation_domain": relation_domain,
                "strict_relation_range": relation_range,
                "chemical_target": chemical,
                "occurrence_id": occurrence_id(
                    manifest_sha256=gram.MANIFEST,
                    member=EDGE,
                    member_sha256=pins["edges"],
                    row_number=PILOT,
                    row_sha256=PILOT_ROW,
                ),
            }
    require(control is not None, "Missing real canary")
    keys = (
        "predicate",
        "relation",
        "source",
        "subject_resolution",
        "subject_categories",
        "object_resolution",
        "object_categories",
        "occurrent_target",
        "chemical_target",
        "strict_relation_domain",
        "strict_relation_range",
    )
    return {
        "sources": pins,
        "declarations": authorities,
        "canary": control,
        "eligible_occurrences": len(rows),
        "excluded_occurrences": sum(excluded.values()),
        "groups": [dict(zip(keys, k, strict=True), count=v) for k, v in sorted(results.items())],
        "excluded_groups": [
            {"predicate": p, "relation": r, "source": s, "count": v}
            for (p, r, s), v in sorted(excluded.items())
        ],
        "individual_scientific_reviews_added": 0,
        "formal_credits_added": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("kg", "release-base", "scope", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--verified-canary", type=Path)
    a = parser.parse_args()
    directory = a.kg / "data/merged/20260929"
    manifest = authenticated_json(directory / "manifest.json", gram.MANIFEST)
    members = manifest["members"]
    mask = enrolled(a.scope, members)
    classes, authorities = declarations(
        a.kg, a.release_base, manifest["provenance"]["repository_schema"]
    )
    pins = {
        "manifest": gram.MANIFEST,
        "edges": members[EDGE]["sha256"],
        "nodes": members[NODE]["sha256"],
        "scope": SCOPE,
        "scope_replay": SCOPE_REPLAY,
        "metpo": gram.METPO,
        "kg_predicate_map": NATIVE,
        "kg_clean_comparator": "1408e7099d039026d7611c240938d8e177753406",
        "biolink_schema": manifest["provenance"]["repository_schema"],
    }
    prior = gram.checked(a.verified_canary, PILOT_RECEIPT) if a.verified_canary else None
    rows, excluded = select(directory, members, mask, a.verified_canary is not None)
    nodes = gram.endpoint_rows(directory, members, rows)
    if prior is not None:
        pilot = aggregate(
            [r for r in rows if r["ordinal"] == PILOT], nodes, {}, classes, authorities, pins
        )
        require(prior == encoded(pilot), "Earlier complete canary differs")
    result = encoded(aggregate(rows, nodes, excluded, classes, authorities, pins))
    save_once(a.out, result)
    require(a.out.read_bytes() == result, "Saved output differs")
    print(gram.sha(result), len(rows))


if __name__ == "__main__":
    main()

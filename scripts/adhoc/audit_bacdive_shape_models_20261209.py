"""Check the two endpoints and relation for the frozen #345 BacDive cell-shape cohort, 2026-12-09.

Inputs: the KG-Microbe release and Git source, #345's full eligible inventory, native BMT environment.
Output: one private JSON file binding model diagnostics to original occurrences. No biological verdicts.
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from bacdive_shape_model_authorities_20261209 import (
    BASE,
    CHECKER_SHA,
    HELPER_SHA,
    POLICY_SHA,
    authorities,
    class_ancestry,
)
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_140893_shape_preparation_20261209 import checked, require, tsv_rows

INVENTORY = "a879ffe95d8b6452d6fb4e647c2d7fe6a9d2f3a4e1652c6e3fc291c382b13514"
RELEASE = "f585e55a616d3771f382c91c78713cb8d74812c7ba177576090ccd5f9e6654b2"
EDGE = "merged-kg_edges.tsv"
NODE = "merged-kg_nodes.tsv"
HISTORICAL = Path(__file__).resolve().parents[2] / "docs/reviews/bacdive-140893-project-convention-20261209.json"
HISTORICAL_SHA = "7ae16e74fd294523b234685f6c7412105ef6801cb3060b4c01274811e4dfbe64"


def cohort(inventory, ordinal):
    rows = []
    for line in checked(inventory, INVENTORY).splitlines():
        raw = json.loads(line)
        rows.append({key: raw[key] for key in ("occurrence_id", "row_number", "row_sha256", "object", "bacdive_id", "relation")})
    numbers = [r["row_number"] for r in rows]
    require(len(rows) == len(set(numbers)) == len({r["occurrence_id"] for r in rows}) == 15_576
            and numbers == sorted(numbers), "Unexpected cohort identity, count or order")
    if ordinal is None:
        return rows
    one = [r for r in rows if r["row_number"] == ordinal]
    require(len(one) == 1, "Ordinal outside frozen eligible shape cohort")
    return one


def nodes_for(directory, manifest, endpoints):
    selected = defaultdict(list)
    wanted = {s.encode() for s in endpoints}
    with (directory / NODE).open("rb") as stream:
        head = stream.readline()
        h = hashlib.sha256(head)
        columns = head.decode().rstrip("\r\n").split("\t")
        require(columns[0] == "id", "Unexpected node ID column")
        n = 0
        for n, line in enumerate(stream, 1):
            h.update(line)
            if line.partition(b"\t")[0] in wanted:
                node = dict(zip(columns, line.decode().rstrip("\r\n").split("\t"), strict=True))
                selected[node["id"]].append((n, digest(line), node))
    require((h.hexdigest(), n) == (manifest["members"][NODE]["sha256"], manifest["members"][NODE]["rows"]),
            "Node member differs")
    return selected


def endpoint(matches):
    if len(matches) != 1:
        return {"binding": "missing" if not matches else "ambiguous", "categories": [],
                "members": [[n, sha] for n, sha, _ in matches]}, {}
    n, sha, node = matches[0]
    cats = [x.strip() for x in node["category"].split("|") if x.strip()]
    return {"binding": "unique", "members": [[n, sha]], "categories": cats,
            "label_present": bool(node["name"].strip()), "description_present": bool(node["description"].strip())}, node


def strict_side(required, ancestors, complete):
    if required in ancestors:
        return "passes"
    return "fails" if complete else "unresolved"


def project_result(findings, evaluated):
    if not evaluated:
        return "unresolved"
    if any(f.severity != "INFO" for f in findings):
        return "violation"
    require(any("1 constrained edges" in f.message for f in findings), "Native checker skipped the relation")
    return "accepted_under_house_rule" if any("house allowance" in f.message for f in findings) else "accepted_strictly"


def modeling_row(source, edge, nodes, checker, model, terms, shapes, category_ancestry):
    require(edge["predicate"] == "biolink:has_phenotype" and edge["primary_knowledge_source"] == "infores:bacdive"
            and (source["object"], source["relation"]) == (edge["object"], edge["relation"])
            and edge["subject"] == f"kgmicrobe.strain:bacdive_{source['bacdive_id']}", "Frozen cohort edge mismatch")
    subject, s = endpoint(nodes.get(edge["subject"], []))
    obj, o = endpoint(nodes.get(edge["object"], []))
    slot = model["slots"]["has phenotype"]
    sa, sknown, subject["all_categories_described"] = category_ancestry(tuple(subject["categories"]))
    oa, oknown, obj["all_categories_described"] = category_ancestry(tuple(obj["categories"]))
    subject["all_categories_defined"], obj["all_categories_defined"] = sknown, oknown
    iri = "https://w3id.org/metpo/" + edge["object"].removeprefix("METPO:")
    term = terms.get(iri)
    definition = term.get("meta", {}).get("definition", {}).get("val") if term else None
    obj.update(ontology_term_type=term.get("type") if term else None, ontology_shape_descendant=iri in shapes,
               ontology_label_matches_node=term.get("lbl") == o["name"] if term and term.get("lbl") and o else None,
               ontology_definition_present=bool(definition),
               ontology_definition_matches_node=definition == o["description"] if definition and o else None)
    findings = checker["check_domain_range"]([x for x in (s, o) if x], [edge], verbose=True)
    house = [ex for f in findings if "house allowance" in f.message for ex in f.examples]
    # Missing or unknown categories can be skipped by the native checker. Retain
    # its diagnostics while withholding a project outcome for unevaluable sides.
    project = project_result(findings, sknown and oknown)
    return {"ordinal": source["row_number"], "occurrence_id": source["occurrence_id"], "row_sha256": source["row_sha256"],
            "subject": subject, "object": obj, "object_curie": edge["object"], "relation": edge["relation"],
            "strict_domain": strict_side(slot["domain"], sa, sknown), "strict_range": strict_side(slot["range"], oa, oknown),
            "relation_exact_mapping": edge["relation"] in (slot.get("exact_mappings") or []),
            "project_outcome": project, "upstream_house_examples": house,
            "upstream_warnings": [f.message for f in findings if f.severity != "INFO"]}


def check_historical(row, case):
    historical = json.loads(checked(HISTORICAL, HISTORICAL_SHA))
    for key in ("ordinal", "occurrence_id", "strict_domain", "strict_range"):
        require(row[key] == historical[key], f"Historical {key} differs")
    require(row["upstream_house_examples"] == historical["upstream_endpoint_diagnostics"]
            and row["project_outcome"] == "accepted_under_house_rule" and historical["project_convention"] == "accepted",
            "Native convention differs from #345")
    for side in ("subject", "object"):
        auth = case["authorities"]
        require(row[side]["members"] == [[auth[f"{side}_node_ordinal"], auth[f"{side}_node_sha256"]]],
                f"Historical {side} node differs")


def run(kg, inventory, ordinal):
    directory = kg / "data/merged/20260929"
    manifest = json.loads(checked(directory / "manifest.json", RELEASE))
    sources = cohort(inventory, ordinal)
    edges = tsv_rows(directory, manifest, EDGE, {r["row_number"]: r["row_sha256"] for r in sources})
    node_map = nodes_for(directory, manifest, {e[k] for e in edges for k in ("subject", "object")})
    with authorities(kg, manifest) as (checker, model, terms, shapes, case):
        @lru_cache(maxsize=None)
        def categories(cats):
            return class_ancestry(model["classes"], checker, cats)

        rows = [modeling_row(s, e, node_map, checker, model, terms, shapes, categories)
                for s, e in zip(sources, edges, strict=True)]
        for row in rows:
            if row["ordinal"] == 4_421_356:
                check_historical(row, case)
        counts = {key: dict(Counter(r[key] for r in rows))
                  for key in ("strict_domain", "strict_range", "project_outcome", "relation_exact_mapping")}
        return {"release_manifest_sha256": RELEASE, "edge_member_sha256": manifest["members"][EDGE]["sha256"],
                "node_member_sha256": manifest["members"][NODE]["sha256"], "eligible_inventory_sha256": INVENTORY,
                "model_version": model["version"], "schema_sha256": case["authorities"]["release_schema_sha256"],
                "metpo_sha256": case["authorities"]["metpo_sha256"], "checker_sha256": CHECKER_SHA,
                "policy_sha256": POLICY_SHA, "model_helper_sha256": HELPER_SHA, "release_base": BASE,
                "native_pilot_receipt_sha256": HISTORICAL_SHA, "selected_ordinal": ordinal,
                "occurrences": len(rows), "distinct_subjects": len({e["subject"] for e in edges}),
                "distinct_objects": len({e["object"] for e in edges}), "model_counts": counts,
                "scientific_review_credit": 0, "calibration_credit": 0, "production_credit": 0, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("kg", "inventory", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    choose = parser.add_mutually_exclusive_group(required=True)
    choose.add_argument("--ordinal", type=int)
    choose.add_argument("--full", action="store_true")
    args = parser.parse_args()
    data = encoded(run(args.kg, args.inventory, args.ordinal))
    save_once(args.output, data)
    require(args.output.read_bytes() == data, "Saved modeling output differs")
    print(digest(data))

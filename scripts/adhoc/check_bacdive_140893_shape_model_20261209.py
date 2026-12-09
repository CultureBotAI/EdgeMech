"""Compare Biolink modeling choices for one released BacDive shape row (#349, 2026-12-09).

Inputs: pinned release TSVs, schema and public preparation. Output: a private JSON
receipt of class/slot ancestry and mappings. No source mutation or graph correction.
"""

import argparse
import hashlib
import json
from pathlib import Path

import yaml
from prepare_bacdive_citation_20261208 import encoded, save_once
from verify_bacdive_140893_shape_preparation_20261209 import (
    PACKET,
    PACKET_SHA,
    checked,
    require,
    tsv_rows,
)


def ancestry(items, term):
    """Collect explicit is_a and mixin ancestry, keeping the endpoint itself."""
    seen, pending = set(), [term]
    while pending:
        node = pending.pop()
        if node in seen:
            continue
        seen.add(node)
        item = items[node]
        if item.get("is_a"):
            pending.append(item["is_a"])
        pending.extend(item.get("mixins") or [])
    return seen


def check(kg):
    case = yaml.safe_load(checked(PACKET, PACKET_SHA))
    release, authority = case["release"], case["authorities"]
    directory = kg / "data/merged/20260929"
    manifest = json.loads(checked(directory / "manifest.json", release["manifest_sha256"]))
    [edge] = tsv_rows(directory, manifest, release["member"], {release["ordinal"]: release["row_sha256"]})
    obj, subj = tsv_rows(directory, manifest, "merged-kg_nodes.tsv", {
        authority["object_node_ordinal"]: authority["object_node_sha256"],
        authority["subject_node_ordinal"]: authority["subject_node_sha256"]})
    require((edge["subject"], edge["object"], edge["predicate"], edge["relation"]) ==
            (subj["id"], obj["id"], "biolink:has_phenotype", "RO:0002200"), "Wrong occurrence or endpoints")
    require(subj["category"] == "biolink:OrganismTaxon" and
            set(obj["category"].split("|")) == {"biolink:PhenotypicQuality", "biolink:OntologyClass"},
            "Unexpected categories")
    schema = hashlib.sha256()
    for name in ("biolink-model.yaml", "attributes.yaml", "predicate_mapping.yaml"):
        rel = f"data/raw/{name}"
        content = (kg / rel).read_bytes()
        schema.update(rel.encode() + b"\0" + hashlib.sha256(content).digest() + b"\0")
        if name == "biolink-model.yaml":
            model = yaml.safe_load(content)
    require(schema.hexdigest() == manifest["provenance"]["repository_schema"]["digest"] ==
            authority["release_schema_sha256"] and model["version"] == authority["model_version"], "Schema differs")
    classes, slots = model["classes"], model["slots"]
    subject = ancestry(classes, "organism taxon")
    obj_quality = ancestry(classes, "phenotypic quality")
    obj_mixin = ancestry(classes, "ontology class")
    branches = {k: ancestry(slots, k) for k in slots}
    quality_ranges = {"attribute", "organism attribute", "phenotypic quality"}
    comparisons = {}
    for key in ("has phenotype", "has attribute", "related to"):
        slot = slots[key]
        comparisons[key] = {
            "domain": slot["domain"], "fits_subject": slot["domain"] in subject,
            "range": slot["range"], "fits_object": slot["range"] in obj_quality | obj_mixin,
            "related_to_hierarchy": "related to" in branches[key],
            "exact_mappings": slot.get("exact_mappings", []),
        }
    restrictions = {k: {"domain": slots[k]["domain"], "range": slots[k]["range"],
                        "required": slots[k].get("required", False)}
                    for k in ("has attribute type", "has qualitative value")}
    class_slot = "has attribute" in classes["entity"]["slots"]
    require(class_slot and "related_to" in slots["predicate"]["description"], "Association/property convention differs")
    [metpo] = json.loads(checked(kg / "data/raw/metpo.json", authority["metpo_sha256"]))["graphs"]
    root = "https://w3id.org/metpo/"
    parent = root + "1000666"
    [shape] = [node for node in metpo["nodes"] if node["id"] == parent]
    require(shape["lbl"] == "cell shape" and shape["type"] == "CLASS" and
            {"sub": root + "1000681", "pred": "is_a", "obj": parent} in metpo["edges"], "METPO parent changed")
    return {"occurrence_id": release["occurrence_id"], "ordinal": release["ordinal"], "model_version": model["version"],
            "schema_sha256": schema.hexdigest(), "subject_class_ancestry": sorted(subject),
            "object_phenotypic_quality_ancestry": sorted(obj_quality), "object_ontology_class_ancestry": sorted(obj_mixin),
            "slot_comparisons": comparisons, "entity_has_attribute_slot": class_slot,
            "descendant_slots": {key: sorted(k for k, parents in branches.items() if key in parents and k != key)
                                 for key in ("has phenotype", "has attribute")},
            "slots_exactly_mapping_released_ro": sorted(k for k, s in slots.items()
                                                       if edge["relation"] in (s.get("exact_mappings") or [])),
            "slots_explicitly_ranging_over_compatible_attribute_types":
                {k: s["range"] for k, s in slots.items() if s.get("range") in quality_ranges},
            "attribute_representation_slots": restrictions,
            "quality_parent": {"curie": "METPO:1000666", "label": shape["lbl"], "type": shape["type"]},
            "object_node_has_attribute_type_value": obj["has_attribute_type"] or None,
            "automatic_correction": False, "scientific_review_credit": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kg", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    data = encoded(check(args.kg))
    save_once(args.output, data)
    sha = hashlib.sha256(data).hexdigest()
    checked(args.output, sha)
    print(sha)

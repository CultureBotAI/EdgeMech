"""Reopen the private shape model audit, compare cohort and #345 pilot, emit aggregate counts, 2026-12-09."""

import argparse
import json
from collections import Counter
from pathlib import Path

from audit_bacdive_shape_models_20261209 import HISTORICAL, HISTORICAL_SHA, INVENTORY
from prepare_bacdive_citation_20261208 import digest, encoded, save_once
from verify_bacdive_140893_shape_preparation_20261209 import checked, require

KNOWN_OUTPUT = {
    4_421_356: "b8dceab788b586703e99265542897af132fef77d01da9c7a66916a05d3034d7b",
    None: "67dc410eb11f4d1d3455230e2573cc211195930681b7a1f40c51f3bcd352f74c",
}


def readback(path, inventory, expected_sha256=None):
    content = path.read_bytes()
    result = json.loads(content)
    rows = result["rows"]
    ordinal = result["selected_ordinal"]
    expected = KNOWN_OUTPUT.get(ordinal, expected_sha256)
    require(expected is not None, "Supply an independent expected SHA-256 for this unregistered ordinal")
    require(digest(content) == expected and (expected_sha256 is None or expected_sha256 == expected),
            "Persisted release audit differs from the measured bytes")
    sources = (json.loads(line) for line in checked(inventory, INVENTORY).splitlines())
    selected = [r for r in sources if ordinal is None or r["row_number"] == ordinal]
    expected = [(r["row_number"], r["occurrence_id"], r["row_sha256"], r["object"], r["relation"]) for r in selected]
    actual = [(r["ordinal"], r["occurrence_id"], r["row_sha256"], r["object_curie"], r["relation"]) for r in rows]
    require(actual == expected and len(rows) == result["occurrences"] == (15_576 if ordinal is None else 1),
            "Missing, duplicated or changed release occurrence")
    nsubjects = len({r["bacdive_id"] for r in selected})
    nobjects = len({r["object"] for r in selected})
    require((nsubjects, nobjects) == (result["distinct_subjects"], result["distinct_objects"]), "Endpoint counts differ")
    require(all(result[key] == 0 for key in ("scientific_review_credit", "production_credit", "calibration_credit")),
            "Model diagnostics cannot confer credit")
    old = json.loads(checked(HISTORICAL, HISTORICAL_SHA))
    if ordinal is None or ordinal == old["ordinal"]:
        [pilot] = [r for r in rows if r["ordinal"] == old["ordinal"]]
        require((pilot["occurrence_id"], pilot["strict_domain"], pilot["strict_range"], pilot["upstream_house_examples"]) ==
                (old["occurrence_id"], old["strict_domain"], old["strict_range"], old["upstream_endpoint_diagnostics"])
                and pilot["project_outcome"] == "accepted_under_house_rule" and old["project_convention"] == "accepted",
                "Historical native pilot differs")
    require(result["model_counts"].keys() == {"strict_domain", "strict_range", "project_outcome", "relation_exact_mapping"},
            "Missing model count")
    for key, counts in result["model_counts"].items():
        counter = Counter(json.dumps(r[key]) if isinstance(r[key], bool) else r[key] for r in rows)
        require(dict(counter) == counts, "Model outcome counts differ")
    axes = {}
    for side in ("subject", "object"):
        fields = {"binding", "categories", "all_categories_defined", "all_categories_described",
                  "label_present", "description_present"}
        if side == "object":
            fields.update(("ontology_term_type", "ontology_shape_descendant", "ontology_label_matches_node",
                           "ontology_definition_present", "ontology_definition_matches_node"))
        for field in sorted(fields):
            values = (r[side].get(field) for r in rows)
            axes[f"{side}.{field}"] = dict(Counter(v if isinstance(v, str) else json.dumps(v, separators=(",", ":"))
                                                    for v in values))
    patterns = Counter((r["strict_domain"], r["strict_range"], r["project_outcome"],
                              r["object"]["ontology_term_type"], r["object"]["ontology_label_matches_node"],
                              r["object"]["ontology_definition_present"], r["object"]["ontology_definition_matches_node"])
                       for r in rows)
    missing_definitions = Counter(r["object_curie"] for r in rows if r["object"]["ontology_definition_present"] is False)
    return {"audited_file_sha256": digest(content), "eligibility_inventory_sha256": INVENTORY,
            "historical_receipt_sha256": HISTORICAL_SHA, "occurrences": len(rows), "selected_ordinal": ordinal,
            "model_counts": result["model_counts"], "endpoint_counts_by_occurrence": axes,
            "distinct_subjects": nsubjects, "distinct_objects": nobjects, "missing_object_definitions": missing_definitions,
            "outcome_patterns": [{"strict_domain": p[0], "strict_range": p[1], "project_outcome": p[2],
                                  "object_type": p[3], "object_label_matches": p[4], "object_definition_present": p[5],
                                  "object_definition_matches": p[6], "occurrences": n}
                                 for p, n in patterns.most_common()],
            "scientific_review_credit": 0, "calibration_credit": 0, "production_credit": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("input", "inventory", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--expected-sha256", help="Independently measured audit digest for an unregistered ordinal")
    args = parser.parse_args()
    receipt = encoded(readback(args.input, args.inventory, args.expected_sha256))
    save_once(args.output, receipt)
    require(args.output.read_bytes() == receipt, "Aggregate readback differs")
    print(digest(receipt))

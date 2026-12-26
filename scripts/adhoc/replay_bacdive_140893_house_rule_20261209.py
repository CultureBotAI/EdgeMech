"""Run KG-Microbe's release-base checker on the frozen BacDive 140893 occurrence (#355, 2026-12-09).

Inputs are the retained release and the KG-Microbe release-base checkout. Output is one JSON receipt
on stdout. Run with the KG-Microbe Python environment and the release-base checkout on PYTHONPATH.
"""

import argparse
import json
import os
import runpy
import subprocess
from pathlib import Path
from unittest.mock import patch

import yaml
from verify_bacdive_140893_shape_preparation_20261209 import (
    PACKET,
    PACKET_SHA,
    check_model,
    checked,
    require,
    tsv_rows,
)

BASE = "1408e7099d039026d7611c240938d8e177753406"
CHECKER = ".claude/skills/kg-model-review/kg_model_review.py"
CHECKER_SHA = "d128d8446c46dc7177cc038e130ca1807ef9618a62c04d45425da224ce287961"
POLICY_SHA = "8e7d6548e9b43db1ed16b72ee5d4f58e8f5d98dc26a467edca061fa4a56ad044"


def checked_diagnostics(findings):
    require(len(findings) == 2 and all(item.severity == "INFO" for item in findings),
            "Unexpected upstream finding count or severity")
    house, summary = findings
    require(house.message == "2 edges conform only under a house allowance, not the model (2 rules)"
            and summary.message == "Domain/range OK across 1 constrained edges",
            "Unexpected upstream finding messages")
    require(len(house.examples) == 2, "Expected two endpoint diagnostics")
    for endpoint in ("subject=biolink:OrganismTaxon", "object=biolink:OntologyClass"):
        require(any(f"({endpoint})" in reason and "#643/#1000" in reason for reason in house.examples),
                f"Missing project convention for {endpoint}")
    return house.examples


def replay(kg, base):
    """Load the exact row, endpoints and model before running the pinned domain/range check."""
    head = subprocess.check_output(["git", "-C", base, "rev-parse", "HEAD"], text=True).strip()
    require(head == BASE, "Wrong release base")
    policy = base / "docs/SEMANTIC_MODEL_DECISIONS_20260914.md"
    checked(policy, POLICY_SHA)
    checked(base / CHECKER, CHECKER_SHA)
    pkg = base / "kg_microbe/utils/biolink_model.py"
    checked(pkg, "e3bba06bf045e31633e803e7d73079dd58a662b8b7d9f04a6ccb53e9984d0ef3")
    case = yaml.safe_load(checked(PACKET, PACKET_SHA))
    release, auth = case["release"], case["authorities"]
    directory = kg / "data/merged/20260929"
    manifest = json.loads(checked(directory / "manifest.json", release["manifest_sha256"]))
    [edge] = tsv_rows(directory, manifest, release["member"], {release["ordinal"]: release["row_sha256"]})
    obj, subject = tsv_rows(directory, manifest, "merged-kg_nodes.tsv", {
        auth["object_node_ordinal"]: auth["object_node_sha256"], auth["subject_node_ordinal"]: auth["subject_node_sha256"],
    })
    require((edge["subject"], edge["object"]) == (subject["id"], obj["id"]), "Released endpoints differ")
    check_model(kg, manifest, case, obj, subject)
    model = (kg / "data/raw/biolink-model.yaml").resolve()
    mapping = (kg / "data/raw/predicate_mapping.yaml").resolve()
    with patch.dict(os.environ, KG_MICROBE_BIOLINK_MODEL=str(model),
                    KG_MICROBE_BIOLINK_PREDICATE_MAP=str(mapping)):
        from kg_microbe.utils import biolink_model

        require(Path(biolink_model.__file__).resolve() == pkg.resolve(), "Wrong KG-Microbe Python checkout")
        checker = runpy.run_path(str(base / CHECKER))
        import bmt

        require(checker["BIOLINK_VERSION"] == auth["model_version"]
                and getattr(bmt.Toolkit, "_kg_microbe_local_defaults", None) == (str(model), str(mapping)),
                "Release-base checker did not load the pinned model")
        reasons = checked_diagnostics(checker["check_domain_range"]([subject, obj], [edge], verbose=True))
    return {
        "occurrence_id": release["occurrence_id"], "ordinal": release["ordinal"], "occurrences_checked": 1,
        "release_base": BASE, "checker_sha256": CHECKER_SHA, "policy_sha256": POLICY_SHA,
        "model_version": auth["model_version"], "schema_sha256": auth["release_schema_sha256"],
        "strict_domain": "fails", "strict_range": "fails", "project_convention": "accepted",
        "upstream_endpoint_diagnostics": reasons, "scientific_review_credit": 0, "production_credit": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kg", type=Path, required=True)
    parser.add_argument("--release-base", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(replay(args.kg.resolve(), args.release_base.resolve()), sort_keys=True, indent=2))

"""Pending canonical v4 authoring with real frozen inputs and later v4 replay."""
from __future__ import annotations

import importlib.util
import json
from copy import deepcopy
from pathlib import Path

import pytest
import test_scientific_review_binding_20261201 as base

ROOT = Path(__file__).resolve().parents[1]
HELPER = "scripts/adhoc/author_m5_review_data_20261116.py"
SPEC = base.NAMESPACE + "/authored-spec.json"
OUTPUT = base.NAMESPACE + "/authored-draft"
case, binding_module = base.case, base.binding_module
mixed, categorical, inspected, package = base.mixed, base.categorical, base.inspected, base.package


@pytest.fixture
def author():
    spec = importlib.util.spec_from_file_location("prospective_v4_author", ROOT / HELPER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def authored(package, author):
    data, root = package, package["root"]
    base.put(root, ".gitignore", b".temp/\n")
    helper_pin = base.put(root, HELPER, Path(author.__file__).read_bytes())
    rows = [r for r in data["manifest"]["files"] if r["path"] == HELPER]
    if rows:
        rows[0]["sha256"] = helper_pin["sha256"]
    else:
        data["manifest"]["files"].append({**helper_pin, "role": "proof_adapter"})
    for proof in data["sidecar"]["proofs"]:
        if proof["kind"] == "authority":
            row = next(r for r in data["manifest"]["files"] if r["path"] == proof["input"]["path"])
            row["version"] = proof["version"]
    data["manifest_pin"] = base.put(root, base.MANIFEST, data["manifest"])
    data["binding"]["manifest"] = data["manifest_pin"]
    original = data["review"]
    evidence = {e["evidence_id"]: e for e in original["evidence"]}
    literals, structured = [], []
    for proof in data["sidecar"]["proofs"]:
        ev = evidence[proof["evidence_id"]]
        if proof["kind"] in {"packet", "authority", "jats", "europepmc_abstract"}:
            item = {k: deepcopy(v) for k, v in proof.items()
                    if k not in {"input", "text_sha256", "start", "end", "extractor"}}
            item.update(manifest_evidence_id=proof["evidence_id"], summary=ev["summary"],
                        locator="synthetic authored source")
            if "quote" in ev:
                item["quote"] = ev["quote"]
            literals.append(item)
        else:
            structured.append({"proof": deepcopy(proof), "canonical_evidence": deepcopy(ev)})
    metadata = {k: deepcopy(v) for k, v in original.items()
                if k not in {"source", "targets", "assessments", "evidence", "kind", "repository", "skill"}}
    catalog = json.loads((root / data["sidecar"]["inspection_catalog"]["path"]).read_bytes())
    spec = {"review_profile": data["module"].local.adapter.PROFILE, "reviewer_slot": "reviewer-a",
            "case_id": "synthetic-00", "review": metadata,
            "reviewer_identity": {k: v for k, v in data["binding"]["reviewer"].items()
                                  if k in {"id", "model", "session_id", "historical_exposure"}},
            "ownership_note": "Synthetic original occurrence only.",
            "accessed_at": original["evidence"][0]["accessed_at"],
            "assessment_representation": "canonical", "assessments": deepcopy(original["assessments"]),
            "assertion_scope": catalog["assertion_scope"], "proofs": literals,
            "structured_proofs": structured, "inspection_entries": deepcopy(catalog["entries"]),
            "authored_inputs": {}}
    data.update(author=author, spec=spec, spec_pin=base.put(root, SPEC, spec))
    return data


def run(data, **kwargs):
    return data["author"].assemble_v4(
        data["root"], selector_pin=data["selector_pin"], manifest_pin=data["manifest_pin"],
        spec_pin=data["spec_pin"], output=kwargs.pop("output", OUTPUT), **kwargs)


def repin_spec(data):
    data["spec_pin"] = base.put(data["root"], SPEC, data["spec"])


def test_pending_author_preserves_canonical_values_and_context(authored):
    receipt = run(authored)
    root = authored["root"]
    review = json.loads((root / receipt["review"]["path"]).read_bytes())
    sidecar = json.loads((root / receipt["proofs"]["path"]).read_bytes())
    assert receipt["status"] == "draft_pending_external_binding"
    assert receipt["whole_native_validation_calls"] == 0
    assert receipt["native_admission"] is False and receipt["scientific_approval"] is False
    assert "validation" not in receipt and "reviewer" not in sidecar
    assert review["assessments"] == authored["spec"]["assessments"]
    assert review["findings"] == authored["spec"]["review"]["findings"]
    assert {p.name for p in (root / OUTPUT).iterdir()} == {
        "inspection-catalog.json", "proofs.json", "review.json", "draft-receipt.json"}
    assert receipt["authored_spec"] == authored["spec_pin"]
    with pytest.raises(ValueError, match="already exists"):
        run(authored)


def test_separate_caller_can_validate_whole_pending_draft(authored):
    receipt = run(authored)
    data, module, root = authored, authored["module"], authored["root"]
    data["review"] = json.loads((root / receipt["review"]["path"]).read_bytes())
    data["sidecar"] = json.loads((root / receipt["proofs"]["path"]).read_bytes())
    data["binding"]["proofs"] = receipt["proofs"]
    data["binding"]["authored_inputs"] = receipt["authored_inputs"]
    data["anchors"].update(proofs=receipt["proofs"], source_inputs=receipt["source_inputs"],
                           review_sha256=module.digest(data["review"]))
    data["anchors"]["inspection"]["catalog"] = receipt["inspection_catalog"]
    data["registration"].update(review_sha256=module.digest(data["review"]),
                                anchors_sha256=module.digest(data["anchors"]))
    base.controls(data)
    result = base.run(data)
    assert result["status"] == "TRUSTED_BINDING_REPLAYED_NOT_ADMITTED"
    assert result["evidence_mapping"]
    assert all(e.get("eligibility") == "none" for e in result["evidence_mapping"].values()
               if e["representation"] == "inspection_context")


@pytest.mark.parametrize("change,match", [
    ("scope", "scope"), ("identity", "reviewer"), ("primary", "replaces primary"),
    ("context_class", "classification"), ("context_credit", "classification"),
    ("paper_alias", "paper representation"), ("context_link", "applicability links"),
])
def test_pending_author_refuses_inconsistent_inputs(authored, change, match):
    spec = authored["spec"]
    if change == "scope":
        spec["assertion_scope"] = "changed asserted scope"
    elif change == "identity":
        spec["reviewer_identity"]["id"] = "Another author"
    elif change == "primary":
        key, value = next(iter(authored["selector"]["cases"][0]["primary_inputs"].items()))
        spec["authored_inputs"][key] = value
    elif change == "context_class":
        current = spec["inspection_entries"][0]["source_kind"]
        spec["inspection_entries"][0]["source_kind"] = (
            "ontology" if current != "ontology" else "genome_annotation")
    elif change == "context_credit":
        spec["inspection_entries"][0]["eligibility"] = "proof"
    elif change == "paper_alias":
        spec["inspection_entries"][0]["inspection"]["identifiers"].append("PMID:12345")
    elif change == "context_link":
        spec["inspection_entries"][0]["axes"] = []
    repin_spec(authored)
    with pytest.raises((ValueError, base.ReviewError), match=match):
        run(authored)
    assert not (authored["root"] / OUTPUT / "draft-receipt.json").exists()


def test_pending_author_refuses_wrong_raw_pin_and_escape(authored):
    authored["spec_pin"]["sha256"] = "f" * 64
    with pytest.raises(ValueError, match="Raw input pin"):
        run(authored)
    repin_spec(authored)
    with pytest.raises(ValueError, match="namespace"):
        run(authored, output=".temp/reviewer-b/unauthorized")

"""Synthetic typed final correspondence; real v4 seals, no scientific answers.

2026-12-01, issues220/228/267. Pure classification contrasts are distinct from
the real full-seal acceptance path; no target validator or qualifier is mocked.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from copy import deepcopy
from pathlib import Path

import pytest

ROOT = next(p for p in Path(__file__).resolve().parents
            if (p / "src/edgemech").is_dir() and (p / "tests").is_dir())
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts/adhoc"))
import test_scientific_adjudication_v4 as adjudication  # noqa: E402

HELPER = "scripts/adhoc/replay_m5_final_citations_v4_20261201.py"
case, mixed = adjudication.case, adjudication.mixed
categorical, inspected = adjudication.categorical, adjudication.inspected
base_package, seal_module = adjudication.base_package, adjudication.seal_module
binding_module, author_module = adjudication.binding_module, adjudication.author_module
adjudication_module = adjudication.adjudication_module
comparison_module, final_cases = adjudication.comparison_module, adjudication.final_cases
put = adjudication.put


@pytest.fixture
def citation_module(adjudication_module):
    adjacent = Path(__file__).with_name(Path(HELPER).name)
    default = adjacent if adjacent.is_file() else ROOT / HELPER
    path = Path(os.environ.get("EDGEMECH_FINAL_CITATIONS_TEST_HELPER", str(default)))
    spec = importlib.util.spec_from_file_location("synthetic_final_citations_v4", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.stage is adjudication_module
    return module


@pytest.fixture
def ten_cases(base_package, seal_module, citation_module):
    data = adjudication.seal_cases.ten_cases.__wrapped__(base_package, seal_module)
    root = data["root"]
    freeze_path = ".temp/package/seal-freeze-config.json"
    freeze = json.loads((root / freeze_path).read_bytes())
    # Both stage selectors and these exact imported consumer bytes are frozen
    # before the original A/B authored seals, comparison and final authored data.
    for path, source in ((HELPER, citation_module.__file__),
                         (citation_module.LEGACY, citation_module.legacy.__file__),
                         (citation_module.LEGACY_PAIRS, citation_module.legacy.pairs.__file__)):
        put(root, path, Path(source).read_bytes())
        if not any(row["path"] == path for row in freeze["files"]):
            freeze["files"].append({"path": path, "role": "proof_adapter"})
    put(root, freeze_path, freeze)
    return data


@pytest.fixture
def sealed(final_cases, citation_module):
    data, stage = final_cases, final_cases["module"]
    saved = stage.seal_final_v4(
        data["root"], **{key: data[key] for key in (
            "selector_pin", "manifest_pin", "context_pin", "config_pin")},
        output=adjudication.NS + "/citation-final-seal")
    document, matrix, receipt = stage._outputs(data["root"], saved["seal"])
    config = {"schema": citation_module.CONFIG,
              "review_profile": stage.binding.local.adapter.PROFILE,
              "manifest": data["manifest_pin"], "final_seal": saved["seal"],
              "audit": data["config"]["audit"],
              "consumer_sha256": stage.rounds.digest(Path(citation_module.__file__).read_bytes())}
    return {**data, "consumer": citation_module, "citation_config": config,
            "citation_pin": put(data["root"], adjudication.NS + "/citations.json", config),
            "document": document, "matrix": matrix, "receipt": receipt}


def run(data, **changes):
    kwargs = {"config_pin": data["citation_pin"], "mode": "canary",
              "case_id": data["cases"][0]["late"]["case_id"]}
    kwargs.update(changes)
    return data["consumer"].replay_final_citations_v4(data["root"], **kwargs)


def first_projection(data):
    module = data["consumer"]
    row = data["document"]["validations"][0]
    reader = module.binding.Reader(data["root"])
    review, sidecar = reader.json(row["review"]), reader.json(row["proofs"])
    catalog = reader.json(sidecar["inspection_catalog"])
    return (review, row["result"], {p["evidence_id"]: p for p in sidecar["proofs"]},
            {entry["evidence_id"]: entry for entry in catalog["entries"]})


def test_complete_real_final_seal_and_typed_canary_then_batch(sealed, monkeypatch):
    data, module, calls = sealed, sealed["consumer"], []
    original = module.stage.check_final_v4

    def counted(root, *, seal_pin):
        calls.append(deepcopy(seal_pin))
        return original(root, seal_pin=seal_pin)

    monkeypatch.setattr(module.stage, "check_final_v4", counted)
    before = deepcopy(data["matrix"])
    # Case two has packet/paper/context only; case one additionally contains
    # all three structured families. The real check/projection still exercises
    # every case, so selecting this report must not create a false batch hold.
    selected_case = data["cases"][1]["late"]["case_id"]
    canary = run(data, case_id=selected_case)
    assert len(calls) == 1
    assert canary["denominator"]["cases"] == 10 and canary["denominator"]["axes"] == 60
    assert canary["original_saved_at"] == data["document"]["saved_at"]
    assert canary["counts"]["inspection_items"] >= 1
    assert canary["counts"]["inspection_proof_credit"] == 0
    assert canary["counts"]["inspection_quote_credit"] == 0
    assert canary["counts"]["inspection_capability_credit"] == 0
    assert canary["selected_case"] == selected_case
    assert module.STRUCTURED.isdisjoint(canary["selected_evidence_paths"])
    assert module.STRUCTURED <= set(canary["exercised_evidence_paths"])
    for item in canary["canonical_evidence_inventory"]:
        if item["representation"] == "inspection_context":
            assert item["proof_verified"] is item["literal_quote_verified"] is False
            assert item["eligibility"] == "none" and not item["qualified_exact_refuting_cells"]
            assert item["inspected_context"]["inspection"]["exposure"]
    canary_pin = put(data["root"], adjudication.NS + "/citation-canary.json", canary)
    result = run(data, mode="batch", case_id=None, canary_pin=canary_pin)
    assert len(calls) == 2  # Once per requested mode; no separate component ladder.
    assert result["counts"]["selected_source_slots"] == result["denominator"]["source_slots"]
    assert result["canonical_evidence_inventory"] == canary["canonical_evidence_inventory"]
    assert result["denominator"] == canary["denominator"]
    assert result["inputs"] == canary["inputs"]
    assert canary_pin["path"] not in {pin["path"] for pin in result["inputs"]}
    assert result["canary"] == canary_pin
    assert result["prior_canary_observed_at_utc"] == canary["observed_at_utc"]
    assert result["exercised_evidence_paths"] == canary["exercised_evidence_paths"]
    assert result["denominator"]["source_axis_links"] == sum(len(r["final_axes"]) for r in result["rows"])
    assert result["native_admission"] is result["scientific_approval"] is False
    assert result["calibration_credit"] == result["production_credit"] == 0
    assert result["canonical_pairs_verified"] == 0 and result["finalizer_integration"] == "not_implemented"
    assert module.stage._outputs(data["root"], data["citation_config"]["final_seal"])[1] == before
    with pytest.raises(ValueError):
        module.legacy.pairs.rounds.sealed_matrix(
            data["root"], data["manifest_pin"]["path"], data["document"]["matrix"]["path"])


def test_external_config_shape_pins_mode_and_canary_refuse(sealed):
    data, module = sealed, sealed["consumer"]
    cases = []
    for field in ("manifest", "audit", "final_seal"):
        changed = deepcopy(data["citation_config"])
        changed[field]["sha256"] = "0" * 64
        cases.append(changed)
    for field, value in (("consumer_sha256", "0" * 64), ("review_profile", "legacy"),
                         ("schema", "legacy"), ("extra", True)):
        changed = deepcopy(data["citation_config"])
        changed[field] = value
        cases.append(changed)
    missing = deepcopy(data["citation_config"])
    del missing["audit"]
    cases.append(missing)
    for index, config in enumerate(cases):
        pin = put(data["root"], adjudication.NS + f"/bad-config-{index}.json", config)
        with pytest.raises(ValueError):
            run(data, config_pin=pin)
    with pytest.raises(ValueError, match="Raw input pin"):
        run(data, config_pin={**data["citation_pin"], "sha256": "0" * 64})
    with pytest.raises(ValueError, match="mode"):
        run(data, mode="save")
    with pytest.raises(ValueError, match="canary"):
        run(data, mode="batch", case_id=None)
    fake = put(data["root"], adjudication.NS + "/wrong-canary.json", {"schema": module.RESULT})
    with pytest.raises(ValueError, match="Batch canary"):
        run(data, mode="batch", case_id=None, canary_pin=fake)
    duplicate = b'{"schema":"x","schema":"y"}'
    pin = put(data["root"], adjudication.NS + "/duplicate-config.json", duplicate)
    with pytest.raises(ValueError):
        run(data, config_pin=pin)


def test_complete_canary_shape_and_coherently_repinned_tampering_refuse(sealed):
    data, module = sealed, sealed["consumer"]
    canary = run(data)
    expected = {key: deepcopy(value) for key, value in canary.items() if key != "observed_at_utc"}
    valid_pin = put(data["root"], adjudication.NS + "/canary-valid-shape.json", canary)
    assert module._check_canary(module.binding.Reader(data["root"]), valid_pin, expected) == canary["observed_at_utc"]
    truncated = {key: deepcopy(canary[key]) for key in (
        "schema", "status", "mode", "config", "runtime", "selected_case", "exercised_evidence_paths")}
    truncated_pin = put(data["root"], adjudication.NS + "/canary-labelled-truncated.json", truncated)
    # Real whole native replay still happens once; a correctly labelled raw pin
    # cannot substitute for the complete stable result at the actual API boundary.
    with pytest.raises(ValueError, match="Batch canary"):
        run(data, mode="batch", case_id=None, canary_pin=truncated_pin)
    # Exercise the same production post-replay comparator with freshly repinned
    # retained-record mutations, without repeating the expensive native replay.
    # This is a pure result-correspondence contrast, not a mocked validator.
    for index, mutation in enumerate(("rows", "inventory", "denominator", "limits", "numeric_false",
                                      "seal", "audit", "source", "runtime", "selected_paths",
                                      "exercised_paths", "missing_clock", "empty_clock", "extra")):
        changed = deepcopy(canary)
        if mutation == "rows":
            changed["rows"][0]["items"][0]["canonical_evidence"]["summary"] += " altered"
        elif mutation == "inventory":
            changed["canonical_evidence_inventory"].pop()
        elif mutation == "denominator":
            changed["denominator"]["source_axis_links"] += 1
        elif mutation == "limits":
            changed["scientific_approval"] = True
        elif mutation == "numeric_false":
            changed["native_admission"] = 0  # Python equality alone would accept this.
        elif mutation in {"seal", "audit"}:
            changed["final_seal" if mutation == "seal" else "audit"]["sha256"] = "0" * 64
        elif mutation == "source":
            changed["inputs"][0]["sha256"] = "0" * 64
        elif mutation == "runtime":
            changed["runtime"][HELPER] = "0" * 64
        elif mutation == "selected_paths":
            changed["selected_evidence_paths"].pop()
        elif mutation == "exercised_paths":
            changed["exercised_evidence_paths"].pop()
        elif mutation == "missing_clock":
            del changed["observed_at_utc"]
        elif mutation == "empty_clock":
            changed["observed_at_utc"] = ""
        else:
            changed["unreviewed_extension"] = True
        pin = put(data["root"], adjudication.NS + f"/canary-mutated-{index}.json", changed)
        assert pin["sha256"] != valid_pin["sha256"]
        with pytest.raises(ValueError, match="Batch canary"):
            module._check_canary(module.binding.Reader(data["root"]), pin, expected)


def test_exact_source_axis_denominator_and_multiple_canonical_ids(sealed):
    data, module = sealed, sealed["consumer"]
    reader = module.binding.Reader(data["root"])
    manifest, audit = reader.json(data["manifest_pin"]), reader.json(data["citation_config"]["audit"])
    rows, inventory = module._project(reader, data["document"], manifest, audit)
    assert len(inventory) == sum(len(v["result"]["evidence_mapping"]) for v in data["document"]["validations"])
    for mutation in ("missing_case", "missing_axis", "duplicate_source", "wrong_occurrence"):
        altered = deepcopy(audit)
        if mutation == "missing_case":
            altered["final_cases"].pop()
        elif mutation == "missing_axis":
            altered["final_cases"][0]["assessments"].pop()
        elif mutation == "duplicate_source":
            axis = next(a for a in altered["final_cases"][0]["assessments"] if a["evidence_ids"])
            axis["evidence_ids"].append(axis["evidence_ids"][0])
        else:
            altered["final_cases"][0]["occurrence_id"] = "different"
        with pytest.raises(ValueError):
            module.legacy.expected_rows(altered, {"rows": rows}, manifest)
    # Pure aggregation contrast: multiple canonical identities can retain one
    # frozen source identity. Their support and original dimension links must not
    # collapse into a best-evidence item or expand the audit denominator.
    row = next(r for r in rows if r["items"])
    first = deepcopy(row["items"][0])
    copy = deepcopy(first)
    copy["canonical_evidence_id"] += "-second"
    copy["support"] = "unknown"
    copy.update(representation="inspection_context", proof_verified=False, eligibility="none")
    case = next(c for c in manifest["cases"] if c["case_id"] == row["case_id"])
    grouped = module._group_items(case, [first, copy])
    assert len(grouped) == 1 and grouped[0]["items"] == [first, copy]
    assert grouped[0]["final_axes"] == first["axes"]
    assert len(module.legacy.expected_rows(audit, {"rows": rows}, manifest)[1]) == len(rows)
    assert grouped[0]["items"][-1]["support"] == "unknown"


def test_context_and_literal_projections_never_gain_qualified_authority_credit(sealed):
    data, module = sealed, sealed["consumer"]
    review, result, proofs, contexts = first_projection(data)
    for eid, mapped in result["evidence_mapping"].items():
        item = module._typed_item(review, eid, mapped, proofs, contexts, result["validation"])
        if mapped["representation"] == "inspection_context":
            for key, value in (("proof_verified", True), ("eligibility", "exact")):
                changed = {**mapped, key: value}
                with pytest.raises(ValueError, match="Inspection partition"):
                    module._typed_item(review, eid, changed, proofs, contexts, result["validation"])
            assert not item["exact_paper_directions"] and not item["qualified_exact_refuting_cells"]
        elif proofs[eid]["kind"] == "authority":
            assert item["literal_quote_verified"] and not item["qualified_exact_refuting_cells"]


def test_paper_exact_exercise_requires_direction_scope_and_both_actual_links(sealed):
    data, module = sealed, sealed["consumer"]
    review, result, proofs, contexts = first_projection(data)
    eid = next(eid for eid, proof in proofs.items() if proof["kind"] in module.PAPERS)
    mapped = result["evidence_mapping"][eid]
    # Pure classification controls after real fixture replay; these mutations
    # are never submitted as a validated scientific review.
    positive = deepcopy(proofs)
    positive[eid].update(scope="exact", support="refutes", axes=["claim", "literature"])
    assert module._typed_item(review, eid, mapped, positive, contexts, result["validation"])["exact_paper_directions"] == ["refutes"]
    for field, value in (("scope", "context"), ("support", "partial"), ("axes", ["literature"])):
        changed = deepcopy(positive)
        changed[eid][field] = value
        assert not module._typed_item(review, eid, mapped, changed, contexts, result["validation"])["exact_paper_directions"]
    changed_review = deepcopy(review)
    assessment = next(a for a, dims in module._axes(changed_review).values() if dims["axis"]["value"] == "claim")
    assessment["evidence_ids"].remove(eid)
    assert not module._typed_item(changed_review, eid, mapped, positive, contexts, result["validation"])["exact_paper_directions"]


def test_structured_exact_cells_require_original_axis_dimension_field_and_eligible_coverage(sealed):
    data, module = sealed, sealed["consumer"]
    review, result, proofs, _ = first_projection(data)
    for kind in module.STRUCTURED:
        eid = next(eid for eid, proof in proofs.items() if proof["kind"] == kind)
        axis = "relation" if kind == module.native.ROLE_STRUCTURED else "object_node"
        dimension = "qualifiers" if axis == "relation" else (
            "category_fit" if kind == module.native.CATEGORY_STRUCTURED else "definition")
        field = "relation" if axis == "relation" else "object"
        selected = deepcopy(review)
        assessment, dims = module._axes(selected)[axis]
        dims["category"]["value"] = "INCORRECT"
        assessment["evidence_ids"] = [eid]
        for d in module.native.literal.DETAILS[axis]:
            dims[d]["evidence_ids"] = [eid] if d == dimension else []
        use = {"evidence_id": eid, "scope": "exact", "support": "refutes", "axes": [axis]}
        cell = {"purpose": dimension if dimension in {"identity", "definition"} else "modeling",
                "axis": axis, "dimension": dimension, "original_field": field,
                "assertion_scope": dims["scope"]["value"]}
        key = "candidate_replay" if kind == module.native.STRUCTURED else "evidence_use"
        actual = {"authority_candidates": {eid: {key: use, "qualification": {
            "eligible_coverage": [cell], "context_coverage": []}}}}
        assert module._structured_cells(selected, eid, proofs[eid], actual) == [cell]
        for field_name, value in (("original_field", "subject"), ("axis", "claim"),
                                   ("dimension", "label"), ("assertion_scope", "context")):
            changed = deepcopy(actual)
            changed["authority_candidates"][eid]["qualification"]["eligible_coverage"][0][field_name] = value
            assert not module._structured_cells(selected, eid, proofs[eid], changed)
        context_only = deepcopy(actual)
        qualification = context_only["authority_candidates"][eid]["qualification"]
        qualification["context_coverage"] = qualification.pop("eligible_coverage")
        qualification["eligible_coverage"] = []
        assert not module._structured_cells(selected, eid, proofs[eid], context_only)
        dims[dimension]["evidence_ids"] = []
        assert not module._structured_cells(selected, eid, proofs[eid], actual)


def test_drift_during_projection_rechecks_complete_original_unions(sealed, monkeypatch):
    data, module = sealed, sealed["consumer"]
    original = module._project
    left_root = data["parents"]["left"]["root"]
    source = left_root / "source.json"
    before = source.read_bytes()

    def drift(*args):
        value = original(*args)
        source.write_bytes(before + b"\n")
        return value

    monkeypatch.setattr(module, "_project", drift)
    with pytest.raises(ValueError, match="pin|changed|differs|SHA|hash"):
        run(data)

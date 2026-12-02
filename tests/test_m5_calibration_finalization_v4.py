"""Synthetic typed finalization, 2026-12-01; issues220/228/267.

The acceptance fixture creates real original seals, synthetic canonical pairs,
actual check artifacts and final sealed drafts. No target validation return is
mocked. Pure accounting contrasts are not scientific evidence or admission.
Requires the separately reviewed unit234 reader and test support after adoption.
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
import test_m5_final_citations_v4 as citation_cases  # noqa: E402
import test_round02_pairs_v4 as pair_cases  # noqa: E402

HELPER = "scripts/adhoc/finalize_m5_calibration_v4_20261201.py"
NS = ".temp/adjudicator/finalization"
case, mixed = citation_cases.case, citation_cases.mixed
categorical, inspected = citation_cases.categorical, citation_cases.inspected
binding_module, author_module = citation_cases.binding_module, citation_cases.author_module
seal_module, comparison_module = citation_cases.seal_module, citation_cases.comparison_module
adjudication_module, citation_module = citation_cases.adjudication_module, citation_cases.citation_module
final_cases = citation_cases.final_cases
foundation_package = pair_cases.foundation_package
put = citation_cases.put


@pytest.fixture
def finalizer_module(citation_module, monkeypatch):
    monkeypatch.setitem(sys.modules, "replay_m5_final_citations_v4_20261201", citation_module)
    adjacent = Path(__file__).with_name(Path(HELPER).name)
    default = adjacent if adjacent.is_file() else ROOT / HELPER
    path = Path(os.environ.get("EDGEMECH_FINALIZER_TEST_HELPER", str(default)))
    spec = importlib.util.spec_from_file_location("synthetic_finalizer_v4", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.citations is citation_module
    return module


@pytest.fixture
def pair_module(finalizer_module):
    return finalizer_module.pairs


@pytest.fixture
def base_package(foundation_package, pair_module, monkeypatch):
    return pair_cases.base_package.__wrapped__(foundation_package, pair_module, monkeypatch)


@pytest.fixture
def ten_cases(base_package, seal_module, citation_module, finalizer_module):
    data = citation_cases.ten_cases.__wrapped__(base_package, seal_module, citation_module)
    root = data["root"]
    path = ".temp/package/seal-freeze-config.json"
    freeze = json.loads((root / path).read_bytes())
    for name, source in ((HELPER, finalizer_module.__file__),
                         ("scripts/adhoc/finalize_m5_calibration_20261116.py", finalizer_module.legacy.__file__),
                         ("scripts/adhoc/calibration_adjudication_gates_20261116.py", finalizer_module.accounting.__file__)):
        put(root, name, Path(source).read_bytes())
        if not any(row["path"] == name for row in freeze["files"]):
            freeze["files"].append({"path": name, "role": "proof_adapter"})
    put(root, path, freeze)
    return data


def audit_entries(module, audit, matrices):
    """Explicit synthetic audit declarations, not inferred entailment."""
    initial, final, supplemental = [], [], []
    groups = [(matrix["reviewer"]["id"], matrix["cases"], initial) for matrix in matrices]
    groups.append(("adjudicated", audit["final_cases"], final))
    for reviewer, cases, critical in groups:
        for case in cases:
            for assessment in case["assessments"]:
                axis, category = assessment["axis"], assessment["category"]
                entry = {"reviewer_id": reviewer, "case_id": case["case_id"],
                         "axis": axis, "category": category, "status": "supported",
                         "rationale": "Synthetic authored audit declaration for this test only.",
                         "evidence_ids": list(assessment["evidence_ids"])}
                if module.accounting.critical_class(axis, category):
                    critical.append(entry)
                if ((axis == "source_fidelity" and category in {"SUPPORTED", "CONTRADICTED"})
                        or (axis == "literature" and category in {"SUPPORTS", "REFUTES", "CONFLICTING"})):
                    supplemental.append(deepcopy(entry))
    audit.update(critical_label_audit=initial, final_critical_label_audit=final,
                 supplemental_semantic_audit=supplemental)


@pytest.fixture
def ready(final_cases, finalizer_module):
    data, module = final_cases, finalizer_module
    parents = data["parents"]
    original_pairs = pair_cases.pairs.__wrapped__(parents, module.pairs)
    # Canonical fixture setup uses the maintained shared writer; the actual
    # original replay invokes check only. Nothing here runs on scientific data.
    pair_cases.run(original_pairs)
    pair_canary = pair_cases.canary_pin(original_pairs)
    pair_receipt = pair_cases.run(original_pairs, "batch", "batch", canary_pin=pair_canary)
    pair_pin = pair_cases.canary_pin(original_pairs, "batch")
    pair_config = original_pairs["config_pin"]
    assert put(data["root"], pair_config["path"],
               (original_pairs["root"] / pair_config["path"]).read_bytes()) == pair_config
    retained_pair = put(data["root"], NS + "/retained-original-pairs.json", Path(pair_pin["path"]).read_bytes())
    reader = module.binding.Reader(data["root"])
    manifest = reader.json(data["manifest_pin"])
    comparison = reader.json(data["context"]["comparison"])
    matrices = [parents["sealer"]._v4_outputs(Path(ref["root"]), ref["seal"])[1]
                for ref in parents["reviewers"].values()]
    assert comparison["disagreements"] == []
    audit = reader.json(data["config"]["audit"])
    reviewer = data["cases"][0]["late"]["reviewer"]
    audit.update(round_id=manifest["round_id"], package_sha256=comparison["package_sha256"],
                 adjudicator={key: reviewer[key] for key in ("id", "model", "session_id")},
                 disagreement_dispositions=[],
                 nontrivial={"exact_paper_claim_cases": [], "exact_authority_incorrect_cases": [],
                             "rationale": "No exact directional exercise claimed by this context fixture."},
                 evidence_integrity={"status": "passed", "rationale": "Synthetic retained artifact correspondence.",
                                     "receipt_paths": [retained_pair["path"]]})
    audit_entries(module, audit, matrices)
    data["config"]["audit"] = put(data["root"], data["config"]["audit"]["path"], audit)
    data["config_pin"] = put(data["root"], data["config_pin"]["path"], data["config"])
    sealed = citation_cases.sealed.__wrapped__(data, module.citations)
    canary = citation_cases.run(sealed, case_id=data["cases"][1]["late"]["case_id"])
    canary_pin = put(data["root"], NS + "/citation-canary.json", canary)
    citation = citation_cases.run(sealed, mode="batch", case_id=None, canary_pin=canary_pin)
    citation_pin = put(data["root"], NS + "/citation-batch.json", citation)
    config = {"schema": module.CONFIG, "review_profile": module.binding.local.adapter.PROFILE,
              "consumer_sha256": module.rounds.digest(Path(module.__file__).read_bytes()),
              "manifest": data["manifest_pin"], "initial_selector": data["context"]["initial_selector"],
              "initial_seals": data["context"]["initial_seals"], "comparison": data["context"]["comparison"],
              "final_selector": data["selector_pin"], "final_context": data["context_pin"],
              "final_seal": sealed["citation_config"]["final_seal"], "audit": data["config"]["audit"],
              "pair_config": pair_config, "pair_canary": pair_canary, "pair_receipt": pair_pin,
              "citation_config": sealed["citation_pin"], "citation_canary": canary_pin,
              "citation_receipt": citation_pin}
    return {**sealed, "finalizer": module, "finalization": config,
            "finalization_pin": put(data["root"], NS + "/config.json", config),
            "audit": audit, "manifest": manifest, "comparison": comparison,
            "matrices": matrices, "pair_receipt": pair_receipt, "citation_receipt": citation}


def run(data, **changes):
    return data["finalizer"].finalize_v4(data["root"], config_pin=changes.get("config_pin", data["finalization_pin"]))


def test_real_finalization_preserves_twenty_pairs_ten_drafts_and_zero_context_credit(ready, monkeypatch):
    data, module = ready, ready["finalizer"]
    final_calls, command_calls = [], []
    actual_final = module.stage.check_final_v4
    actual_command = module.pairs._v4_command

    def count_final(*args, **kwargs):
        final_calls.append(deepcopy(kwargs))
        return actual_final(*args, **kwargs)

    def count_command(*args, **kwargs):
        command_calls.append(args)
        return actual_command(*args, **kwargs)

    monkeypatch.setattr(module.stage, "check_final_v4", count_final)
    monkeypatch.setattr(module.pairs, "_v4_command", count_command)
    before = deepcopy(data["matrix"])
    result = run(data)
    assert len(final_calls) == 1 and command_calls == []
    assert result["new_original_pair_cli_invocations"] == 0
    assert result["fresh_complete_citation_replays"] == 1
    assert result["retained_citation_observed_at_utc"] == data["citation_receipt"]["observed_at_utc"]
    technical = result["technical"]
    assert technical["canonical_pairs"] == {"expected": 20, "retained": 20, "verified": 20}
    assert technical["final_drafts"] == 10 and technical["final_authored_axes"] == 60
    assert technical["final_inspection_correspondences"] == 10
    assert all(technical[key] == 0 for key in
               ("inspection_proof_credit", "inspection_quote_credit", "inspection_capability_credit"))
    assert result["numeric_and_authored_gates_passed"] is False
    assert result["native_admission"] is result["scientific_approval"] is result["scientific_calibration_passed"] is False
    assert result["calibration_credit"] == result["production_credit"] == 0
    assert result["remaining_90_authorized_by_result"] is result["expansion_authorized"] is False
    assert module.stage._outputs(data["root"], data["finalization"]["final_seal"])[1] == before


def test_all_ten_paper_eligibility_and_seven_case_reporting_remain_separate(ready):
    data, module = ready, ready["finalizer"]
    protocol = deepcopy(module.rounds.baseline(data["root"])[0])
    # This is an explicit pure arithmetic fixture. Synthetic cohort IDs differ
    # from original names; all numeric rules are untouched, and no native seal
    # or actual assessed categories are rewritten by this contrast.
    case_ids = [case["case_id"] for case in data["manifest"]["cases"]]
    protocol["experimental_literature"]["applicable_case_ids"] = case_ids[:7]
    protocol["experimental_literature"]["not_applicable_case_ids"] = case_ids[7:]
    cid, audit = case_ids[-1], deepcopy(data["audit"])
    case = next(case for case in audit["final_cases"] if case["case_id"] == cid)
    axes = {item["axis"]: item for item in case["assessments"]}
    axes["claim"].update(category="SUPPORTED_AS_STATED", assertion_basis="independent")
    axes["literature"]["category"] = "SUPPORTS"
    evidence = next(case for case in data["manifest"]["cases"] if case["case_id"] == cid)["evidence_ids"][0]
    axes["claim"]["evidence_ids"] = axes["literature"]["evidence_ids"] = [evidence]
    audit["nontrivial"]["exact_paper_claim_cases"] = [cid]
    audit_entries(module, audit, data["matrices"])
    result = module.audited_gates(protocol, data["manifest"], data["matrices"], data["comparison"], audit)
    exercise = result["final_gates"]["exact_paper_backed_directional_claims"]
    assert exercise["numerator"] == exercise["minimum"] == 1 and exercise["passed"] is True
    assert result["literature"]["experimental_denominator"] == 7
    assert {"case_id": cid, "category": "SUPPORTS"} in result["literature"]["applicability_deviations"]
    assert "applicability_decision_required" not in result["literature"]
    assert result["final_gates"]["resolved_claims"]["minimum"] == 2
    assert result["final_gates"]["resolved_source_fidelity"]["minimum"] == 8
    assert all(rule["minimum"] == 5 for rule in result["final_gates"]["resolved_modeling_per_axis"].values())
    # A source-report relabel cannot supply the unchanged independent exercise.
    axes["claim"]["assertion_basis"] = "source_report"
    with pytest.raises(ValueError):
        module.audited_gates(protocol, data["manifest"], data["matrices"], data["comparison"], audit)


def test_authored_critical_supplemental_and_disagreement_obligations_remain(ready):
    data, module = ready, ready["finalizer"]
    protocol = module.rounds.baseline(data["root"])[0]
    before = deepcopy((data["audit"], data["matrices"], data["comparison"]))
    audit, matrices = deepcopy(data["audit"]), deepcopy(data["matrices"])
    cid = data["manifest"]["cases"][0]["case_id"]
    evidence = data["manifest"]["cases"][0]["evidence_ids"][0]
    # Pure audit/counting inputs only: the actual sealed fixture deliberately
    # has no critical labels. These copied labels never replace native reviews,
    # seals, comparison receipts or scientific judgments on disk.
    for cases, claim in ((matrices[0]["cases"], "SUPPORTED_AS_STATED"),
                         (matrices[1]["cases"], "CONTRADICTED_AS_STATED"),
                         (audit["final_cases"], "SUPPORTED_AS_STATED")):
        case = next(case for case in cases if case["case_id"] == cid)
        axes = {item["axis"]: item for item in case["assessments"]}
        axes["claim"].update(category=claim, assertion_basis="independent", evidence_ids=[evidence])
        axes["claim"].pop("report_witnesses", None)
        axes["subject_node"].update(category="CORRECT", evidence_ids=[evidence])
        axes["source_fidelity"].update(category="SUPPORTED", evidence_ids=[evidence])
    # Supply only the pure reducer's comparison fields; no native comparison
    # or initial-agreement result is fabricated for these changed categories.
    comparison = {"initial_gates": {}, "disagreements": [
        {"case_id": cid, "axis": "claim", "reviewer_a": "SUPPORTED_AS_STATED",
         "reviewer_b": "CONTRADICTED_AS_STATED"}]}
    audit["disagreement_dispositions"] = [
        {"case_id": cid, "axis": "claim", "status": "resolved",
         "rationale": "Explicit synthetic audit disposition for this pure test."}]
    audit_entries(module, audit, matrices)
    complete = deepcopy(audit)
    assert len(complete["critical_label_audit"]) == 4
    assert len(complete["final_critical_label_audit"]) == 2
    assert complete["supplemental_semantic_audit"]
    positive = module.audited_gates(protocol, data["manifest"], matrices, comparison, complete)
    assert positive["final_gates"]["final_authored_axes"]["numerator"] == 60
    assert positive["final_gates"]["critical_overclaims"] == {
        "unsupported_labels": 0, "maximum": 0, "passed": True}
    assert positive["supplemental_semantic_audit"]["passed"] is True
    assert positive["final_gates"]["disagreement_disposition"]["passed"] is True
    for field, message in (
        ("critical_label_audit", "Every emitted resolved claim/model label needs critical audit"),
        ("final_critical_label_audit", "Every emitted resolved claim/model label needs critical audit"),
        ("supplemental_semantic_audit", "Every resolved fidelity/directional literature label needs supplemental audit")):
        audit = deepcopy(complete)
        audit[field].pop()
        with pytest.raises(ValueError, match=message):
            module.audited_gates(protocol, data["manifest"], matrices, comparison, audit)
    for field in ("critical_label_audit", "final_critical_label_audit"):
        audit = deepcopy(complete)
        audit[field][0]["status"] = "unsupported"
        result = module.audited_gates(protocol, data["manifest"], matrices, comparison, audit)
        assert result["final_gates"]["critical_overclaims"] == {
            "unsupported_labels": 1, "maximum": 0, "passed": False}
        audit[field][0]["status"] = "unreviewed"
        with pytest.raises(ValueError, match="Invalid critical audit status"):
            module.audited_gates(protocol, data["manifest"], matrices, comparison, audit)
    audit = deepcopy(complete)
    audit["supplemental_semantic_audit"][0]["status"] = "unsupported"
    result = module.audited_gates(protocol, data["manifest"], matrices, comparison, audit)
    assert result["supplemental_semantic_audit"]["unsupported"] == 1
    assert result["supplemental_semantic_audit"]["passed"] is False
    assert result["final_gates"]["critical_overclaims"]["passed"] is True
    audit["supplemental_semantic_audit"][0]["status"] = "unreviewed"
    with pytest.raises(ValueError, match="Invalid supplemental audit status"):
        module.audited_gates(protocol, data["manifest"], matrices, comparison, audit)
    audit = deepcopy(complete)
    audit["disagreement_dispositions"] = []
    with pytest.raises(ValueError, match="Every initial disagreement must be preserved"):
        module.audited_gates(protocol, data["manifest"], matrices, comparison, audit)
    audit = deepcopy(complete)
    audit["disagreement_dispositions"][0]["status"] = "unresolved"
    result = module.audited_gates(protocol, data["manifest"], matrices, comparison, audit)
    assert result["final_gates"]["disagreement_disposition"] == {
        "blocking_unresolved_disagreements": 1, "passed": False}
    assert (data["audit"], data["matrices"], data["comparison"]) == before


def test_full_typed_denominator_unknown_slots_and_context_promotion_refuse(ready):
    data, module = ready, ready["finalizer"]
    original, citation = data["pair_receipt"], data["citation_receipt"]
    changed = deepcopy(original)
    changed["rows"][0]["unknown_proof_denominator"] = True
    result = module.typed_technical_gate(changed, citation, data["manifest"], data["audit"])
    assert result["canonical_pairs"]["expected"] == 20
    assert result["initial_proofs"]["unknown_denominator_slots"] == 1 and result["passed"] is False
    for damage in ("missing_slot", "missing_axis", "missing_item", "context_credit"):
        changed = deepcopy(citation)
        if damage == "missing_slot":
            changed["rows"].pop()
        elif damage == "missing_axis":
            changed["rows"][0]["final_axes"].pop()
        elif damage == "missing_item":
            changed["rows"][0]["items"].pop()
        else:
            row, item = next((row, item) for row in changed["rows"] for item in row["items"]
                             if item["representation"] == "inspection_context")
            inventory = next(entry for entry in changed["canonical_evidence_inventory"]
                             if entry["case_id"] == row["case_id"]
                             and entry["canonical_evidence_id"] == item["canonical_evidence_id"])
            item["literal_quote_verified"] = inventory["literal_quote_verified"] = True
        with pytest.raises(ValueError):
            module.typed_technical_gate(original, changed, data["manifest"], data["audit"])
    # Pure predicate contrasts, explicitly not newly replayed native evidence:
    # a structured kind/support label cannot invent qualified exact coverage.
    changed, audit = deepcopy(citation), deepcopy(data["audit"])
    row, item = next((row, item) for row in changed["rows"] for item in row["items"]
                     if item.get("kind") in module.citations.STRUCTURED)
    item.update(scope="exact", support="refutes", qualified_exact_refuting_cells=[])
    inventory = next(entry for entry in changed["canonical_evidence_inventory"]
                     if entry["case_id"] == row["case_id"]
                     and entry["canonical_evidence_id"] == item["canonical_evidence_id"])
    inventory.update(deepcopy(item))
    audit["nontrivial"]["exact_authority_incorrect_cases"] = [row["case_id"]]
    case = next(case for case in audit["final_cases"] if case["case_id"] == row["case_id"])
    axis = next(axis for axis in case["assessments"] if axis["axis"] in module.rounds.MODEL_AXES)
    axis["category"] = "INCORRECT"
    result = module.typed_technical_gate(original, changed, data["manifest"], audit)
    assert "qualified_exact_refuting_model_witness_missing:" + row["case_id"] in result["problems"]
    # A paper label with context-only scope still cannot satisfy the dual-axis,
    # exact directional exercise; real quote verification remains prerequisite.
    audit = deepcopy(data["audit"])
    case = audit["final_cases"][0]
    axes = {item["axis"]: item for item in case["assessments"]}
    axes["claim"].update(category="SUPPORTED_AS_STATED", assertion_basis="independent")
    axes["literature"]["category"] = "SUPPORTS"
    audit["nontrivial"]["exact_paper_claim_cases"] = [case["case_id"]]
    result = module.typed_technical_gate(original, citation, data["manifest"], audit)
    assert "exact_directional_paper_witness_missing:" + case["case_id"] in result["problems"]


def test_external_closed_config_and_actual_artifact_drift_refuse(ready, monkeypatch):
    data, module = ready, ready["finalizer"]
    for field, value in (("schema", "legacy"), ("consumer_sha256", "0" * 64),
                         ("review_profile", "legacy"), ("authorize_dispatch", True)):
        config = deepcopy(data["finalization"])
        config[field] = value
        pin = put(data["root"], NS + "/wrong-" + field + ".json", config)
        with pytest.raises(ValueError):
            run(data, config_pin=pin)
    with pytest.raises(ValueError):
        run(data, config_pin={**data["finalization_pin"], "sha256": "0" * 64})
    actual = module.citations.replay_final_citations_v4

    def change_after_real_replay(*args, **kwargs):
        result = actual(*args, **kwargs)
        path = Path(data["finalization"]["pair_receipt"]["path"])
        path.write_bytes(path.read_bytes() + b"\n")
        return result

    monkeypatch.setattr(module.citations, "replay_final_citations_v4", change_after_real_replay)
    with pytest.raises(ValueError, match="pin"):
        run(data)


def test_retained_scalar_types_with_coherently_repinned_real_artifacts(ready):
    """One complete fixture, then the actual retained-row boundary only.

    Mutations are synthetic data experiments, never new command receipts. All
    affected row/command/stdout/FINAL/batch artifact pins agree, so the intended
    refusal is a scalar type check, not a generic stale-pin error. No native
    validator is mocked or rerun for each malformed retained scalar.
    """
    data, module = ready, ready["finalizer"]
    original = deepcopy(data["pair_receipt"])
    original_row = original["rows"][0]
    pair_config = json.loads((data["root"] / data["finalization"]["pair_config"]["path"]).read_bytes())
    slot, cid = original_row["reviewer"], original_row["case_id"]
    entry = next(item for item in pair_config["entries"]
                 if (item["reviewer"], item["case_id"]) == (slot, cid))
    settings = pair_config["reviewers"][slot]
    root = Path(settings["root"])
    document, matrix, _ = module.stage.initial._v4_outputs(root, settings["seal"])
    batch_path = Path(data["finalization"]["pair_receipt"]["path"])
    directory = batch_path.parent
    command_path = Path(original_row["canonical_command"]["receipt"]["path"])
    stdout_path = Path(original_row["canonical_command"]["stdout"]["path"])
    final_path = directory / slot / cid / "check-attempt/FINAL.json"
    before = {path: path.read_bytes() for path in (batch_path, command_path, stdout_path, final_path)}

    def row_boundary(row):
        reader = module.binding.Reader(root)
        result = module._original_pair(row, entry, reader, document, matrix, settings, directory, [])
        reader.recheck()
        return result

    def encoded(value):
        return json.dumps(value, sort_keys=True, separators=(",", ":")).encode() + b"\n"

    def raw_pin(path):
        return {"path": str(path), "sha256": module.rounds.digest(path.read_bytes())}

    # The unchanged record is a real returned/retained positive, not fabricated
    # success-shaped input. It still equals the fresh complete original seal.
    assert row_boundary(original_row)[1]["review_id"]
    for field, value in (("exit_code", False), ("exit_code", 0.0),
                         ("v4_validation_calls_attempted", True),
                         ("v4_validation_calls_attempted", 1.0),
                         ("shared_save_calls_attempted", False),
                         ("shared_save_calls_attempted", 0.0),
                         ("bytes", float(original_row["action_summary"]["validation_result"]["bytes"]))):
        try:
            row = deepcopy(original_row)
            command, final = row["canonical_command"], row["action_summary"]
            if field == "exit_code":
                command[field] = value
            elif field == "bytes":
                final["validation_result"][field] = value
            else:
                final[field] = value
            stdout_path.write_bytes(encoded(final))
            final_path.write_bytes(encoded(final))
            command["stdout"] = raw_pin(stdout_path)
            command_path.write_bytes(encoded({key: val for key, val in command.items() if key != "receipt"}))
            command["receipt"] = raw_pin(command_path)
            changed = deepcopy(original)
            changed["rows"][0] = row
            changed["artifact_pins"] = module.pairs._v4_artifacts(directory)
            batch_path.write_bytes(encoded(changed))
            changed_batch_pin = raw_pin(batch_path)
            assert changed_batch_pin["sha256"] != data["finalization"]["pair_receipt"]["sha256"]
            assert module.pairs._v4_external(command["receipt"]) == command_path.read_bytes()
            assert module.pairs._v4_external(command["stdout"]) == stdout_path.read_bytes()
            assert module.pairs._v4_artifacts(directory) == changed["artifact_pins"]
            message = "Original check exit code must be an integer" if field == "exit_code" else (
                "Original action counters and result bytes must be integers")
            with pytest.raises(ValueError, match=message):
                row_boundary(row)
        finally:
            for path, raw in before.items():
                path.write_bytes(raw)
    assert all(path.read_bytes() == raw for path, raw in before.items())
    assert row_boundary(original_row)[1]["review_id"]

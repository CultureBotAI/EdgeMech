"""Native draft/config replay with explicitly synthetic Git/process/inspection facts."""
from __future__ import annotations

import copy
import importlib
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from test_m5_adjudication_invocation import adjudication as adjudication
from test_m5_adjudication_invocation import authored_round as authored_round
from test_m5_adjudication_invocation import round_inputs as round_inputs
from test_round03_initial_seal import SEAL

tooling = importlib.import_module("assemble_scientific_tooling_20261128")


@pytest.fixture(autouse=True)
def toolchain(round_inputs, monkeypatch):
    rounds, root, _, _, _, put = round_inputs
    phase, finalizer = tooling.phase, tooling.finalizer
    monkeypatch.setattr(tooling, "ROOT", root)
    monkeypatch.setattr(finalizer, "ROOT", root)
    monkeypatch.setattr(finalizer.pairs, "ROOT", root)
    monkeypatch.setattr(finalizer, "initial", SEAL)
    for module in (phase, finalizer, finalizer.accounting, finalizer.pairs):
        monkeypatch.setattr(module, "rounds", rounds)
    monkeypatch.setattr(rounds, "__file__", str(root / "scripts/adhoc/calibration_round_20261116.py"))
    modules = (tooling, phase, finalizer, finalizer.accounting, finalizer.pairs,
               finalizer.citations, SEAL)
    paths = []
    for module in modules:
        source = Path(module.__file__)
        relative = "scripts/adhoc/" + source.name
        (root / relative).write_bytes(source.read_bytes())
        if module is not tooling:
            monkeypatch.setattr(module, "__file__", str(root / relative))
        paths.append(relative)
    freeze = rounds.freeze
    def with_tools(root, config_path, output):
        config = rounds.read(root, config_path)
        present = {item["path"] for item in config["files"]}
        config["files"] += [{"path": p, "role": "proof_adapter"} for p in paths if p not in present]
        target = root / config_path
        if target.exists():
            target.chmod(0o600)
        put(config_path, config)
        return freeze(root, config_path, output)
    monkeypatch.setattr(rounds, "freeze", with_tools)


@pytest.fixture
def tooling_inputs(adjudication, monkeypatch):
    root, plan, _, put = adjudication
    phase, finalizer = tooling.phase, tooling.finalizer
    commit = plan["adjudication"]["runtime_git_head"]
    runtime = {"git_head": commit, "execution_files": [phase.pin(root, tooling.HELPER)]}
    monkeypatch.setattr(phase, "runtime", lambda _: copy.deepcopy(runtime))
    initial_pin = plan["adjudication"]["initial_manifest"]
    original = phase.bound(root, initial_pin)
    first = plan["adjudication"]["reviewers"][0]
    seal = phase.bound(root, first["seal"])
    author = phase.document(root, seal["config"])
    identity = {**author["reviewer"], "id": "adjudicator", "session_id": "synthetic-final-session",
                "historical_exposure": "Synthetic offline test; no actual adjudication"}
    authored = {"reviewer": identity, "canonical_identity": identity["id"], "cases": []}
    bound_cases = []
    for entry in author["cases"]:
        cid = entry["case_id"]
        proof = phase.document(root, entry["proofs"])
        proof["reviewer"] = identity
        pp, rp = f".temp/final-fixture/{cid}-proofs.json", f".temp/final-fixture/{cid}-review.json"
        put(pp, proof)
        review = phase.document(root, entry["review"])
        review["reviewer"]["identity"] = identity["id"]
        review["reviewer"]["model"] = identity["model"]
        review["review_id"] += "-final-tooling"
        for value in review["source"]["inputs"]:
            if value["path"] == entry["proofs"]:
                value.update(phase.pin(root, pp))
        put(rp, review)
        authored["cases"].append({"case_id": cid, "review": rp, "proofs": pp})
        bound_cases.append({"case_id": cid, "review": phase.pin(root, rp), "proofs": phase.pin(root, pp)})
    put(".temp/final-fixture/authored.json", authored)
    validated = SEAL.validate(root, initial_pin["path"], ".temp/final-fixture/authored.json")
    audit = {"round_id": original["round_id"], "package_sha256": initial_pin["sha256"],
             "adjudicator": identity, "final_cases": validated["matrix"]["cases"]}
    put(".temp/final-fixture/audit.json", audit)
    put(".temp/final-fixture/accounting.json", {"round_id": original["round_id"],
        "package_sha256": initial_pin["sha256"], "scientific_calibration_passed": False})
    rows = {}
    for case in audit["final_cases"]:
        for assessment in case["assessments"]:
            for eid in assessment["evidence_ids"]:
                rows.setdefault((case["case_id"], eid), set()).add(assessment["axis"])
    report = {"round_id": original["round_id"], "package_sha256": initial_pin["sha256"],
              "rows": [{"case_id": cid, "evidence_id": eid, "final_axes": sorted(axes),
                        "proof_origin": "existing_same_case_proof_replayed_again"}
                       for (cid, eid), axes in sorted(rows.items())]}
    put(".temp/final-fixture/citations.json", report)
    base = {"round_id": original["round_id"], "manifest": initial_pin["path"],
            "package_sha256": initial_pin["sha256"], "runtime_git_revision": commit,
            "reviewers": {}, "entries": []}
    matrices = {}
    for entry in plan["adjudication"]["reviewers"]:
        rid = entry["reviewer"]["id"]
        invocation = phase.bound(root, entry["invocation"])
        base["reviewers"][rid] = {"root": invocation["session"]["workdir"],
                                  "matrix": entry["matrix"]["path"], "canonical_identity": rid}
        base["entries"] += [{"reviewer": rid, "case_id": c["case_id"], "input": None,
                             "proofs": None, "review": None} for c in original["cases"]]
        matrices[rid.replace("-", "_")] = entry["matrix"]
    put(".temp/final-fixture/reviewers.json", base)
    spec = {"schema": tooling.SCHEMA, "output": f".temp/{original['round_id']}/tooling-fixture-01",
            "phase_manifest": phase.pin(root, plan["manifest_path"]),
            "phase_plan": phase.pin(root, ".temp/adjudication/plan.json"),
            "reviewer_config": phase.pin(root, ".temp/final-fixture/reviewers.json"), **matrices,
            "audit": phase.pin(root, ".temp/final-fixture/audit.json"),
            "accounting": phase.pin(root, ".temp/final-fixture/accounting.json"),
            "citation_report": phase.pin(root, ".temp/final-fixture/citations.json"),
            "final_authored": {**authored, "cases": bound_cases}}
    path = ".temp/tooling-build.json"
    put(path, spec)
    # These functions would perform new work, not readback. Neither compiler
    # stage is allowed to call them; fixture construction above is already done.
    def forbidden(*args, **kwargs):
        raise AssertionError("Unexpected live execution or scoring")
    monkeypatch.setattr(finalizer, "run", forbidden)
    monkeypatch.setattr(finalizer.accounting, "evaluate", forbidden)
    monkeypatch.setattr(finalizer.pairs, "run", forbidden)
    monkeypatch.setattr(finalizer.citations, "run", forbidden)
    return root, spec, path, put


def prepare(values, *, write=True):
    root, _, path, _ = values
    return tooling.prepare(root, path, tooling.phase.pin(root, path)["sha256"], write=write)


def make_binding(values):
    """Synthetic stored command/inspection facts; never an actual accepted canary."""
    root, spec, _, put = values
    result = prepare(values)
    phase, finalizer = tooling.phase, tooling.finalizer
    prefix = spec["output"]
    original = phase.bound(root, result["native_config_base"]["manifest"])
    case = next(c for c in original["cases"] if c["case_id"] == "fresh-47")
    pair_dir, citation_dir = root / prefix / "pair-canary", root / prefix / "citation-canary"
    stdout = str(pair_dir.relative_to(root) / "stdout.json")
    put(stdout, {"occurrence_id": case["occurrence_id"], "fixture": "synthetic command output"})
    pin = phase.pin(root, stdout)
    pair_config = phase.bound(root, result["native_config_base"]["reviewer_config"])
    put(str(pair_dir.relative_to(root) / "receipt.json"), {
        "mode": "canary", "helper_sha256": phase.rounds.digest(Path(finalizer.pairs.__file__).read_bytes()),
        "config_sha256": finalizer.pairs.sha(finalizer.pairs.encoded(pair_config)),
        "rows": [{"case_id": "fresh-47", "occurrence_id": case["occurrence_id"], "input_pins": [],
                  "canonical_command": {"exit_code": 0, "stdout": {"path": str(root / stdout)}}}],
        "summary": {"technical_integrity_complete": True}, "contexts": {},
        "artifact_pins": [{"path": str(root / stdout), "sha256": pin["sha256"]}],
        "fixture": "synthetic transport facts, no real canary credit"})
    citation_config = phase.bound(root, result["native_config_base"]["citation_config"])
    put(str(citation_dir.relative_to(root) / "receipt.json"), {
        "mode": "canary", "helper_sha256": phase.rounds.digest(Path(finalizer.citations.__file__).read_bytes()),
        "config_sha256": finalizer.pairs.sha(finalizer.pairs.encoded(citation_config)),
        "passed": True, "rows": [{"case_id": "fresh-47", "origin": "existing_same_case_proof_replayed_again"}],
        "artifact_pins": [], "input_pins": [], "fixture": "synthetic transport facts"})
    def canary(directory):
        return {"directory": str(directory), "receipt_sha256": phase.pin(
            root, str(directory.relative_to(root) / "receipt.json"))["sha256"]}
    prepared = phase.pin(root, prefix + "/preparation-receipt.json")
    pair, citations = canary(pair_dir), [canary(citation_dir)]
    inspection_path = ".temp/final-fixture/inspection.json"
    put(inspection_path, {"schema": "edgemech-tooling-inspection/v1", "prepared": prepared,
        "pair_canary": pair, "citation_canaries": citations,
        "disposition": "accepted_for_configuration_binding_only", "fixture": "synthetic inspection"})
    binding = {"schema": tooling.BIND_SCHEMA, "prepared": prepared,
               "inspection": phase.pin(root, inspection_path), "pair_canary": pair,
               "citation_canaries": citations, "output": f".temp/{original['round_id']}/finalizer-fixture-01"}
    path = ".temp/final-fixture/binding.json"
    put(path, binding)
    return root, binding, path, put


def bind(values, *, write=True):
    root, _, path, _ = values
    return tooling.bind_finalizer(root, path, tooling.phase.pin(root, path)["sha256"], write=write)


def test_preparation_plan_readonly_and_native_configurations_preserve_twenty_slots(tooling_inputs):
    root, spec, _, _ = tooling_inputs
    planned = prepare(tooling_inputs, write=False)
    assert planned["original_slot_count"] == 20
    assert not (root / spec["output"]).exists()
    actual = prepare(tooling_inputs)
    assert actual["initial_pair_slots"] == 20 and actual["separate_final_drafts"] == 10
    assert actual["final_draft_validation"]["authored_axes"] == 60
    assert not actual["canonical_pairs_verified"] and not actual["accounting_reevaluated"]
    assert not (root / spec["output"] / "finalizer-config.json").exists()
    with pytest.raises(ValueError, match="Output exists"):
        prepare(tooling_inputs)


def test_finalizer_binding_replays_native_checks_but_never_executes(tooling_inputs):
    values = make_binding(tooling_inputs)
    root, spec, _, _ = values
    result = bind(values)
    native = tooling.phase.bound(root, result["config"])
    assert set(native) == set(tooling.finalizer.PIN_KEYS) | {"initial_seals", "pair_canary", "citation_canaries"}
    assert native["manifest"]["path"] == ".temp/original-package/manifest.json"
    assert native["manifest"]["path"] != ".temp/adjudication/manifest.json"
    assert result["live_saves"] == result["scoring_runs"] == 0
    assert not result["scientific_authorization"] and not result["accounting_reevaluated"]
    assert (root / spec["output"] / "binding-receipt.json").is_file()


@pytest.mark.parametrize("damage,match", [
    ("phase_as_science", "original scientific manifest"),
    ("missing_slot", "twenty"),
    ("missing_draft", "ten original"),
    ("changed_mirror", "mirror changed"),
    ("wrong_root", "rebound"),
    ("changed_audit", "differs"),
])
def test_preparation_rejects_incomplete_or_substituted_inputs(tooling_inputs, damage, match):
    root, spec, path, put = tooling_inputs
    phase = tooling.phase
    if damage in {"phase_as_science", "missing_slot", "wrong_root"}:
        target = spec["reviewer_config"]["path"]
        value = phase.document(root, target)
        if damage == "phase_as_science":
            value["manifest"] = spec["phase_manifest"]["path"]
        elif damage == "missing_slot":
            value["entries"].pop()
        else:
            value["reviewers"]["reviewer-a"]["root"] = str(root)
        put(target, value)
        spec["reviewer_config"] = phase.pin(root, target)
    elif damage == "missing_draft":
        spec["final_authored"]["cases"].pop()
    elif damage == "changed_mirror":
        target = ".temp/final-fixture/wrong-mirror.json"
        put(target, {"not": "the original matrix"})
        spec["reviewer_a"] = phase.pin(root, target)
    else:
        target = spec["audit"]["path"]
        value = phase.document(root, target)
        value["final_cases"][0]["assessments"][0]["rationale"] += " altered"
        put(target, value)
        spec["audit"] = phase.pin(root, target)
    put(path, spec)
    with pytest.raises(ValueError, match=match):
        prepare(tooling_inputs)
    assert not (root / spec["output"] / "preparation-receipt.json").exists()


def test_rehashed_preparation_marker_cannot_replace_native_replay(tooling_inputs):
    root, binding, path, put = values = make_binding(tooling_inputs)
    target = binding["prepared"]["path"]
    value = tooling.phase.document(root, target)
    value["native_config_base"]["manifest"] = tooling_inputs[1]["phase_manifest"]
    put(target, value)
    binding["prepared"] = tooling.phase.pin(root, target)
    put(path, binding)
    with pytest.raises(ValueError, match="Preparation marker differs"):
        bind(values)
    assert not (root / binding["output"]).exists()


def test_inspection_must_bind_exact_preparation_and_canaries(tooling_inputs):
    root, binding, path, put = values = make_binding(tooling_inputs)
    inspection_path = binding["inspection"]["path"]
    value = tooling.phase.document(root, inspection_path)
    value["disposition"] = "pending"
    put(inspection_path, value)
    binding["inspection"] = tooling.phase.pin(root, inspection_path)
    put(path, binding)
    with pytest.raises(ValueError, match="inspection binding"):
        bind(values)
    assert not (root / binding["output"]).exists()


def test_canary_changed_bytes_and_nonregular_member_refused(tooling_inputs):
    root, binding, _, _ = values = make_binding(tooling_inputs)
    directory = Path(binding["pair_canary"]["directory"])
    fifo = directory / "unexpected-fifo"
    os.mkfifo(fifo)
    with pytest.raises(ValueError, match="Missing input|regular"):
        bind(values)
    assert not (root / binding["output"]).exists()


def test_canary_dependency_cannot_escape_declared_roots(tooling_inputs):
    root, spec, _, put = tooling_inputs
    directory = root / ".temp/fake-canary"
    put(".temp/fake-canary/receipt.json", {"artifact_pins": [{"path": str(root.parent / "outside")}]})
    base = tooling.phase.bound(root, spec["reviewer_config"])
    with pytest.raises(ValueError, match="escapes"):
        tooling.canary_dependencies(root, directory, base, pair=True)


def test_failure_preserves_partial_configurations(tooling_inputs, monkeypatch):
    root, spec, _, _ = tooling_inputs
    monkeypatch.setattr(tooling.finalizer, "final_authored", lambda *args: (_ for _ in ()).throw(ValueError("injected proof failure")))
    with pytest.raises(ValueError, match="injected proof failure"):
        prepare(tooling_inputs)
    assert (root / spec["output"] / "final-authored-config.json").is_file()
    assert not (root / spec["output"] / "preparation-receipt.json").exists()
    with pytest.raises(ValueError, match="Output exists"):
        prepare(tooling_inputs)


def rebind_inspection(values):
    root, spec, path, put = values
    phase = tooling.phase
    for item in [spec["pair_canary"], *spec["citation_canaries"]]:
        relative = str((Path(item["directory"]) / "receipt.json").relative_to(root))
        item["receipt_sha256"] = phase.pin(root, relative)["sha256"]
    target = spec["inspection"]["path"]
    inspection = phase.document(root, target)
    inspection.update(pair_canary=spec["pair_canary"], citation_canaries=spec["citation_canaries"])
    put(target, inspection)
    spec["inspection"] = phase.pin(root, target)
    put(path, spec)


@pytest.mark.parametrize("damage,match", [
    ("pair_config", "runtime/configuration changed"),
    ("citation_failed", "did not replay"),
    ("missing_origin", "every used"),
    ("escaped_stdout", "escapes"),
])
def test_rehashed_canary_failures_stop_main_binding_before_output(tooling_inputs, monkeypatch, damage, match):
    root, spec, _, put = values = make_binding(tooling_inputs)
    citation = damage in {"citation_failed", "missing_origin"}
    declared = spec["citation_canaries"][0] if citation else spec["pair_canary"]
    target = str((Path(declared["directory"]) / "receipt.json").relative_to(root))
    receipt = tooling.phase.document(root, target)
    if damage == "pair_config":
        receipt["config_sha256"] = "f" * 64
    elif damage == "citation_failed":
        receipt["passed"] = False
    elif damage == "missing_origin":
        receipt["rows"][0]["origin"] = "new_adjudicator_literal_anchor"
    else:
        receipt["rows"][0]["canonical_command"]["stdout"]["path"] = str(root.parent / "unowned-output")
        def forbidden(*args):
            raise AssertionError("Native reader reached an unconfined dependency")
        monkeypatch.setattr(tooling.finalizer.pairs, "check_canary", forbidden)
    put(target, receipt)
    rebind_inspection(values)
    with pytest.raises(ValueError, match=match):
        bind(values)
    assert not (root / spec["output"]).exists()


def test_repeated_canaries_and_changed_runtime_refused(tooling_inputs, monkeypatch):
    root, spec, path, put = values = make_binding(tooling_inputs)
    spec["citation_canaries"].append(copy.deepcopy(spec["citation_canaries"][0]))
    rebind_inspection(values)
    with pytest.raises(ValueError, match="Repeated citation"):
        bind(values)
    spec["citation_canaries"].pop()
    put(path, spec)
    runtime = tooling.phase.runtime(root)
    monkeypatch.setattr(tooling.phase, "runtime", lambda _: {**runtime, "git_head": "f" * 40})
    with pytest.raises(ValueError, match="Prepared runtime changed"):
        bind(values)
    assert not (root / spec["output"]).exists()


def test_concurrent_final_binders_have_one_exclusive_winner(tooling_inputs, monkeypatch):
    values = make_binding(tooling_inputs)
    barrier, original = Barrier(2), tooling.reserve
    def reserve(path):
        barrier.wait(timeout=30)
        return original(path)
    monkeypatch.setattr(tooling, "reserve", reserve)
    def attempt():
        try:
            return bind(values)["status"]
        except FileExistsError:
            return "exclusive-refusal"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: attempt(), range(2)))
    assert sorted(results) == sorted(["FINALIZER_CONFIG_BOUND_NOT_EXECUTED", "exclusive-refusal"])

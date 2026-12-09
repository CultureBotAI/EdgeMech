"""Synthetic accepted-state continuation controls; no original roots or native calls."""

import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1] / "scripts/adhoc/export_accepted_check_state_20261209.py"
SPEC = importlib.util.spec_from_file_location("accepted_state_export", SOURCE)
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


def write(path, value):
    raw = (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()
    path.write_bytes(raw)
    return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def fake_pin(path):
    return {"path": str(path), "sha256": "d" * 64, "bytes": 123}


@pytest.fixture
def make_bundle(tmp_path):
    def make(changes=None, selection=None):
        changes = changes or {}
        selection = M.CANARY if selection is None else selection
        retained = tmp_path / "retained"
        retained.mkdir()
        private = tmp_path / "scripts/adhoc/.temp/owned"
        private.mkdir(parents=True)
        root = str(tmp_path / "original-not-created")
        row = {"sha256": "b" * 64, "bytes": 10, "mode": 256}
        state = {"root": root, "head": "a" * 40, "tree": "b" * 40,
                 "branch": "campaign/original-a", "files": {
                     "input.bin": row, "reviews/structured/x/review.yaml": row,
                     "reviews/structured/x/review.md": row, ".temp/first-check/registration.json": row},
                 "index": {"input.bin": row}, "canonical_files": {
                     "reviews/structured/x/review.yaml": row, "reviews/structured/x/review.md": row},
                 "installed_files": {"module.py": row}}
        settings = {"model": "unchanged-model", "effort": "unchanged-effort",
                    "approval_policy": "on-request", "approvals_reviewer": "auto_review",
                    "sandbox_policy": {"type": "workspace-write", "network_access": False},
                    "file_system_sandbox_policy": {"kind": "restricted"},
                    "permission_profile": {"type": "managed"}, "cwd": str(tmp_path)}
        context = {"schema": "retained-current-root-context/v1", "thread_uuid": "executor",
                   "actual_current_turn": "turn", "records": {"current_context": {
                       "payload": {"turn_id": "turn", **settings}}}}
        if "context" in changes:
            changes["context"](context)
        context_pin = write(retained / "context.json", context)
        plan = {"schema": M.CHECK + "/plan", "selection": selection, "root": root}
        if "plan" in changes:
            changes["plan"](plan)
        plan_pin = write(retained / "plan.json", plan)
        implementation = fake_pin(retained / "original-check.py")
        initial_pin = None
        if selection != M.CANARY:
            initial_request = {"schema": M.CHECK + "/request", "operation": "check",
                               "issuer": "Root", "issued": True, "canary_acceptance": None,
                               "implementation": implementation}
            initial_request_pin = write(retained / "initial-operation.json", initial_request)
            initial = {"selection": M.CANARY,
                       "status": "ONE_NATIVE_CHECK_RETURN_PRESERVED_NOT_ADMITTED",
                       "request": initial_request_pin, "implementation": implementation,
                       "binding_map": fake_pin(retained / "map.json"), "runtime_sha256": "e" * 64,
                       "canary_acceptance": None, "recorded_poststate": copy.deepcopy(state),
                       "child_return": fake_pin(retained / "initial-child.json"),
                       "postguard": fake_pin(retained / "initial-postguard.json")}
            if "initial" in changes:
                changes["initial"](initial)
            initial_completion_pin = write(retained / "initial-completion.json", initial)
            initial_acceptance = {"schema": M.CHECK + "/canary-acceptance", "accepted": True,
                                  "completion": initial_completion_pin, "request": initial_request_pin,
                                  "child_return": initial["child_return"], "postguard": initial["postguard"]}
            initial_pin = write(retained / "initial-acceptance.json", initial_acceptance)
        operation = {"schema": M.CHECK + "/request", "operation": "check", "issuer": "Root",
                     "issued": True, "plan": plan_pin, "implementation": implementation,
                     "executor_context": context_pin, "executor_settings": settings,
                     "executor_session_id": "executor", "executor_turn_id": "turn",
                     "canary_acceptance": initial_pin}
        if "operation" in changes:
            changes["operation"](operation)
        operation_pin = write(retained / "operation.json", operation)
        before = {"states": {"selected": state, "peer": {**state, "root": str(tmp_path / "peer")}},
                  "raw_indices": {"selected": fake_pin(retained / "original-index")}}
        completion = {"status": "ONE_NATIVE_CHECK_RETURN_PRESERVED_NOT_ADMITTED",
                      "request": operation_pin, "plan": plan_pin, "implementation": implementation,
                      "selection": selection, "child_return": fake_pin(retained / "child.json"),
                      "postguard": fake_pin(retained / "postguard.json"),
                      "case": fake_pin(retained / "case.json"),
                      "binding_map": fake_pin(retained / "map.json"), "runtime_sha256": "f" * 64,
                      "child_exit": 0, "CHECK_cli_calls": 1, "native_validation_calls": 1,
                      "shared_SAVE_calls": 0, "calibration_credit": 0, "production_credit": 0,
                      "scientific_approval": False, "native_admission": False, "retry_authorized": False,
                      "canary_acceptance": initial_pin,
                      "before": copy.deepcopy(before), "after": copy.deepcopy(before),
                      "recorded_poststate": copy.deepcopy(state)}
        if "completion" in changes:
            changes["completion"](completion)
        completion_pin = write(retained / "completion.json", completion)
        acceptance = {"schema": M.CHECK + ("/canary-acceptance" if selection == M.CANARY
                                          else "/check-acceptance"), "accepted": True,
                      "completion": completion_pin, "request": operation_pin,
                      "child_return": completion["child_return"], "postguard": completion["postguard"]}
        if "acceptance" in changes:
            changes["acceptance"](acceptance)
        acceptance_pin = write(retained / "acceptance.json", acceptance)
        review = {"accepted": True, "completion": {**completion_pin, "observed_mode": 256},
                  "request": {**operation_pin, "Root_turn": "turn"},
                  "consumer_acceptance": acceptance_pin,
                  "exact_identity_and_source": {"selection": selection,
                      "implementation": implementation["sha256"], "plan": plan_pin["sha256"],
                      "case": completion["case"]["sha256"],
                      "binding_map": completion["binding_map"]["sha256"],
                      "runtime_sha256": completion["runtime_sha256"]},
                  "accepted_actual_CHECK_calls": 1, "accepted_native_validation_calls": 1,
                  "shared_SAVE_calls": 0, "canonical_writes": 0,
                  "calibration_credit": 0, "production_credit": 0,
                  "scientific_approval": False, "native_admission": False,
                  "complete_preservation": {
                      "recorded_poststate_equals_accepted_placement_and_after_selected": True,
                      "all_selected_protected_canonical_raw_index_installed_values_preserved": True,
                      "A_files": len(state["files"]), "B_files": len(state["files"])}}
        if "review" in changes:
            changes["review"](review)
        review_pin = write(retained / "review.json", review)
        request = {"schema": M.SCHEMA + "/request", "completion": completion_pin,
                   "completion_acceptance": acceptance_pin, "independent_review": review_pin,
                   "operation_request": operation_pin, "operation_plan": plan_pin,
                   "executor_context": context_pin, "executor_session_id": "executor",
                   "executor_turn_id": "turn", "selection": selection, "original_root": root,
                   "initial_canary_acceptance": initial_pin,
                   "source_git_revision": "a" * 40, "private_root": str(private),
                   "output": str(private / "export-01")}
        if "request" in changes:
            changes["request"](request)
        request_pin = write(retained / "request.json", request)
        return request_pin, request, state
    return make


def run(pin):
    return M.export(Path(pin["path"]), pin["sha256"])


def test_complete_state_export_is_exact_without_visiting_original(make_bundle):
    pin, request, state = make_bundle()
    before = {p: Path(p).read_bytes() for p in [pin["path"], *(request[k]["path"] for k in M.INPUTS)]}
    result_pin = run(pin)
    result = json.loads(Path(result_pin["path"]).read_bytes())
    persisted = result["recorded_poststate"]
    assert json.loads(Path(persisted["path"]).read_bytes()) == state
    assert Path(persisted["path"]).stat().st_mode & 0o777 == 0o400
    assert hashlib.sha256(Path(persisted["path"]).read_bytes()).hexdigest() == persisted["sha256"]
    assert result["baseline_acceptance_produced"] is False
    assert result["current_root_observed"] is False
    assert result["native_calls"] == 0
    assert not Path(request["original_root"]).exists()
    assert all(Path(path).read_bytes() == raw for path, raw in before.items())


@pytest.mark.parametrize("changes", [
    {"completion": lambda x: x["recorded_poststate"]["files"].pop("input.bin")},
    {"completion": lambda x: x["before"]["states"]["selected"]["files"].pop("input.bin")},
    {"completion": lambda x: x["after"]["states"]["selected"]["files"].pop("input.bin")},
    {"completion": lambda x: x["after"]["states"]["peer"]["index"].clear()},
    {"completion": lambda x: x["recorded_poststate"].update(head="c" * 40)},
    {"completion": lambda x: x["recorded_poststate"]["canonical_files"].clear()},
    {"completion": lambda x: x.update(selection=["reviewer-b", "first-43"])},
    {"completion": lambda x: x.update(CHECK_cli_calls=True)},
    {"completion": lambda x: x.update(child_exit=1)},
    {"completion": lambda x: x.update(scientific_approval=True)},
    {"acceptance": lambda x: x.update(accepted=False)},
    {"acceptance": lambda x: x.update(extra="not closed")},
    {"acceptance": lambda x: x.update(completion=fake_pin(Path("/unrelated")))},
    {"review": lambda x: x.update(accepted=False)},
    {"review": lambda x: x["request"].update(Root_turn="another-turn")},
    {"review": lambda x: x["exact_identity_and_source"].update(runtime_sha256="a" * 64)},
    {"review": lambda x: x["complete_preservation"].update(A_files=999)},
    {"context": lambda x: x.update(thread_uuid="another-session")},
    {"context": lambda x: x["records"]["current_context"]["payload"].update(model="changed")},
    {"plan": lambda x: x.update(root="/unrelated")},
    {"operation": lambda x: x.update(issued=False)},
    {"request": lambda x: x.update(source_git_revision="d" * 40)},
    {"request": lambda x: x.update(selection=["reviewer-c", "first-01"])},
    {"request": lambda x: x.update(extra=True)},
])
def test_logical_drift_or_misbinding_refused_even_with_fresh_valid_hashes(make_bundle, changes):
    pin, request, _ = make_bundle(changes)
    with pytest.raises((ValueError, KeyError)):
        run(pin)
    assert not Path(request["output"]).exists()


def test_existing_output_is_never_replaced(make_bundle):
    pin, request, _ = make_bundle()
    out = Path(request["output"])
    out.mkdir()
    sentinel = out / "RECORDED-POSTSTATE.json"
    sentinel.write_text("previous evidence")
    with pytest.raises(ValueError, match="Exclusive"):
        run(pin)
    assert sentinel.read_text() == "previous evidence"
    assert list(out.iterdir()) == [sentinel]


@pytest.mark.parametrize("kind", ["symlink", "fifo", "writable", "changed"])
def test_unsafe_or_drifted_input_refused_before_output(make_bundle, kind):
    pin, request, _ = make_bundle()
    path = Path(request["completion"]["path"])
    if kind == "symlink":
        other = path.with_suffix(".original")
        path.rename(other)
        path.symlink_to(other)
    elif kind == "fifo":
        path.unlink()
        os.mkfifo(path)
    elif kind == "writable":
        path.chmod(0o666)
    else:
        path.write_text("{}\n")
    with pytest.raises(ValueError):
        run(pin)
    assert not Path(request["output"]).exists()


def test_duplicate_request_key_is_rejected(make_bundle):
    pin, request, _ = make_bundle()
    path = Path(pin["path"])
    raw = path.read_bytes().replace(b'{\n', b'{\n  "selection": [],\n', 1)
    path.write_bytes(raw)
    with pytest.raises(ValueError, match="Duplicate"):
        M.export(path, hashlib.sha256(raw).hexdigest())
    assert not Path(request["output"]).exists()


def test_partial_output_survives_input_drift_after_state_write(make_bundle, monkeypatch):
    pin, request, state = make_bundle()
    original = M.publish
    def drift(path, value):
        result = original(path, value)
        if path.name == "RECORDED-POSTSTATE.json":
            Path(request["completion"]["path"]).write_text("{}\n")
        return result
    monkeypatch.setattr(M, "publish", drift)
    with pytest.raises(ValueError, match="Input pin mismatch"):
        run(pin)
    out = Path(request["output"])
    assert json.loads((out / "RECORDED-POSTSTATE.json").read_bytes()) == state
    assert json.loads((out / "FAILURE.json").read_bytes())["partial_outputs_preserved"] is True
    assert not (out / "PROVENANCE.json").exists()


def test_output_inside_original_or_protected_root_is_rejected(make_bundle):
    pin, request, _ = make_bundle({"request": lambda x: x.update(
        output=str(Path(x["original_root"]) / "nested"))})
    with pytest.raises(ValueError, match="outside all original roots"):
        run(pin)
    assert not Path(request["original_root"]).exists()


def test_output_parent_symlink_refused(make_bundle):
    pin, request, _ = make_bundle()
    private = Path(request["private_root"])
    moved = private.with_name("moved")
    private.rename(moved)
    private.symlink_to(moved, target_is_directory=True)
    with pytest.raises(ValueError, match="Direct directory"):
        run(pin)
    assert not (moved / "export-01").exists()


@pytest.mark.parametrize("selection", [[slot, case] for slot in M.SLOTS for case in M.CASES])
def test_closed_twenty_slots_preserve_their_own_exact_completed_state(make_bundle, selection):
    pin, request, state = make_bundle(selection=selection)
    result = json.loads(Path(run(pin)["path"]).read_bytes())
    assert result["selection"] == selection
    assert json.loads(Path(result["recorded_poststate"]["path"]).read_bytes()) == state
    assert result["baseline_acceptance_produced"] is False
    assert not Path(request["original_root"]).exists()


@pytest.mark.parametrize("changes", [
    {"acceptance": lambda x: x.update(schema=M.CHECK + "/canary-acceptance")},
    {"request": lambda x: x.update(initial_canary_acceptance=None)},
    {"request": lambda x: x.update(completion_acceptance=x["initial_canary_acceptance"])},
    {"initial": lambda x: x.update(selection=["reviewer-b", "first-43"])},
    {"initial": lambda x: x.update(implementation=fake_pin(Path("/unrelated-source")))},
    {"initial": lambda x: x["recorded_poststate"]["installed_files"].clear()},
    {"completion": lambda x: x.update(canary_acceptance=None)},
    {"review": lambda x: x["complete_preservation"].update(B_files=999)},
])
def test_later_completion_cannot_borrow_or_misbind_initial_canary(make_bundle, changes):
    pin, request, _ = make_bundle(changes, selection=["reviewer-b", "fresh-47"])
    with pytest.raises((ValueError, KeyError)):
        run(pin)
    assert not Path(request["output"]).exists()


def test_b_state_uses_b_count_not_a_count(make_bundle):
    pin, _, state = make_bundle({"review": lambda x: x["complete_preservation"].update(A_files=999)},
                                selection=["reviewer-b", "fresh-47"])
    result = json.loads(Path(run(pin)["path"]).read_bytes())
    assert json.loads(Path(result["recorded_poststate"]["path"]).read_bytes()) == state

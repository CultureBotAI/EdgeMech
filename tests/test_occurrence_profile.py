"""Synthetic explicit local actions; no retained case, adoption or live SAVE."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from copy import deepcopy

import pytest
import test_occurrence_review_v4 as v4case
from kg_microbe_reviews import ReviewError, read_review

from edgemech import occurrence_profile as module

mixed, categorical, inspected = (
    v4case.mixed, v4case.categorical, v4case.inspected,
)
encode, sha = v4case.encode, v4case.sha


@pytest.fixture
def case(tmp_path):
    root = tmp_path / "input"
    root.mkdir()
    return v4case.case.__wrapped__(root)


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.PIPE).decode().strip()


def setup_git(case):
    root, review, _ = case
    git(root, "init", "-q")
    git(root, "remote", "add", "origin", "https://github.com/CultureBotAI/EdgeMech.git")
    git(root, "-c", "user.name=Synthetic", "-c", "user.email=synthetic@example.invalid",
        "commit", "--allow-empty", "-qm", "Synthetic baseline")
    review["source"]["git_revision"] = git(root, "rev-parse", "HEAD")


def inputs(case, actions=("validate",), *, git_root=False):
    root, review, _ = case
    if git_root:
        setup_git(case)
    frozen = v4case.freeze(case)
    runtime = sha(encode(module.runtime_manifest()))
    registration = {
        "profile": module.REGISTRATION_PROFILE, "registration_id": "synthetic-local-binding",
        "review_profile": module.adapter.PROFILE, "root": str(root),
        "git_head": git(root, "rev-parse", "HEAD") if git_root else None,
        "repository": review["repository"], "review_sha256": sha(encode(review)),
        "anchors_sha256": frozen["expected_anchors_sha256"], "runtime_sha256": runtime,
        "protocol": deepcopy(frozen["anchors"]["protocol"]),
        "protocol_id": frozen["anchors"]["protocol_id"], "actions": list(actions),
        "storage_authorization": None,
    }
    if "save" in actions:
        registration["storage_authorization"] = {
            "action": "append_shared_review_pair", "repository": review["repository"],
            "source_git_revision": review["source"]["git_revision"], "review_id": review["review_id"],
        }
    return {**frozen, "registration": registration,
            "expected_registration_sha256": sha(encode(registration)),
            "expected_runtime_sha256": runtime}


def run(case, frozen, action="validate", attempt="attempt", **kwargs):
    root, review, _ = case
    return module.execute(action, root, review, "packet.json", "proofs.json",
                          attempt_dir=root.parent / attempt, **frozen, **kwargs)


def record(case, name, attempt="attempt"):
    return json.loads((case[0].parent / attempt / name).read_bytes())


def repin(frozen):
    frozen["expected_registration_sha256"] = sha(encode(frozen["registration"]))


def pair(case, relative):
    path = case[0] / relative
    return path.read_bytes(), path.with_name("review.md").read_bytes()


def test_validate_keeps_full_v4_result_and_no_storage(inspected):
    frozen = inputs(inspected)
    review_before = deepcopy(inspected[1])
    result = run(inspected, frozen)
    nested = record(inspected, "VALIDATION-RESULT.json")
    assert result["status"] == "LOCAL_ACTION_COMPLETED_NOT_ADMITTED"
    assert result["v4_validation_calls_attempted"] == 1
    assert result["shared_save_calls_attempted"] == 0
    assert nested == v4case.validate(inspected, {k: frozen[k] for k in
                                               ("anchors", "expected_anchors_sha256")})
    assert nested["verified_evidence"] == 8 and nested["inspected_context_entries"] == 1
    assert all(nested[k] is False for k in module.FALSE_FIELDS)
    assert all(nested[k] == 0 for k in module.ZERO_FIELDS)
    assert inspected[1] == review_before
    assert not (inspected[0] / "reviews").exists()
    assert not hasattr(module.adapter, "save_occurrence_review")
    assert (inspected[0].parent / "attempt").stat().st_mode & 0o777 == 0o700
    assert (inspected[0].parent / "attempt/FINAL.json").stat().st_mode & 0o777 == 0o600


def test_save_then_check_real_shared_pair_and_append_only(inspected):
    frozen = inputs(inspected, ("save", "check"), git_root=True)
    review_before = deepcopy(inspected[1])
    saved = run(inspected, frozen, "save")
    before = pair(inspected, saved["review"])
    assert all(before) and read_review(inspected[0], saved["review"]) == review_before
    assert saved["v4_validation_calls_attempted"] == 2
    assert saved["shared_save_calls_attempted"] == 1
    assert record(inspected, "VALIDATION-RESULT.json") == record(inspected, "PERSISTED-VALIDATION-RESULT.json")
    checked = run(inspected, frozen, "check", "check", canonical_review=saved["review"])
    assert checked["v4_validation_calls_attempted"] == 1
    assert checked["shared_save_calls_attempted"] == 0
    with pytest.raises(ReviewError, match="already exists"):
        run(inspected, frozen, "save", "repeat")
    assert record(inspected, "FAILURE.json", "repeat")["stage"] == "shared_save"
    assert pair(inspected, saved["review"]) == before
    assert inspected[1] == review_before
    second = deepcopy(inspected[1])
    second.update(review_id="20000101T000001Z-local-second", finished_at="2000-01-01T00:00:01Z")
    next_case = (inspected[0], second, inspected[2])
    next_frozen = inputs(next_case, ("save", "check"))
    next_frozen["registration"]["git_head"] = git(inspected[0], "rev-parse", "HEAD")
    repin(next_frozen)
    next_saved = run(next_case, next_frozen, "save", "second")
    assert next_saved["review"] != saved["review"]
    assert read_review(inspected[0], next_saved["review"]) == second
    run(next_case, next_frozen, "check", "second-check", canonical_review=next_saved["review"])
    assert pair(inspected, saved["review"]) == before


@pytest.mark.parametrize("field", ["expected_registration_sha256", "expected_anchors_sha256",
                                  "expected_runtime_sha256"])
def test_external_expected_hashes_are_not_self_authorized(inspected, field):
    frozen = inputs(inspected)
    frozen[field] = "0" * 64
    with pytest.raises(ReviewError):
        run(inspected, frozen)
    failure = record(inspected, "FAILURE.json")
    assert failure["v4_validation_calls_attempted"] == failure["shared_save_calls_attempted"] == 0
    assert not (inspected[0].parent / "attempt/VALIDATION-RESULT.json").exists()


@pytest.mark.parametrize("change", [
    "profile", "review_profile", "empty_id", "root", "repository", "review", "anchors", "runtime",
    "protocol", "protocol_id", "duplicate_action", "unknown_action", "empty_actions", "wrong_action",
    "extra_key", "unrequested_storage",
])
def test_repinned_wrong_binding_is_refused_before_v4(inspected, change):
    frozen = inputs(inspected)
    reg = frozen["registration"]
    if change in {"profile", "review_profile", "protocol_id", "repository"}:
        reg[change] = "wrong"
    elif change == "empty_id":
        reg["registration_id"] = " "
    elif change == "root":
        reg["root"] = str(inspected[0].parent)
    elif change in {"review", "anchors", "runtime"}:
        reg[change + "_sha256"] = "0" * 64
    elif change == "protocol":
        reg["protocol"]["sha256"] = "0" * 64
    elif change == "duplicate_action":
        reg["actions"].append("validate")
    elif change == "unknown_action":
        reg["actions"].append("adopt")
    elif change == "empty_actions":
        reg["actions"] = []
    elif change == "wrong_action":
        reg["actions"] = ["check"]
    elif change == "extra_key":
        reg["native_admission"] = True
    else:
        reg["storage_authorization"] = {"action": "append_shared_review_pair"}
    repin(frozen)
    with pytest.raises(ReviewError):
        run(inspected, frozen)
    assert record(inspected, "FAILURE.json")["v4_validation_calls_attempted"] == 0


@pytest.mark.parametrize("change", ["missing_storage", "wrong_review_id", "wrong_source", "extra_storage",
                                  "head", "origin", "missing_head"])
def test_storage_authority_and_actual_git_binding(inspected, change):
    frozen = inputs(inspected, ("save",), git_root=True)
    reg = frozen["registration"]
    if change == "missing_storage":
        reg["storage_authorization"] = None
    elif change == "wrong_review_id":
        reg["storage_authorization"]["review_id"] = "other"
    elif change == "wrong_source":
        reg["storage_authorization"]["source_git_revision"] = "0" * 40
    elif change == "extra_storage":
        reg["storage_authorization"]["admission"] = True
    elif change == "head":
        reg["git_head"] = "0" * 40
    elif change == "missing_head":
        reg["git_head"] = None
    else:
        git(inspected[0], "remote", "set-url", "origin", "https://github.com/example/other.git")
    repin(frozen)
    with pytest.raises(ReviewError):
        run(inspected, frozen, "save")
    assert record(inspected, "FAILURE.json")["shared_save_calls_attempted"] == 0


def test_failed_proof_prevalidation_never_saves(inspected):
    frozen = inputs(inspected, ("save",), git_root=True)
    # Re-pin local memory without changing the independently bound whole anchors.
    inspected[1]["evidence"][0]["summary"] += " altered"
    frozen["registration"]["review_sha256"] = sha(encode(inspected[1]))
    repin(frozen)
    with pytest.raises(ReviewError, match="Authored review differs from caller anchor"):
        run(inspected, frozen, "save")
    failure = record(inspected, "FAILURE.json")
    assert failure["stage"] == "prevalidation" and failure["shared_save_calls_attempted"] == 0
    assert not (inspected[0] / module.shared.REPORT_ROOT).exists()


def test_post_save_replay_failure_retains_pair_and_external_receipt(inspected, monkeypatch):
    frozen = inputs(inspected, ("save",), git_root=True)

    def fail(*args, **kwargs):
        raise ReviewError("Injected persisted replay failure")

    monkeypatch.setattr(module.adapter, "check_occurrence_review", fail)
    with pytest.raises(ReviewError, match="Injected persisted"):
        run(inspected, frozen, "save")
    failure = record(inspected, "FAILURE.json")
    assert failure["stage"] == "persisted_replay" and failure["postchecks"] == "NOT_COMPLETED"
    assert failure["v4_validation_calls_attempted"] == 2
    assert read_review(inspected[0], failure["save_returned_review"]) == inspected[1]
    assert all(pair(inspected, failure["save_returned_review"]))
    assert not (inspected[0].parent / "attempt/FINAL.json").exists()


def test_shared_unpublished_cleanup_keeps_external_failure(inspected, monkeypatch):
    frozen = inputs(inspected, ("save",), git_root=True)
    original = module.shared._write_new

    def fail_yaml(directory, name, raw):
        if name.startswith(".review-"):
            raise OSError("Injected temporary YAML failure")
        return original(directory, name, raw)

    monkeypatch.setattr(module.shared, "_write_new", fail_yaml)
    with pytest.raises(OSError, match="Injected temporary"):
        run(inspected, frozen, "save")
    assert record(inspected, "FAILURE.json")["stage"] == "shared_save"
    assert not (inspected[0] / module.shared.REPORT_ROOT / inspected[1]["review_id"]).exists()
    assert (inspected[0].parent / "attempt/VALIDATION-RESULT.json").is_file()


@pytest.mark.parametrize("field,value", [("status", "UNEXPECTED_STATUS"),
                                       ("scientific_approval", True), ("production_credit", 1),
                                       ("production_credit", False)])
def test_return_is_retained_before_nested_limit_refusal(inspected, monkeypatch, field, value):
    frozen = inputs(inspected)
    original = module.adapter.validate_occurrence_review

    def changed(*args, **kwargs):
        result = original(*args, **kwargs)
        result[field] = value
        return result

    monkeypatch.setattr(module.adapter, "validate_occurrence_review", changed)
    with pytest.raises(ReviewError, match="[Nn]ested"):
        run(inspected, frozen)
    assert record(inspected, "VALIDATION-RESULT.json")[field] == value
    assert record(inspected, "FAILURE.json")["shared_save_calls_attempted"] == 0


@pytest.mark.parametrize("error", [KeyboardInterrupt, SystemExit])
def test_catchable_interruption_retained_and_rethrown(inspected, monkeypatch, error):
    frozen = inputs(inspected)

    def interrupted(*args, **kwargs):
        raise error("Synthetic interruption")

    monkeypatch.setattr(module.adapter, "validate_occurrence_review", interrupted)
    with pytest.raises(error, match="Synthetic interruption"):
        run(inspected, frozen)
    failure = record(inspected, "FAILURE.json")
    assert failure["error_type"] == error.__name__
    assert failure["stage"] == "prevalidation" and failure["v4_validation_calls_attempted"] == 1
    assert not (inspected[0].parent / "attempt/FINAL.json").exists()


def test_attempt_is_exclusive_and_cannot_be_inside_input_root(inspected):
    frozen = inputs(inspected)
    run(inspected, frozen)
    before = (inspected[0].parent / "attempt/FINAL.json").read_bytes()
    with pytest.raises(FileExistsError):
        run(inspected, frozen)
    assert (inspected[0].parent / "attempt/FINAL.json").read_bytes() == before
    with pytest.raises(ReviewError, match="outside"):
        module.execute("validate", inspected[0], inspected[1], "packet.json", "proofs.json",
                       attempt_dir=inspected[0] / "attempt", **frozen)


def test_symlink_attempt_parent_refuses_without_touching_destination(inspected):
    frozen = inputs(inspected)
    linked = inspected[0].parent / "linked"
    linked.symlink_to(inspected[0], target_is_directory=True)
    with pytest.raises(OSError):
        module.execute("validate", inspected[0], inspected[1], "packet.json", "proofs.json",
                       attempt_dir=linked / "attempt", **frozen)
    assert not (inspected[0] / "attempt").exists()


@pytest.mark.parametrize("raw", [b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}'])
def test_cli_json_duplicate_nonfinite_refusal(raw):
    with pytest.raises(ReviewError):
        module._json(raw)


def test_cli_save_and_check_use_same_explicit_contract(inspected):
    frozen = inputs(inspected, ("save", "check"), git_root=True)
    root = inspected[0]
    for name, value in (("review.json", inspected[1]), ("anchors.json", frozen["anchors"]),
                        ("registration.json", frozen["registration"])):
        (root / name).write_bytes(encode(value))
    common = ["--root", str(root), "--packet", "packet.json", "--proofs", "proofs.json",
              "--anchors", "anchors.json", "--registration", "registration.json"]
    for key in ("expected_anchors_sha256", "expected_registration_sha256", "expected_runtime_sha256"):
        common += ["--" + key.replace("_", "-"), frozen[key]]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1")
    saved = subprocess.run([sys.executable, "-B", "-m", "edgemech.occurrence_profile", "save",
                            "--review", "review.json", "--attempt-dir", str(root.parent / "cli-save"),
                            *common], capture_output=True, env=env, timeout=60)
    assert saved.returncode == 0, saved.stderr.decode()
    result = json.loads(saved.stdout)
    before = pair(inspected, result["review"])
    checked = subprocess.run([sys.executable, "-B", "-m", "edgemech.occurrence_profile", "check",
                              "--review", result["review"], "--attempt-dir", str(root.parent / "cli-check"),
                              *common], capture_output=True, env=env, timeout=60)
    assert checked.returncode == 0, checked.stderr.decode()
    assert json.loads(checked.stdout)["shared_save_calls_attempted"] == 0
    assert pair(inspected, result["review"]) == before
    assert not json.loads(checked.stdout)["native_admission"]

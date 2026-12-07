"""Explicit local v4 actions; neither profile adoption nor scientific approval.

Issues220/228/267. The caller supplies independently expected registration,
runtime and whole-review anchor digests. This module issues no registrations.
Shared schemas/storage and the v4 validator remain unchanged.
"""

from __future__ import annotations

import argparse
import json
import os
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from kg_microbe_governance.artifacts.scripts import record_review as shared
from kg_microbe_reviews import ReviewError, read_review, save_review

from . import occurrence_review_v4 as adapter

PROFILE = "edgemech-occurrence-local-actions/v0-candidate"
REGISTRATION_PROFILE = "edgemech-occurrence-local-action-binding/v0-candidate"
RUNTIME_PROFILE = "edgemech-occurrence-local-action-runtime/v0-candidate"
UNION_PROFILE = "edgemech-occurrence-local-role-union-actions/v1-candidate"
UNION_REGISTRATION_PROFILE = "edgemech-occurrence-local-role-union-action-binding/v1-candidate"
UNION_RUNTIME_PROFILE = "edgemech-occurrence-local-role-union-action-runtime/v1-candidate"
NONPAPER_PROFILE = "edgemech-occurrence-local-role-union-nonpaper-applicability-actions/v1-candidate"
NONPAPER_REGISTRATION_PROFILE = "edgemech-occurrence-local-role-union-nonpaper-applicability-action-binding/v1-candidate"
NONPAPER_RUNTIME_PROFILE = "edgemech-occurrence-local-role-union-nonpaper-applicability-action-runtime/v1-candidate"
ACTIONS = {"validate", "save", "check"}
REGISTRATION_FIELDS = {
    "profile", "registration_id", "review_profile", "root", "git_head", "repository",
    "review_sha256", "anchors_sha256", "runtime_sha256", "protocol", "protocol_id",
    "actions", "storage_authorization",
}
FALSE_FIELDS = (
    "protocol_admitted", "native_capability_enabled", "native_profile_admitted",
    "scientific_approval", "context_scientifically_verified",
)
ZERO_FIELDS = ("kg_admissions", "calibration_credit", "production_credit")
_require, _closed = adapter._require, adapter._closed
_canonical, _digest, _hash = adapter._canonical, adapter._digest, adapter._hash


def _profiles(review_profile):
    adapter.base_profile(review_profile)
    if review_profile == adapter.NONPAPER_PROFILE:
        return NONPAPER_PROFILE, NONPAPER_REGISTRATION_PROFILE, NONPAPER_RUNTIME_PROFILE
    if review_profile == adapter.UNION_PROFILE:
        return UNION_PROFILE, UNION_REGISTRATION_PROFILE, UNION_RUNTIME_PROFILE
    return PROFILE, REGISTRATION_PROFILE, RUNTIME_PROFILE


def runtime_manifest(*, review_profile=adapter.PROFILE):
    """Separate wrapper disk pin plus the unchanged adapter/base observation."""
    return {
        "profile": _profiles(review_profile)[2],
        "wrapper_sha256": _digest(adapter.prior.composition._implementation_bytes(Path(__file__))),
        "adapter_runtime": adapter.runtime_manifest(review_profile=review_profile),
    }


def _authorize(action, root, review, anchors, registration, expected_registration_sha256,
               expected_anchors_sha256, expected_runtime_sha256, *, review_profile=adapter.PROFILE):
    for value in (expected_registration_sha256, expected_anchors_sha256, expected_runtime_sha256):
        _hash(value)
    _require(_digest(_canonical(registration)) == expected_registration_sha256,
             "External registration digest differs")
    _closed(registration, REGISTRATION_FIELDS, "local action binding")
    _require(registration["profile"] == _profiles(review_profile)[1]
             and registration["review_profile"] == review_profile, "Wrong local action profile")
    _require(type(registration["registration_id"]) is str
             and registration["registration_id"].strip(), "Missing local binding identity")
    actions = registration["actions"]
    _require(type(actions) is list and actions and all(type(a) is str for a in actions)
             and len(set(actions)) == len(actions) and set(actions) <= ACTIONS,
             "Invalid closed action list")
    _require(action in ACTIONS and action in actions, "Action is not explicitly permitted")
    _require(registration["root"] == str(root) and root.is_absolute(), "Wrong exact input root")
    with shared._directory(root):
        pass
    _require(registration["repository"] == review["repository"], "Wrong repository binding")
    _require(registration["review_sha256"] == _digest(_canonical(review)),
             "Whole review differs from local binding")
    _require(registration["anchors_sha256"] == expected_anchors_sha256
             == _digest(_canonical(anchors)), "Whole caller anchors differ")
    _require(registration["runtime_sha256"] == expected_runtime_sha256
             == _digest(_canonical(runtime_manifest(review_profile=review_profile))), "Local runtime differs")
    _require(registration["protocol"] == anchors["protocol"]
             and registration["protocol_id"] == anchors["protocol_id"], "Protocol binding differs")
    head = registration["git_head"]
    if head is not None:
        _require(type(head) is str and len(head) == 40
                 and all(c in "0123456789abcdef" for c in head), "Invalid exact Git head")
        _require(shared.repository_identity(root) == registration["repository"],
                 "Current origin differs")
        _require(shared._git(root, "rev-parse", "HEAD").decode().strip() == head,
                 "Current Git head differs")
    storage = registration["storage_authorization"]
    if "save" in actions:
        _closed(storage, {"action", "repository", "source_git_revision", "review_id"},
                "explicit storage authorization")
        _require(storage == {
            "action": "append_shared_review_pair",
            "repository": review["repository"],
            "source_git_revision": review["source"]["git_revision"],
            "review_id": review["review_id"],
        }, "Storage authorization differs from the original review")
        _require(head is not None, "Storage requires an explicit Git head")
    else:
        _require(storage is None, "Unexpected storage authorization")
    if action in {"save", "check"}:
        _require(head is not None, "Persistent actions require an exact Git root/head/origin")
    if action == "save":
        shared.assert_current_source(root, review)


def _result_limits(result, *, review_profile=adapter.PROFILE):
    _profiles(review_profile)
    _require(result["profile"] == review_profile, "Unexpected nested review profile")
    _require(result["status"] == "OFFLINE_V4_INSPECTION_CANDIDATE_VALIDATED_NOT_ADMITTED",
             "Unexpected nested validation status")
    _require(all(result[key] is False for key in FALSE_FIELDS), "Nested admission flag changed")
    _require(all(type(result[key]) is int and result[key] == 0 for key in ZERO_FIELDS),
             "Nested scientific credit changed")


def _write(directory, name, value):
    raw = _canonical(value) + b"\n"
    _require(len(raw) <= 32 * 1024 * 1024, "Attempt record exceeds bounded size")
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                 0o600, dir_fd=directory)
    with os.fdopen(fd, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    os.fsync(directory)
    return {"path": name, "sha256": _digest(raw), "bytes": len(raw)}


def _now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def execute(action, root, review, packet_path, proofs_path, *, anchors,
            expected_anchors_sha256, registration, expected_registration_sha256,
            expected_runtime_sha256, attempt_dir, canonical_review=None, review_profile=adapter.PROFILE):
    """One explicit local action; SAVE prevalidates and replays the persisted pair.

    The external attempt directory must be new and outside the input root. It is
    retained on failure, including when the shared writer removes its unpublished
    temporary bundle. This function never cleans or overwrites canonical files.
    """
    selected_profile = _profiles(review_profile)[0]
    root, attempt_dir = Path(root).absolute(), Path(attempt_dir).absolute()
    _require(".." not in root.parts and ".." not in attempt_dir.parts,
             "Parent traversal is forbidden")
    _require(attempt_dir != root and not attempt_dir.is_relative_to(root),
             "Attempt evidence must be outside the input root")
    review, anchors, registration = deepcopy(review), deepcopy(anchors), deepcopy(registration)
    binding = (action, root, review, anchors, registration, expected_registration_sha256,
               expected_anchors_sha256, expected_runtime_sha256)
    with shared._directory(attempt_dir.parent) as parent:
        os.mkdir(attempt_dir.name, mode=0o700, dir_fd=parent)
        os.fsync(parent)
        with shared._directory(attempt_dir) as directory:
            _write(directory, "INTENT.json", {
                "profile": selected_profile, "action": action, "started_at_utc": _now(),
                "root": str(root), "canonical_review": canonical_review,
                "review_sha256": _digest(_canonical(review)),
                "expected_registration_sha256": expected_registration_sha256,
                "expected_anchors_sha256": expected_anchors_sha256,
                "expected_runtime_sha256": expected_runtime_sha256,
                "native_admission": False, "scientific_approval": False,
            })
            validations, saves = 0, 0
            saved = None
            stage = "authorization"
            try:
                _authorize(*binding, review_profile=review_profile)
                _require((action == "check") == (canonical_review is not None),
                         "Canonical review path is required only for check")
                if action == "check":
                    _require(read_review(root, canonical_review) == review,
                             "Persisted whole review differs")
                stage = "prevalidation"
                validations += 1
                result = adapter.validate_occurrence_review(
                    root, review, packet_path, proofs_path, anchors=anchors,
                    expected_anchors_sha256=expected_anchors_sha256, review_profile=review_profile)
                result_pin = _write(directory, "VALIDATION-RESULT.json", result)
                _result_limits(result, review_profile=review_profile)
                if action == "save":
                    stage = "shared_save"
                    saves += 1
                    saved = save_review(root, review)
                    relative = str(saved.relative_to(root))
                    _write(directory, "SAVED.json", {"review": relative, "returned_at_utc": _now()})
                    stage = "persisted_readback"
                    _require(read_review(root, relative) == review, "Saved whole review differs")
                    pair = {
                        name: {"sha256": _digest(shared.read_bytes(root, name))}
                        for name in (relative, str(Path(relative).with_name("review.md")))
                    }
                    _write(directory, "PERSISTED-PAIR.json", pair)
                    stage = "persisted_replay"
                    validations += 1
                    replay = adapter.check_occurrence_review(
                        root, relative, packet_path, proofs_path, anchors=anchors,
                        expected_anchors_sha256=expected_anchors_sha256, review_profile=review_profile)
                    _write(directory, "PERSISTED-VALIDATION-RESULT.json", replay)
                    _result_limits(replay, review_profile=review_profile)
                    _require(replay == result, "Persisted validation return differs")
                stage = "postchecks"
                _authorize(*binding, review_profile=review_profile)
                summary = {
                    "profile": selected_profile, "status": "LOCAL_ACTION_COMPLETED_NOT_ADMITTED",
                    "action": action, "finished_at_utc": _now(), "validation_result": result_pin,
                    "review": str(saved.relative_to(root)) if saved else canonical_review,
                    "v4_validation_calls_attempted": validations,
                    "shared_save_calls_attempted": saves, "postchecks": "MATCH",
                    "native_admission": False, "scientific_approval": False,
                    "calibration_credit": 0, "production_credit": 0,
                }
                _write(directory, "FINAL.json", summary)
                return summary
            except BaseException as error:
                _write(directory, "FAILURE.json", {
                    "profile": selected_profile, "status": "LOCAL_ACTION_FAILED_NOT_ADMITTED",
                    "action": action, "stage": stage, "finished_at_utc": _now(),
                    "error_type": type(error).__name__, "error": str(error),
                    "v4_validation_calls_attempted": validations,
                    "shared_save_calls_attempted": saves,
                    "save_returned_review": str(saved.relative_to(root)) if saved else None,
                    "postchecks": "NOT_COMPLETED", "native_admission": False,
                    "scientific_approval": False, "calibration_credit": 0, "production_credit": 0,
                })
                raise


def _json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            _require(key not in result, "Duplicate JSON key")
            result[key] = value
        return result

    def constant(value):
        raise ReviewError("Nonfinite JSON value: " + value)

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=sorted(ACTIONS))
    parser.add_argument("--review-profile", choices=adapter.PROFILES, default=adapter.PROFILE)
    for name in ("root", "review", "packet", "proofs", "anchors", "registration", "attempt-dir",
                 "expected-anchors-sha256", "expected-registration-sha256", "expected-runtime-sha256"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args(argv)
    root = Path(args.root)
    result = execute(
        args.action, root, shared.load_document(shared.read_bytes(root, args.review)),
        args.packet, args.proofs, anchors=_json(shared.read_bytes(root, args.anchors)),
        expected_anchors_sha256=args.expected_anchors_sha256,
        registration=_json(shared.read_bytes(root, args.registration)),
        expected_registration_sha256=args.expected_registration_sha256,
        expected_runtime_sha256=args.expected_runtime_sha256, attempt_dir=Path(args.attempt_dir),
        canonical_review=args.review if args.action == "check" else None,
        review_profile=args.review_profile,
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Expose one independently accepted original CHECK state without visiting its root.

Purpose/date: original20 metadata continuation, 2026-12-09; issues220/228/267.
Inputs: pinned CHECK completion, closed independent canary acceptance, rich actual
review, issued request, plan and retained executor context. Outputs: exclusively
new private standalone state and provenance; partial failures remain untouched.
This does not run CHECK/SAVE, acquire operation grants, inspect original source
bodies, issue a baseline acceptance, qualify current state or alter frozen code.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = "edgemech-accepted-original-check-state/v1-candidate"
CHECK = "edgemech-original-occurrence-check/v2-candidate"
CANARY = ["reviewer-a", "first-43"]
SLOTS = ("reviewer-a", "reviewer-b")
CASES = ("first-01", "first-28", "first-30", "first-32", "first-43",
         "fresh-04", "fresh-05", "fresh-14", "fresh-32", "fresh-47")
MAX_BYTES = 64 * 1024 * 1024
PIN_FIELDS = {"path", "sha256", "bytes"}
INPUTS = {"completion", "completion_acceptance", "independent_review", "operation_request",
          "operation_plan", "executor_context"}
FIELDS = {"schema", "original_root", "source_git_revision", "selection", "private_root",
          "output", "executor_session_id", "executor_turn_id", "initial_canary_acceptance"} | INPUTS
SETTINGS = {"model", "effort", "approval_policy", "approvals_reviewer", "sandbox_policy",
            "file_system_sandbox_policy", "permission_profile", "cwd"}


def require(value, message):
    if not value:
        raise ValueError(message)


def closed(value, fields, label):
    require(type(value) is dict and set(value) == fields, "Closed " + label)
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode()


def same(left, right):
    return canonical(left) == canonical(right)


def pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def document(raw):
    return json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda value: require(False, "Nonfinite JSON"))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def path_value(value):
    require(type(value) is str and Path(value).is_absolute() and str(Path(value)) == value
            and ".." not in Path(value).parts, "Canonical absolute path")
    return Path(value)


def directory(path):
    path = path_value(str(path))
    for ancestor in (path, *path.parents):
        info = ancestor.lstat()
        require(stat.S_ISDIR(info.st_mode), "Direct directory ancestors")
    require(path.stat().st_uid == os.getuid(), "Owned private directory")
    return path


def full_pin(pin):
    closed(pin, PIN_FIELDS, "pin")
    path_value(pin["path"])
    require(type(pin["sha256"]) is str and re.fullmatch(r"[0-9a-f]{64}", pin["sha256"]),
            "Exact SHA256")
    require(type(pin["bytes"]) is int and 0 < pin["bytes"] <= MAX_BYTES, "Bounded byte pin")
    return pin


def read_regular(path):
    path = path_value(str(path))
    directory(path.parent)
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid()
            and not before.st_mode & 0o022 and 0 < before.st_size <= MAX_BYTES,
            "Owned bounded regular input")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(fd)
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(MAX_BYTES + 1)
        after = os.fstat(fd)
    finally:
        os.close(fd)
    def identity(info):
        return (info.st_dev, info.st_ino, info.st_size, info.st_mode,
                info.st_uid, info.st_mtime_ns, info.st_ctime_ns)
    require(identity(before) == identity(opened) == identity(after) == identity(path.lstat())
            and len(raw) == before.st_size, "Input identity changed")
    return raw


def pin_raw(path, raw):
    return {"path": str(path), "sha256": digest(raw), "bytes": len(raw)}


class Inputs:
    def __init__(self):
        self.pins = {}

    def raw(self, pin):
        full_pin(pin)
        raw = read_regular(pin["path"])
        require(pin_raw(pin["path"], raw) == pin, "Input pin mismatch")
        previous = self.pins.setdefault(pin["path"], pin)
        require(previous == pin, "Conflicting input pin")
        return raw

    def doc(self, pin):
        return document(self.raw(pin))

    def recheck(self):
        for pin in tuple(self.pins.values()):
            self.raw(pin)


def projected_pin(value):
    require(type(value) is dict and PIN_FIELDS <= value.keys(), "Reviewed artifact pin")
    return full_pin({key: value[key] for key in PIN_FIELDS})


def state_shape(value, root, revision):
    closed(value, {"root", "head", "tree", "branch", "files", "index",
                   "canonical_files", "installed_files"}, "recorded state")
    require(value["root"] == root and value["head"] == revision, "Original state root/revision")
    require(all(type(value[key]) is dict for key in
                ("files", "index", "canonical_files", "installed_files")), "Whole state maps")
    require(same(value["canonical_files"], {key: row for key, row in value["files"].items()
                if key.startswith("reviews/structured/")}), "Whole canonical map")
    require(type(value["tree"]) is str and re.fullmatch(r"[0-9a-f]{40}", value["tree"])
            and type(value["branch"]) is str and value["branch"], "State Git identity")
    return value


def initial_canary(inputs, request, operation, completion, acceptance):
    """A later state needs its own acceptance and the preserved initial gate."""
    if request["selection"] == CANARY:
        require(request["initial_canary_acceptance"] is None
                and operation["canary_acceptance"] is None
                and completion["canary_acceptance"] is None,
                "Initial canary has no predecessor")
        require(acceptance["schema"] == CHECK + "/canary-acceptance", "Initial exact acceptance")
        return
    require(acceptance["schema"] == CHECK + "/check-acceptance", "Later exact CHECK acceptance")
    pin = full_pin(request["initial_canary_acceptance"])
    require(same(operation["canary_acceptance"], pin)
            and same(completion["canary_acceptance"], pin), "Preserved initial canary binding")
    accepted = closed(inputs.doc(pin), {"schema", "accepted", "completion", "request",
                                      "child_return", "postguard"}, "initial canary acceptance")
    require(accepted["schema"] == CHECK + "/canary-acceptance" and accepted["accepted"] is True
            and not same(accepted["completion"], request["completion"]),
            "Do not borrow initial acceptance for a later completion")
    prior, prior_request = inputs.doc(accepted["completion"]), inputs.doc(accepted["request"])
    require(prior["selection"] == CANARY
            and prior["status"] == "ONE_NATIVE_CHECK_RETURN_PRESERVED_NOT_ADMITTED"
            and same(prior["request"], accepted["request"])
            and same(prior["child_return"], accepted["child_return"])
            and same(prior["postguard"], accepted["postguard"])
            and same(prior["implementation"], completion["implementation"])
            and same(prior["binding_map"], completion["binding_map"])
            and prior["canary_acceptance"] is None,
            "Exact retained initial completion and same source/map")
    require(prior_request["schema"] == CHECK + "/request" and prior_request["operation"] == "check"
            and prior_request["issued"] is True and prior_request["issuer"] == "Root"
            and prior_request["canary_acceptance"] is None
            and same(prior_request["implementation"], completion["implementation"]),
            "Retained initial issued request")
    require(same(prior["recorded_poststate"]["installed_files"],
                 completion["recorded_poststate"]["installed_files"]), "Preserved canary installed bytes")


def validate(inputs, request):
    closed(request, FIELDS, "export request")
    require(request["schema"] == SCHEMA + "/request" and type(request["selection"]) is list
            and len(request["selection"]) == 2 and request["selection"][0] in SLOTS
            and request["selection"][1] in CASES, "Closed original two-slot ten-case selection")
    root = path_value(request["original_root"])
    require(type(request["source_git_revision"]) is str and
            re.fullmatch(r"[0-9a-f]{40}", request["source_git_revision"]), "Original revision")
    require(all(not path_value(request[name]["path"]).is_relative_to(root) for name in INPUTS),
            "Retained metadata inputs outside original root")
    docs = {name: inputs.doc(request[name]) for name in sorted(INPUTS)}
    completion, acceptance, review = (docs[name] for name in
                                     ("completion", "completion_acceptance", "independent_review"))
    operation, plan, context = (docs[name] for name in
                               ("operation_request", "operation_plan", "executor_context"))
    closed(acceptance, {"schema", "accepted", "completion", "request", "child_return", "postguard"},
           "exact CHECK acceptance")
    require(acceptance["accepted"] is True, "Independent accepted CHECK")
    require(same(acceptance["completion"], request["completion"])
            and same(acceptance["request"], request["operation_request"])
            and same(completion["request"], request["operation_request"])
            and same(completion["plan"], request["operation_plan"])
            and same(operation["plan"], request["operation_plan"]), "Completion/request/plan linkage")
    for name in ("child_return", "postguard"):
        full_pin(acceptance[name])
        require(same(acceptance[name], completion[name]), "Accepted terminal linkage")
    require(review.get("accepted") is True
            and same(projected_pin(review["completion"]), request["completion"])
            and same(projected_pin(review["request"]), request["operation_request"])
            and same(projected_pin(review["consumer_acceptance"]), request["completion_acceptance"]),
            "Rich independent acceptance linkage")
    require(completion["status"] == "ONE_NATIVE_CHECK_RETURN_PRESERVED_NOT_ADMITTED"
            and completion["selection"] == request["selection"]
            and plan["schema"] == CHECK + "/plan" and plan["selection"] == request["selection"]
            and plan["root"] == str(root), "Same bound original root and selection")
    require(operation["schema"] == CHECK + "/request" and operation["operation"] == "check"
            and operation["issuer"] == "Root" and operation["issued"] is True
            and same(operation["implementation"], completion["implementation"]), "Actual canary operation")
    initial_canary(inputs, request, operation, completion, acceptance)
    identity = review["exact_identity_and_source"]
    require(identity["selection"] == request["selection"]
            and identity["implementation"] == completion["implementation"]["sha256"]
            and identity["plan"] == request["operation_plan"]["sha256"]
            and identity["case"] == completion["case"]["sha256"]
            and identity["binding_map"] == completion["binding_map"]["sha256"]
            and identity["runtime_sha256"] == completion["runtime_sha256"], "Reviewed original identities")
    require(same(operation["executor_context"], request["executor_context"])
            and operation["executor_session_id"] == request["executor_session_id"]
            and operation["executor_turn_id"] == request["executor_turn_id"]
            and context["schema"] == "retained-current-root-context/v1"
            and context["thread_uuid"] == request["executor_session_id"]
            and context["actual_current_turn"] == request["executor_turn_id"]
            and review["request"]["Root_turn"] == request["executor_turn_id"], "Exact retained executor context")
    settings = closed(operation["executor_settings"], SETTINGS, "retained executor settings")
    payload = context["records"]["current_context"]["payload"]
    require(payload["turn_id"] == request["executor_turn_id"]
            and same({key: payload[key] for key in SETTINGS}, settings), "Unchanged eight retained controls")
    for name, expected in (("child_exit", 0), ("CHECK_cli_calls", 1), ("native_validation_calls", 1),
                           ("shared_SAVE_calls", 0), ("calibration_credit", 0), ("production_credit", 0)):
        require(type(completion[name]) is int and completion[name] == expected, "Typed completion counts")
    for name, expected in (("accepted_actual_CHECK_calls", 1), ("accepted_native_validation_calls", 1),
                           ("shared_SAVE_calls", 0), ("canonical_writes", 0),
                           ("calibration_credit", 0), ("production_credit", 0)):
        require(type(review[name]) is int and review[name] == expected, "Typed review counts")
    require(all(completion[name] is False for name in
                ("scientific_approval", "native_admission", "retry_authorized"))
            and all(review[name] is False for name in ("scientific_approval", "native_admission")),
            "No scientific admission or retry")
    state = state_shape(completion["recorded_poststate"], str(root), request["source_git_revision"])
    require(same(state, completion["before"]["states"]["selected"])
            and same(state, completion["after"]["states"]["selected"])
            and same(completion["before"], completion["after"]), "Exact entire before/after recorded state")
    require(all(not path_value(request["output"]).is_relative_to(path_value(row["root"]))
                for row in completion["before"]["states"].values()), "Output outside all original roots")
    preservation = review["complete_preservation"]
    require(preservation["recorded_poststate_equals_accepted_placement_and_after_selected"] is True
            and preservation["all_selected_protected_canonical_raw_index_installed_values_preserved"] is True
            and type(preservation[{"reviewer-a": "A_files", "reviewer-b": "B_files"}[
                request["selection"][0]]]) is int
            and preservation[{"reviewer-a": "A_files", "reviewer-b": "B_files"}[
                request["selection"][0]]] == len(state["files"]), "Independently reviewed complete state")
    return state


def flush(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish(path, value):
    raw = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                          0o400), "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    flush(path.parent)
    require(read_regular(path) == raw, "Persisted readback mismatch")
    return pin_raw(path, raw)


def export(request_path, expected_sha256):
    raw = read_regular(request_path)
    require(digest(raw) == expected_sha256, "Request hash mismatch")
    inputs = Inputs()
    request_pin = pin_raw(request_path, raw)
    request = inputs.doc(request_pin)
    state = validate(inputs, request)
    private = directory(request["private_root"])
    require(("scripts", "adhoc", ".temp") in tuple(zip(private.parts, private.parts[1:],
                                                       private.parts[2:])), "Declared private metadata tree")
    output = path_value(request["output"])
    require(output.parent == private and not output.is_relative_to(Path(request["original_root"]))
            and not os.path.lexists(output), "Exclusive private output outside original root")
    require(not any(Path(pin["path"]).is_relative_to(output) for pin in inputs.pins.values()),
            "Inputs and outputs disjoint")
    inputs.recheck()
    source = pin_raw(Path(__file__).absolute(), read_regular(Path(__file__).absolute()))
    output.mkdir(mode=0o700)
    flush(private)
    try:
        state_pin = publish(output / "RECORDED-POSTSTATE.json", state)
        require(same(document(read_regular(state_pin["path"])), state), "Whole-state readback equality")
        inputs.recheck()
        result = {"schema": SCHEMA + "/result", "status": "EXPORTED_ACCEPTED_RECORDED_STATE_ONLY",
                  "finished_at_utc": datetime.now(timezone.utc).isoformat(), "producer": source,
                  "request": request_pin, "inputs": sorted(inputs.pins.values(), key=lambda p: p["path"]),
                  "completion": request["completion"], "selector": "/recorded_poststate",
                  "selection": request["selection"], "recorded_poststate": state_pin,
                  "whole_state_equal": True, "baseline_acceptance_produced": False,
                  "current_root_observed": False, "native_calls": 0, "scientific_approval": False,
                  "native_admission": False, "calibration_credit": 0, "production_credit": 0}
        return publish(output / "PROVENANCE.json", result)
    except BaseException as error:
        publish(output / "FAILURE.json", {"schema": SCHEMA + "/failure",
                "error_type": type(error).__name__, "partial_outputs_preserved": True,
                "retry_authorized": False, "request": request_pin, "producer": source})
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--request-sha256", required=True)
    args = parser.parse_args()
    print(json.dumps(export(args.request, args.request_sha256), sort_keys=True))


if __name__ == "__main__":
    main()

"""One original occurrence CHECK, 2026-12-09; issues 220/228/267.

Separately reviewed plan, additive registration placement, and native CHECK are
three explicit invocations. No transition, batch, SAVE, retry or scientific
approval is implicit. Private paths and identities come from exact reviewed
records. The unchanged external preservation and lease libraries are pinned;
neither their globals nor their main/dispatch functions are patched.

Inputs: exact source/request pins, accepted current owner state, original case
metadata and existing pair, current Root controls, native runtime and sources.
Outputs: exclusive external plan/placement/CHECK evidence; placement alone may
add one CHECK-only registration. Native CHECK writes only its external attempt.
Historical SAVE receipts and scientific records remain unchanged.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import subprocess
import sys
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType

SCHEMA = "edgemech-original-occurrence-check/v2-candidate"
PROFILE = "edgemech-occurrence-review/v4-inspection-role-union-nonpaper-applicability-candidate/v1"
REGPROFILE = "edgemech-occurrence-local-role-union-nonpaper-applicability-action-binding/v1-candidate"
LOCAL_PROFILE = "edgemech-occurrence-local-role-union-nonpaper-applicability-actions/v1-candidate"
HOST = ("5867f0c276b7ff7cb174ad126c309dc078f158c25833229a32ced130bd6014bf", 47613)
IO = ("e912028139bd692c5a62c0d4689f21302d0de0847480690d3556dc32655fdba2", 44208)
ENTRY = ("3bc0984b600dd8d3ea505119d5f364b055ccda0bd73e8fcafd03b71d7772ae77", 481)
LOCAL = ("6d1fc2d3e30b733544635b1dc9d0fa122160345b5b056290506c3347ddeb64fd", 15030)
MAX_BYTES = 64 * 1024 * 1024
SETTINGS = {"model", "effort", "approval_policy", "approvals_reviewer", "sandbox_policy",
            "file_system_sandbox_policy", "permission_profile", "cwd"}
REQUEST_FIELDS = {"schema", "operation", "implementation", "plan", "source_review", "data_review",
                  "issued", "issuer", "issued_at_utc", "grants", "executor_context",
                  "executor_settings", "executor_session_id", "executor_turn_id",
                  "attempt", "placement", "placement_acceptance", "canary_acceptance"}
PLAN_FIELDS = {"schema", "selection", "root", "installed_root", "control_root",
               "host_library", "io_library", "entry", "local_action", "case",
               "registration", "registration_destination", "baseline", "baseline_acceptance",
               "raw_index", "raw_index_mode", "protected", "lease",
               "binding_map", "binding_map_acceptance"}
CASE_FIELDS = {"reviewer", "case_id", "review_id", "repository", "source_git_revision",
               "review", "anchors", "packet", "proofs", "review_sha256", "anchors_sha256",
               "runtime_sha256", "protocol", "protocol_id", "source_inputs",
               "yaml", "markdown", "accepted_validation", "save_acceptance"}
REG_FIELDS = {"profile", "registration_id", "review_profile", "root", "git_head", "repository",
              "review_sha256", "anchors_sha256", "runtime_sha256", "protocol", "protocol_id",
              "actions", "storage_authorization"}
SLOTS = ("reviewer-a", "reviewer-b")
CASES = ("first-01", "first-28", "first-30", "first-32", "first-43",
         "fresh-04", "fresh-05", "fresh-14", "fresh-32", "fresh-47")
CANARY = ["reviewer-a", "first-43"]
DEPENDENCIES = ("host_library", "io_library", "entry", "local_action")


def require(value, message):
    if not value:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode()


def same(left, right):
    return canonical(left) == canonical(right)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def closed(value, keys, name):
    require(type(value) is dict and set(value) == keys, "Closed " + name)
    return value


def sha(value):
    require(type(value) is str and len(value) == 64
            and all(c in "0123456789abcdef" for c in value), "SHA256 required")
    return value


def absolute(value):
    require(type(value) is str and Path(value).is_absolute()
            and str(Path(value)) == value and ".." not in Path(value).parts, "Canonical absolute path")
    path = Path(value)
    for parent in path.parents:
        require(stat.S_ISDIR(parent.lstat().st_mode), "Direct directory ancestors required")
    return path


def directory(value):
    path = absolute(value)
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid(), "Owned direct directory")
    return path


def relative(value):
    require(type(value) is str and value and "\\" not in value and "\n" not in value
            and "\x00" not in value, "Relative path required")
    path = Path(value)
    require(not path.is_absolute() and str(path) == value
            and not any(part in {".", "..", ".git"} for part in path.parts), "Unsafe relative path")
    return path


def full_pin(pin):
    closed(pin, {"path", "sha256", "bytes"}, "pin")
    absolute(pin["path"])
    sha(pin["sha256"])
    require(type(pin["bytes"]) is int and 0 <= pin["bytes"] <= MAX_BYTES, "Bounded bytes")
    return pin


def read_regular(pin):
    full_pin(pin)
    path = Path(pin["path"])
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid()
            and before.st_size == pin["bytes"] and not before.st_mode & 0o022,
            "Owned exact regular non-writable-by-others input")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(descriptor)
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            raw = stream.read(MAX_BYTES + 1)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    def identity(info):
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
                info.st_ctime_ns, info.st_mode, info.st_uid)
    require(identity(before) == identity(opened) == identity(after) == identity(path.lstat())
            and len(raw) == pin["bytes"] and digest(raw) == pin["sha256"], "Stable exact input")
    return raw


def pairs(rows):
    result = {}
    for key, value in rows:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def nonfinite(value):
    raise ValueError("Nonfinite JSON: " + value)


class Inputs:
    def __init__(self):
        self.pins = {}

    def raw(self, pin):
        raw = read_regular(pin)
        require(same(self.pins.setdefault(pin["path"], deepcopy(pin)), pin), "Rebound input")
        return raw

    def document(self, pin):
        value = json.loads(self.raw(pin), object_pairs_hook=pairs, parse_constant=nonfinite)
        require(type(value) is dict, "Object required")
        canonical(value)
        return value

    def recheck(self):
        for pin in list(self.pins.values()):
            self.raw(pin)


def library(inputs, pin, expected, name):
    require((pin["sha256"], pin["bytes"]) == expected, "Exact unchanged external library")
    module = ModuleType(name)
    module.__file__ = pin["path"]
    exec(compile(inputs.raw(pin), pin["path"], "exec"), vars(module))
    return module


def grants(operation):
    require(operation in {"plan", "place", "check"}, "Closed explicit operation")
    return {"registration_write": int(operation == "place"), "CHECK": int(operation == "check"),
            "native_validation": int(operation == "check"), "shared_SAVE": 0, "SAVE": 0,
            "author": 0, "new_quotes": 0, "scoring": 0}


def state_shape(base, root):
    closed(base, {"root", "head", "tree", "branch", "files", "index",
                  "canonical_files", "installed_files"}, "owner baseline")
    require(base["root"] == root and all(type(base[k]) is dict for k in
            ("files", "index", "canonical_files", "installed_files")), "Exact owner maps")
    require(base["canonical_files"] == {k: v for k, v in base["files"].items()
                                       if k.startswith("reviews/structured/")}, "Whole canonical map")
    for field in ("head", "tree"):
        require(type(base[field]) is str and len(base[field]) == 40
                and all(c in "0123456789abcdef" for c in base[field]), "Exact Git identity")
    require(type(base["branch"]) is str and base["branch"], "Exact branch")
    return base


def binding_tuple(inputs, pin, root, base):
    raw = inputs.raw(pin)
    rel = str(Path(pin["path"]).relative_to(root))
    relative(rel)
    row = base["files"][rel]
    require(row["sha256"] == pin["sha256"] and row["bytes"] == pin["bytes"]
            and type(row["mode"]) is int and row["mode"] in {0o400, 0o600, 0o644, 0o755}
            and stat.S_IMODE(Path(pin["path"]).lstat().st_mode) == row["mode"],
            "Input versus accepted whole owner tuple")
    return raw


def registration_value(case, root, base, registration):
    closed(registration, REG_FIELDS, "native CHECK registration")
    require(type(registration["registration_id"]) is str and registration["registration_id"].strip(),
            "New explicit registration identity")
    expected = {"profile": REGPROFILE, "registration_id": registration["registration_id"],
                "review_profile": PROFILE, "root": str(root), "git_head": base["head"],
                "repository": case["repository"], "review_sha256": case["review_sha256"],
                "anchors_sha256": case["anchors_sha256"], "runtime_sha256": case["runtime_sha256"],
                "protocol": case["protocol"], "protocol_id": case["protocol_id"],
                "actions": ["check"], "storage_authorization": None}
    require(same(registration, expected), "Exact CHECK-only registration; SAVE is forbidden")
    return registration


def selected_original(inputs, plan):
    """Closed20 metadata only; unselected scientific bodies are not opened."""
    mapping = closed(inputs.document(plan["binding_map"]),
                     {"schema", "profile", "roots", "entries"}, "original20 binding map")
    require(mapping["schema"] == SCHEMA + "/binding-map" and mapping["profile"] == PROFILE,
            "Original20 map profile")
    acceptance = closed(inputs.document(plan["binding_map_acceptance"]),
                        {"schema", "accepted", "candidate"}, "original20 map acceptance")
    require(acceptance["schema"] == SCHEMA + "/binding-map-acceptance"
            and acceptance["accepted"] is True
            and same(acceptance["candidate"], plan["binding_map"]), "Exact independently accepted map")
    roots = closed(mapping["roots"], set(SLOTS), "two original roots")
    for row in roots.values():
        closed(row, {"root", "installed_root", "source_git_revision"}, "original root binding")
        directory(row["root"])
        directory(row["installed_root"])
        require(type(row["source_git_revision"]) is str
                and len(row["source_git_revision"]) == 40
                and all(c in "0123456789abcdef" for c in row["source_git_revision"]), "Original source revision")
    left, right = (Path(roots[slot]["root"]) for slot in SLOTS)
    require(not left.is_relative_to(right) and not right.is_relative_to(left), "Distinct original roots")
    require(type(mapping["entries"]) is list and len(mapping["entries"]) == 20, "Exactly twenty entries")
    entries, identities, pairs_seen, case_paths = {}, set(), set(), set()
    for row in mapping["entries"]:
        closed(row, {"selection", "case"}, "original20 entry")
        selection = row["selection"]
        require(type(selection) is list and len(selection) == 2
                and selection[0] in SLOTS and selection[1] in CASES, "Closed original20 selection")
        key = tuple(selection)
        require(key not in entries, "Duplicate original20 slot")
        case = closed(inputs.document(row["case"]), CASE_FIELDS, "original case metadata")
        original = roots[selection[0]]
        root = Path(original["root"])
        require([case["reviewer"], case["case_id"]] == selection
                and case["repository"] == "CultureBotAI/EdgeMech"
                and case["source_git_revision"] == original["source_git_revision"], "Cross-bound original identity")
        review_id = case["review_id"]
        require(type(review_id) is str and review_id and relative(review_id).name == review_id
                and review_id not in identities and row["case"]["path"] not in case_paths,
                "Unique original review and metadata identity")
        identities.add(review_id)
        case_paths.add(row["case"]["path"])
        require(type(case["source_inputs"]) is list
                and len({pin["path"] for pin in case["source_inputs"]}) == len(case["source_inputs"]),
                "Unique original source pin list")
        for pin in [case[k] for k in ("review", "anchors", "packet", "proofs", "yaml", "markdown")] + case["source_inputs"]:
            full_pin(pin)
            require(Path(pin["path"]).is_relative_to(root), "Original pin belongs to its mapped root")
        for field in ("review_sha256", "anchors_sha256", "runtime_sha256"):
            sha(case[field])
        for field, filename in (("yaml", "review.yaml"), ("markdown", "review.md")):
            expected = str(root / "reviews/structured" / review_id / filename)
            require(case[field]["path"] == expected and expected not in pairs_seen, "Forty unique original pair pins")
            pairs_seen.add(expected)
        full_pin(case["accepted_validation"])
        require(inputs.document(case["save_acceptance"]).get("accepted") is True,
                "Original map retains accepted SAVE binding")
        entries[key] = (row, case)
    require(set(entries) == {(slot, case) for slot in SLOTS for case in CASES}, "Complete original20 domain")
    selection = plan["selection"]
    require(type(selection) is list and len(selection) == 2
            and all(type(v) is str for v in selection) and tuple(selection) in entries, "One closed selection")
    row, case = entries[tuple(selection)]
    original = roots[selection[0]]
    require(same(plan["case"], row["case"]) and plan["root"] == original["root"]
            and plan["installed_root"] == original["installed_root"], "Selected map binding differs")
    return case


def validate_case(inputs, plan, base):
    root = Path(plan["root"])
    case = selected_original(inputs, plan)
    require(type(case["review_id"]) is str and case["review_id"]
            and relative(case["review_id"]).name == case["review_id"], "Review identity")
    require(case["source_git_revision"] == base["head"]
            and case["repository"] == "CultureBotAI/EdgeMech", "Original root/head/repository")
    for key in ("review_sha256", "anchors_sha256", "runtime_sha256"):
        sha(case[key])
    review = inputs.document(case["review"])
    anchors = inputs.document(case["anchors"])
    require(digest(canonical(review)) == case["review_sha256"]
            and digest(canonical(anchors)) == case["anchors_sha256"], "Whole original review/anchors")
    require(review["review_id"] == case["review_id"] and review["repository"] == case["repository"]
            and review["source"]["git_revision"] == case["source_git_revision"]
            and review["source"]["state"] == "working_tree", "Original review identity")
    require(anchors["protocol"] == case["protocol"] and anchors["protocol_id"] == case["protocol_id"],
            "Original protocol")
    declared = review["source"]["inputs"]
    require(type(declared) is list and len(declared) == len(case["source_inputs"])
            and len({row["path"] for row in declared}) == len(declared), "Unique complete source declarations")
    source_map = {row["path"]: row["sha256"] for row in declared}
    require(same(source_map, anchors["source_inputs"]), "Exact original source union")
    require(len(case["source_inputs"]) == len(source_map), "Complete source pin count")
    actual = {}
    for pin in case["source_inputs"]:
        binding_tuple(inputs, pin, root, base)
        rel = str(Path(pin["path"]).relative_to(root))
        require(rel not in actual, "Duplicate source pin")
        actual[rel] = pin["sha256"]
    require(same(actual, source_map), "All original declared source pins")
    for key in ("review", "anchors", "packet", "proofs", "yaml", "markdown"):
        binding_tuple(inputs, case[key], root, base)
    pair = root / "reviews/structured" / case["review_id"]
    require(case["yaml"]["path"] == str(pair / "review.yaml")
            and case["markdown"]["path"] == str(pair / "review.md"), "Exact existing pair")
    for key in ("yaml", "markdown"):
        rel = str(Path(case[key]["path"]).relative_to(root))
        require(same(base["canonical_files"][rel], base["files"][rel]), "Canonical pair membership")
    accepted = inputs.document(case["save_acceptance"])
    require(accepted.get("accepted") is True, "Accepted original SAVE/readback dependency")
    result = inputs.document(case["accepted_validation"])
    require(result["profile"] == PROFILE, "Exact accepted validation profile")
    result_limits(result)
    return case


def result_limits(result):
    require(result["status"] == "OFFLINE_V4_INSPECTION_CANDIDATE_VALIDATED_NOT_ADMITTED",
            "Exact nested validation status")
    for name in ("protocol_admitted", "native_capability_enabled", "native_profile_admitted",
                 "scientific_approval", "context_scientifically_verified"):
        require(result[name] is False, "No nested scientific admission")
    for name in ("kg_admissions", "calibration_credit", "production_credit"):
        require(type(result[name]) is int and result[name] == 0, "No nested credit")


def validate_request(inputs, request_pin, own_pin):
    request = closed(inputs.document(request_pin), REQUEST_FIELDS, "CHECK controller request")
    operation = request["operation"]
    require(request["schema"] == SCHEMA + "/request" and request["issuer"] == "Root", "Root request schema")
    require(same(request["grants"], grants(operation)), "Typed separate operation grants")
    if operation == "plan":
        require(request["issued"] is False and request["issued_at_utc"] is None, "Unissued dry plan")
    else:
        when = datetime.fromisoformat(request["issued_at_utc"])
        require(request["issued"] is True and when.tzinfo is not None
                and when <= datetime.now(timezone.utc), "Measured nonfuture Root issuance")
    require(same(request["implementation"], own_pin), "Exact executed implementation")
    inputs.raw(own_pin)
    plan = closed(inputs.document(request["plan"]), PLAN_FIELDS, "CHECK plan")
    require(plan["schema"] == SCHEMA + "/plan", "Plan schema")
    for key, expected in (("host_library", HOST), ("io_library", IO),
                          ("entry", ENTRY), ("local_action", LOCAL)):
        require((plan[key]["sha256"], plan[key]["bytes"]) == expected, "Exact dependency: " + key)
        inputs.raw(plan[key])
    source = inputs.document(request["source_review"])
    require(source.get("source_readiness") is True
            and same(source["implementation"], own_pin)
            and same(source["dependencies"], {k: plan[k] for k in
                     ("host_library", "io_library", "entry", "local_action")}), "Independent source acceptance")
    data = closed(inputs.document(request["data_review"]),
                  {"schema", "accepted", "request_projection"}, "request acceptance")
    require(data["schema"] == SCHEMA + "/acceptance" and data["accepted"] is True
            and same(data["request_projection"], {k: v for k, v in request.items() if k != "data_review"}),
            "Independent exact operation-data acceptance")
    root = directory(plan["root"])
    installed = directory(plan["installed_root"])
    control = directory(plan["control_root"])
    for left, right in ((root, installed), (root, control), (installed, control)):
        require(not left.is_relative_to(right) and not right.is_relative_to(left), "Disjoint roots")
    attempt = absolute(request["attempt"])
    require(attempt.parent == control and attempt.name == "actual-" + operation + "-01",
            "Fixed separate exclusive attempt")
    require(not os.path.lexists(attempt), "Occupied attempt; no retry")
    base = state_shape(inputs.document(plan["baseline"]), plan["root"])
    accepted = inputs.document(plan["baseline_acceptance"])
    require(accepted.get("accepted") is True and same(accepted["recorded_poststate"], plan["baseline"]),
            "Genuine accepted current owner state")
    require(plan["entry"]["path"] == str(root / "scripts/adhoc/run_occurrence_profile_canary_20261201.py")
            and plan["local_action"]["path"] == str(root / "src/edgemech/occurrence_profile.py"),
            "Native entry and local source from exact original root")
    for key in ("entry", "local_action"):
        binding_tuple(inputs, plan[key], root, base)
    case = validate_case(inputs, plan, base)
    registration = registration_value(case, root, base, inputs.document(plan["registration"]))
    destination = relative(plan["registration_destination"])
    require(len(destination.parts) == 3 and destination.parts[0] == ".temp"
            and destination.name == "CHECK-REGISTRATION.json", "One new additive metadata namespace")
    namespace = str(destination.parent) + "/"
    require(not any(p == str(destination.parent) or p.startswith(namespace) for p in base["files"]),
            "Registration namespace must be new")
    require(str(destination) not in base["index"], "Never replace a tracked input")
    require(type(plan["protected"]) is list, "Finite explicit protected roots")
    roots = {str(root), str(installed), str(control)}
    for row in plan["protected"]:
        closed(row, {"root", "installed_root", "baseline", "raw_index", "raw_index_mode"}, "protected root")
        other = directory(row["root"])
        require(str(other) not in roots and not other.is_relative_to(control)
                and not control.is_relative_to(other), "Distinct protected root")
        roots.add(str(other))
        state_shape(inputs.document(row["baseline"]), row["root"])
    for pin in (own_pin, plan["host_library"], plan["io_library"], request["plan"],
                request_pin, request["source_review"], request["data_review"], plan["registration"]):
        require(not Path(pin["path"]).is_relative_to(root), "New control must remain outside original root")
    if operation == "check":
        full_pin(request["placement"])
        full_pin(request["placement_acceptance"])
    else:
        require(request["placement"] is None and request["placement_acceptance"] is None,
                "No implicit placement/check transition")
    if plan["selection"] == CANARY:
        require(request["canary_acceptance"] is None, "Initial canary has no predecessor CHECK")
    elif request["canary_acceptance"] is not None:
        full_pin(request["canary_acceptance"])
    else:
        require(operation != "check", "Noncanary CHECK requires accepted actual canary")
    inputs.request_pin = deepcopy(request_pin)
    return request, plan, case, base, registration


def raw_index_guard(inputs, host, root, pin, mode):
    require(type(mode) is int and mode in {0o400, 0o600, 0o644}, "Raw index mode")
    raw = inputs.raw(pin)
    path = Path(host.git(Path(root), "rev-parse", "--git-path", "index").decode().strip())
    if not path.is_absolute():
        path = Path(root) / path
    require(path.resolve() == Path(pin["path"]).resolve()
            and stat.S_IMODE(path.lstat().st_mode) == mode, "Exact current raw index")
    return digest(raw)


def guard(inputs, host, plan, base):
    states, indices, errors = {}, {}, []
    rows = [("selected", plan, lambda: base)] + [
        (row["root"], row, lambda row=row: inputs.document(row["baseline"]))
        for row in plan["protected"]]
    for name, row, baseline in rows:
        for field, check in ((states, lambda row=row, baseline=baseline: host.state(
                Path(row["root"]), Path(row["installed_root"]), baseline())),
                (indices, lambda row=row: raw_index_guard(inputs, host, row["root"],
                 row["raw_index"], row["raw_index_mode"]))):
            try:
                field[name] = check()
            except BaseException as error:
                errors.append(error)
    for check in (inputs.recheck, host.recheck, host.interpreter_guard):
        try:
            check()
        except BaseException as error:
            errors.append(error)
    if errors:
        raise BaseExceptionGroup("Whole preservation checks refused", errors)
    return {"states": states, "raw_indices": indices}


def registration_state(plan, base):
    after = deepcopy(base)
    row = plan["registration"]
    after["files"][plan["registration_destination"]] = {
        "sha256": row["sha256"], "bytes": row["bytes"], "mode": 0o400}
    return after


def placement_state(inputs, request, plan, base):
    receipt = inputs.document(request["placement"])
    acceptance = inputs.document(request["placement_acceptance"])
    expected = registration_state(plan, base)
    require(acceptance.get("accepted") is True
            and same(acceptance["completion"], request["placement"]), "Independently accepted actual placement")
    require(receipt["status"] == "ONE_CHECK_REGISTRATION_PLACED_NO_NATIVE_CALL"
            and same(receipt["plan"], request["plan"])
            and same(receipt["implementation"], request["implementation"])
            and receipt["metadata_lease_exited"] is True and type(receipt["native_calls"]) is int
            and receipt["native_calls"] == 0 and receipt["retry_authorized"] is False,
            "Actual separately completed placement only")
    require(same(receipt["recorded_poststate"], expected)
            and receipt["written"] == [plan["registration_destination"]]
            and same(receipt["before"]["states"]["selected"], base)
            and same(receipt["after"]["states"]["selected"], expected), "Exact actual one-file transition")
    other_before = deepcopy(receipt["before"])
    other_before["states"]["selected"] = expected
    require(same(other_before, receipt["after"]), "No unrelated placement change")
    return expected


def check_argv(host, plan, case, registration):
    root = Path(plan["root"])
    def rel(key):
        return str(Path(case[key]["path"]).relative_to(root))
    return [str(host.P), "-B", plan["entry"]["path"], "check", "--review-profile", PROFILE,
            "--root", str(root), "--review", rel("yaml"), "--packet", rel("packet"),
            "--proofs", rel("proofs"), "--anchors", rel("anchors"),
            "--registration", plan["registration_destination"],
            "--attempt-dir", str(Path(plan["control_root"]) / "native-check-01"),
            "--expected-anchors-sha256", case["anchors_sha256"],
            "--expected-registration-sha256", digest(canonical(registration)),
            "--expected-runtime-sha256", case["runtime_sha256"]]


def environment(plan):
    root = Path(plan["root"])
    return {"PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1",
            "PYTHONPATH": str(root / "src") + ":" + plan["installed_root"] + ":" + str(root / "scripts/adhoc")}


def now():
    return datetime.now(timezone.utc).isoformat()


def attempt_start(io, attempt, value):
    require(not os.path.lexists(attempt), "Occupied attempt; no retry")
    attempt.mkdir(mode=0o700)
    io.flush_directory(attempt.parent)
    io.publish(attempt / "INTENT.json", value)


def final_checks(inputs, host, plan, base, operation_error=None):
    errors = [] if operation_error is None else [operation_error]
    post = None
    # Both guards are attempted even after child or source failure.
    for check in (lambda: inputs.recheck(), lambda: guard(inputs, host, plan, base)):
        try:
            value = check()
            if value is not None:
                post = value
        except BaseException as error:
            errors.append(error)
    return post, errors


def fail(io, attempt, errors, calls, post, child_code=None):
    io.publish(attempt / "FAILURE.json", {"finished_at_utc": now(),
               "errors": [{"type": type(e).__name__, "message": str(e)} for e in errors],
               "CHECK_launch_attempts": calls, "child_returncode": child_code,
               "postguard_completed": post is not None, "partial_evidence_preserved": True,
               "retry_authorized": False})
    raise BaseExceptionGroup("Original CHECK boundary refused", errors)


def place(inputs, host, io, request, plan, base):
    attempt = Path(request["attempt"])
    destination = Path(plan["root"]) / plan["registration_destination"]
    expected = registration_state(plan, base)
    lease = closed(plan["lease"], {"claw_root", "sources"}, "lease runtime")
    claw = directory(lease["claw_root"])
    sources = closed(lease["sources"], {"plugins", "plugins.lock_manager",
                                      "plugins.repository_settings"}, "lease import sources")
    for name, pin in sources.items():
        require(Path(pin["path"]).is_relative_to(claw), "Pinned lease source under exact CLAW")
        inputs.raw(pin)
        require(name not in sys.modules, "Lease import preloaded")
    old_path, old_modules = tuple(sys.path), set(sys.modules)
    written, post, errors = [], None, []
    started = False
    try:
        sys.path[:0] = [str(claw), str(claw / "src")]
        with io.bounded(120):
            before = guard(inputs, host, plan, base)
            require(not os.path.lexists(destination.parent), "New registration namespace occupied")
            require(not os.path.lexists(attempt), "Placement attempt occupied")
            with io.metadata_lease(claw):
                for name, pin in sources.items():
                    require(name in sys.modules and Path(sys.modules[name].__file__).absolute()
                            == Path(pin["path"]), "Exact configured lease import origin")
                inputs.recheck()
                before = guard(inputs, host, plan, base)
                require(not os.path.lexists(destination.parent), "Registration namespace raced")
                attempt_start(io, attempt, {"started_at_utc": now(), "operation": "place",
                              "plan": request["plan"], "before": before, "native_calls": 0})
                started = True
                operation_error = None
                try:
                    io.remaining()
                    destination.parent.mkdir(mode=0o700)
                    io.flush_directory(destination.parent.parent)
                    io.exclusive_bytes(destination, inputs.raw(plan["registration"]), 0o400)
                    written.append(plan["registration_destination"])
                except BaseException as error:
                    operation_error = error
                post, errors = final_checks(inputs, host, plan, expected, operation_error)
        # Context-manager exit happens before the completion claims lease exit.
    except BaseException as error:
        errors.append(error)
    finally:
        sys.path[:] = old_path
        for name in set(sys.modules) - old_modules:
            module = sys.modules[name]
            origin = getattr(module, "__file__", None)
            if name == "plugins" or name.startswith("plugins.") or (
                    origin and Path(origin).is_relative_to(claw)):
                del sys.modules[name]
        if started:
            final_post, final_errors = final_checks(inputs, host, plan, expected)
            post = final_post if final_post is not None else post
            errors.extend(final_errors)
    if errors:
        if started:
            fail(io, attempt, errors, 0, post)
        raise BaseExceptionGroup("Placement preflight refused", errors)
    require(started and written == [plan["registration_destination"]], "Exactly one registration")
    completion = {"status": "ONE_CHECK_REGISTRATION_PLACED_NO_NATIVE_CALL", "finished_at_utc": now(),
                  "plan": request["plan"], "implementation": request["implementation"],
                  "written": written, "before": before, "after": post, "recorded_poststate": expected,
                  "metadata_lease_exited": True, "native_calls": 0, "retry_authorized": False}
    io.publish(attempt / "COMPLETION.json", completion)
    return completion


def invoke(argv, plan, attempt):
    with (attempt / "stdout").open("xb") as stdout, (attempt / "stderr").open("xb") as stderr:
        try:
            child = subprocess.run(argv, cwd=plan["root"], env={**os.environ, **environment(plan)},
                                   stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                                   timeout=600, check=False)
            return child.returncode
        finally:
            stdout.flush()
            stderr.flush()
            os.fsync(stdout.fileno())
            os.fsync(stderr.fileno())


def interpret(host, inputs, plan, case, argv):
    native = Path(plan["control_root"]) / "native-check-01"
    require(not os.path.lexists(native / "FAILURE.json"), "Native failure retained")
    pins = {}
    for name in ("INTENT.json", "VALIDATION-RESULT.json", "FINAL.json"):
        raw = host.read_regular(native / name)
        pin = {"path": str(native / name), "sha256": digest(raw), "bytes": len(raw)}
        pins[name] = pin
    verify_native_records(inputs, plan, case, argv, pins)
    return pins


def verify_native_records(inputs, plan, case, argv, pins):
    closed(pins, {"INTENT.json", "VALIDATION-RESULT.json", "FINAL.json"}, "native CHECK artifacts")
    native = Path(plan["control_root"]) / "native-check-01"
    documents = {}
    for name, pin in pins.items():
        require(pin["path"] == str(native / name), "Exact saved native artifact location")
        documents[name] = inputs.document(pin)
    final = documents["FINAL.json"]
    require(final["profile"] == LOCAL_PROFILE
            and final["status"] == "LOCAL_ACTION_COMPLETED_NOT_ADMITTED"
            and final["action"] == "check" and final["review"] == argv[argv.index("--review") + 1]
            and type(final["v4_validation_calls_attempted"]) is int
            and final["v4_validation_calls_attempted"] == 1
            and type(final["shared_save_calls_attempted"]) is int
            and final["shared_save_calls_attempted"] == 0 and final["postchecks"] == "MATCH",
            "Exactly CHECK, one validation, zero shared SAVE")
    for key in ("native_admission", "scientific_approval"):
        require(final[key] is False, "No admission")
    for key in ("calibration_credit", "production_credit"):
        require(type(final[key]) is int and final[key] == 0, "No credit")
    result_pin = pins["VALIDATION-RESULT.json"]
    require(same(final["validation_result"], {**result_pin, "path": "VALIDATION-RESULT.json"}),
            "Native final names exact validation")
    result = documents["VALIDATION-RESULT.json"]
    result_limits(result)
    require(same(result, inputs.document(case["accepted_validation"])), "Whole original nested result")
    intent = documents["INTENT.json"]
    require(intent["action"] == "check" and intent["root"] == plan["root"]
            and intent["profile"] == LOCAL_PROFILE
            and intent["canonical_review"] == final["review"]
            and intent["review_sha256"] == case["review_sha256"]
            and intent["expected_runtime_sha256"] == case["runtime_sha256"]
            and intent["expected_anchors_sha256"] == case["anchors_sha256"]
            and intent["expected_registration_sha256"] == argv[argv.index("--expected-registration-sha256") + 1]
            and intent["native_admission"] is False and intent["scientific_approval"] is False,
            "Exact native CHECK intent")


def canary_gate(inputs, host, request, plan, case, base):
    """Read the accepted old CHECK; never rerun it or inherit its root runtime."""
    if plan["selection"] == CANARY:
        require(request["canary_acceptance"] is None, "Canary predecessor must be null")
        return
    full_pin(request["canary_acceptance"])
    acceptance = closed(inputs.document(request["canary_acceptance"]),
                        {"schema", "accepted", "completion", "request", "child_return", "postguard"},
                        "actual canary acceptance")
    require(acceptance["schema"] == SCHEMA + "/canary-acceptance"
            and acceptance["accepted"] is True, "Independently accepted actual canary")
    previous = closed(inputs.document(acceptance["request"]), REQUEST_FIELDS, "canary request")
    when = datetime.fromisoformat(previous["issued_at_utc"])
    require(previous["schema"] == SCHEMA + "/request" and previous["operation"] == "check"
            and previous["issuer"] == "Root" and previous["issued"] is True
            and when.tzinfo is not None and when <= datetime.now(timezone.utc)
            and same(previous["grants"], grants("check"))
            and same(previous["implementation"], request["implementation"])
            and previous["canary_acceptance"] is None, "Same-source actually issued canary CHECK")
    previous_data = closed(inputs.document(previous["data_review"]),
                           {"schema", "accepted", "request_projection"}, "canary request acceptance")
    require(previous_data["schema"] == SCHEMA + "/acceptance" and previous_data["accepted"] is True
            and same(previous_data["request_projection"],
                     {k: v for k, v in previous.items() if k != "data_review"}), "Exact accepted canary request")
    prior_plan = closed(inputs.document(previous["plan"]), PLAN_FIELDS, "canary plan")
    require(prior_plan["schema"] == SCHEMA + "/plan" and prior_plan["selection"] == CANARY
            and same(prior_plan["binding_map"], plan["binding_map"])
            and same(prior_plan["binding_map_acceptance"], plan["binding_map_acceptance"]),
            "Same frozen complete map and designated canary")
    original = selected_original(inputs, prior_plan)
    source = inputs.document(previous["source_review"])
    require(source.get("source_readiness") is True
            and same(source["implementation"], request["implementation"])
            and same(source["dependencies"], {k: prior_plan[k] for k in DEPENDENCIES}),
            "Exact canary source review")
    for key in DEPENDENCIES:
        require(same({k: prior_plan[key][k] for k in ("sha256", "bytes")},
                     {k: plan[key][k] for k in ("sha256", "bytes")}), "Same immutable dependency bytes")
        if key in {"host_library", "io_library"}:
            require(same(prior_plan[key], plan[key]), "Same external preservation libraries")
    completion = inputs.document(acceptance["completion"])
    require(completion["status"] == "ONE_NATIVE_CHECK_RETURN_PRESERVED_NOT_ADMITTED"
            and same(completion["implementation"], request["implementation"])
            and same(completion["request"], acceptance["request"])
            and same(completion["plan"], previous["plan"])
            and same(completion["case"], prior_plan["case"])
            and completion["selection"] == CANARY
            and same(completion["binding_map"], plan["binding_map"])
            and completion["profile"] == PROFILE
            and completion["runtime_sha256"] == original["runtime_sha256"]
            and same(completion["dependencies"], {k: prior_plan[k] for k in DEPENDENCIES}),
            "Actual canary implementation, original identity, profile and runtime binding")
    for key, expected in (("child_exit", 0), ("CHECK_cli_calls", 1), ("native_validation_calls", 1),
                          ("shared_SAVE_calls", 0), ("calibration_credit", 0), ("production_credit", 0)):
        require(type(completion[key]) is int and completion[key] == expected, "Typed actual canary count")
    require(completion["native_admission"] is False and completion["scientific_approval"] is False
            and completion["retry_authorized"] is False, "No canary admission or retry")
    attempt = Path(previous["attempt"])
    require(attempt == Path(prior_plan["control_root"]) / "actual-check-01"
            and acceptance["completion"]["path"] == str(attempt / "COMPLETION.json")
            and acceptance["child_return"]["path"] == str(attempt / "CHILD-RETURN.json")
            and acceptance["postguard"]["path"] == str(attempt / "POST-GUARD.json")
            and same(completion["child_return"], acceptance["child_return"])
            and same(completion["postguard"], acceptance["postguard"]), "Actual canary receipt locations")
    require(not os.path.lexists(attempt / "FAILURE.json"), "Canary failure cannot qualify expansion")
    child = inputs.document(acceptance["child_return"])
    post = inputs.document(acceptance["postguard"])
    registration = registration_value(original, Path(prior_plan["root"]),
        {"head": original["source_git_revision"]}, inputs.document(prior_plan["registration"]))
    argv = check_argv(host, prior_plan, original, registration)
    require(type(child["returncode"]) is int and child["returncode"] == 0
            and type(child["CHECK_cli_calls"]) is int and child["CHECK_cli_calls"] == 1
            and child["retry_authorized"] is False and same(child["argv"], argv), "Actual unchanged CHECK terminal")
    require(post["matched"] is True and type(post["child_returncode"]) is int
            and post["child_returncode"] == 0
            and same(post["state"], completion["after"])
            and same(completion["before"], completion["after"])
            and same(completion["recorded_poststate"], completion["after"]["states"]["selected"])
            and same(completion["pair"], {k: original[k] for k in ("yaml", "markdown")}),
            "Actual whole preservation and original pair")
    prior_state = state_shape(completion["recorded_poststate"], prior_plan["root"])
    require(same(prior_state["installed_files"], base["installed_files"]),
            "Shared installed bytes differ from actual canary; separate qualification required")
    require(case["runtime_sha256"] == inputs.document(plan["case"])["runtime_sha256"],
            "Selected original runtime stays separately bound")
    verify_native_records(inputs, prior_plan, original, argv, completion["native_artifacts"])
    inputs.recheck()


def check(inputs, host, io, request, plan, case, base, registration):
    canary_gate(inputs, host, request, plan, case, base)
    current = placement_state(inputs, request, plan, base)
    destination = Path(plan["root"]) / plan["registration_destination"]
    placed = {**plan["registration"], "path": str(destination)}
    inputs.raw(placed)
    require(stat.S_IMODE(destination.lstat().st_mode) == 0o400, "Placed registration mode")
    attempt = Path(request["attempt"])
    native = Path(plan["control_root"]) / "native-check-01"
    require(not os.path.lexists(native), "Native attempt occupied; no retry")
    argv = check_argv(host, plan, case, registration)
    before = guard(inputs, host, plan, current)
    require(not os.path.lexists(native), "Native attempt raced")
    attempt_start(io, attempt, {"started_at_utc": now(), "operation": "check",
                  "plan": request["plan"], "argv": argv, "cwd": plan["root"],
                  "environment": environment(plan), "before": before, "retry_authorized": False})
    code, operation_error = None, None
    try:
        code = invoke(argv, plan, attempt)  # Exactly one invocation; never SAVE or retry.
    except BaseException as error:
        operation_error = error
    try:
        if operation_error is None:
            io.publish(attempt / "CHILD-RETURN.json", {"returned_at_utc": now(), "returncode": code,
                       "CHECK_cli_calls": 1, "argv": argv, "retry_authorized": False})
        else:
            io.publish(attempt / "CHILD-EXCEPTION.json", {"observed_at_utc": now(),
                       "error_type": type(operation_error).__name__, "error": str(operation_error),
                       "CHECK_launch_attempts": 1, "returncode": None, "retry_authorized": False})
    except BaseException as error:
        operation_error = error if operation_error is None else BaseExceptionGroup(
            "Child and recording failed", [operation_error, error])
    finally:
        post, errors = final_checks(inputs, host, plan, current, operation_error)
    io.publish(attempt / "POST-GUARD.json", {"observed_at_utc": now(), "matched": not errors,
               "state": post, "child_returncode": code})
    if not errors and code != 0:
        errors.append(ValueError("Native CHECK returned nonzero; no retry"))
    if errors:
        fail(io, attempt, errors, 1, post, code)
    try:
        native_pins = interpret(host, inputs, plan, case, argv)
    except BaseException as error:
        post, errors = final_checks(inputs, host, plan, current, error)
        fail(io, attempt, errors, 1, post, code)
    post, errors = final_checks(inputs, host, plan, current)
    if errors:
        fail(io, attempt, errors, 1, post, code)
    completion = {"status": "ONE_NATIVE_CHECK_RETURN_PRESERVED_NOT_ADMITTED",
                  "finished_at_utc": now(), "plan": request["plan"], "implementation": request["implementation"],
                  "request": inputs.request_pin, "selection": plan["selection"], "case": plan["case"],
                  "binding_map": plan["binding_map"], "profile": PROFILE,
                  "runtime_sha256": case["runtime_sha256"],
                  "dependencies": {k: plan[k] for k in DEPENDENCIES},
                  "canary_acceptance": request["canary_acceptance"],
                  "child_exit": code, "CHECK_cli_calls": 1, "native_validation_calls": 1,
                  "shared_SAVE_calls": 0, "native_artifacts": native_pins, "before": before, "after": post,
                  "recorded_poststate": current, "pair": {key: case[key] for key in ("yaml", "markdown")},
                  "native_admission": False, "scientific_approval": False,
                  "calibration_credit": 0, "production_credit": 0, "retry_authorized": False}
    for key, name in (("child_return", "CHILD-RETURN.json"), ("postguard", "POST-GUARD.json")):
        path = attempt / name
        raw = host.read_regular(path)
        completion[key] = {"path": str(path), "sha256": digest(raw), "bytes": len(raw)}
        inputs.raw(completion[key])
    inputs.recheck()
    io.publish(attempt / "COMPLETION.json", completion)
    return completion


def run(request_pin, own_pin):
    inputs = Inputs()
    request, plan, case, base, registration = validate_request(inputs, request_pin, own_pin)
    host = library(inputs, plan["host_library"], HOST, "unchanged_original_state_library")
    io = library(inputs, plan["io_library"], IO, "unchanged_original_metadata_library")
    host.check_context(request)
    host.interpreter_guard()
    inputs.recheck()
    if request["operation"] == "plan":
        output = {"status": "PROSPECTIVE_CHECK_PLAN_NO_OPERATION", "plan": request["plan"],
                  "implementation": own_pin, "registration_state_prediction": registration_state(plan, base),
                  "prospective_argv": check_argv(host, plan, case, registration),
                  "placement": None, "native_calls": 0, "issued": False}
        attempt = Path(request["attempt"])
        attempt_start(io, attempt, {"started_at_utc": now(), "operation": "plan", "native_calls": 0})
        inputs.recheck()
        io.publish(attempt / "PLAN.json", output)
        return output
    if request["operation"] == "place":
        return place(inputs, host, io, request, plan, base)
    return check(inputs, host, io, request, plan, case, base, registration)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--request-sha256", required=True)
    args = parser.parse_args(argv)
    source = Path(__file__).absolute()
    request = args.request.absolute()
    own_pin = {"path": str(source), "sha256": args.source_sha256, "bytes": source.lstat().st_size}
    request_pin = {"path": str(request), "sha256": args.request_sha256, "bytes": request.lstat().st_size}
    result = run(request_pin, own_pin)
    print(json.dumps({"status": result["status"], "native_admission": False}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

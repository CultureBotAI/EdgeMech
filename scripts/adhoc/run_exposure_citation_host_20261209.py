"""Registered citation host, 2026-12-09; issues 220/228/267.

Inputs: separately reviewed private host request, exact legacy qualification plan,
external citation registration and source pins. Output: one exclusive private
attempt with INTENT, POST-GUARD, bare CITATION-RESULT and host RESULT (or FAILURE).
No implicit batch, retry, scientific approval, SAVE or original-root write.

The unchanged predecessor host is an explicitly pinned external library. Its
main/execute_stage are never called or modified. New source and registration are
not members of the historical authorship freeze. All private paths/identities
remain in reviewed input records. Run only after independent source/data review.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import stat
import sys
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from types import FunctionType, ModuleType

SCHEMA = "edgemech-exposure-citation-host/v2-candidate"
ACTION = "replay_exposure_final_citations"
DONOR_SHA = "5867f0c276b7ff7cb174ad126c309dc078f158c25833229a32ced130bd6014bf"
DONOR_BYTES = 47613
CITATION_SHA = "e824e5b2d6d197d3dcc610b17f0ae3d4ac60dca389d8e7a094b02799db152c30"
CITATION_BYTES = 29919
MAX_BYTES = 64 * 1024 * 1024
REQUEST_FIELDS = {
    "schema", "issued", "issuer", "issued_at_utc", "action", "grants",
    "implementation", "plan", "source_review", "data_review", "executor_context",
    "executor_settings", "executor_session_id", "executor_turn_id", "control_root", "attempt",
}
PLAN_FIELDS = {
    "schema", "action", "qualification_action", "native_plan",
    "donor", "citation_consumer", "citation_registration", "qualification_context",
}
CONTEXT_FIELDS = {
    "executor_context", "executor_settings", "executor_session_id", "executor_turn_id",
}
QUALIFICATION_CONTEXT_FIELDS = {"schema", "requests"} | CONTEXT_FIELDS
GRANTS = {
    "qualify_original_roots": 2, "qualify_stage": 1, "parent_replay": 1,
    "citation_projection": 1, "check_final": 1, "intrinsic_complete_final_replay": 1,
    "standalone_validate_final": 0, "SAVE": 0, "seal": 0, "scientist": 0,
    "acquisition": 0, "original_root_write": 0, "canonical_write": 0,
    "calibration": 0, "production": 0,
}
RECEIPT_FIELDS = {
    "schema", "status", "mode", "selected_case", "config", "implementation", "native_sources",
    "source_provenance", "manifest", "final_seal", "audit", "stage_context", "original_saved_at",
    "native_runtime", "reviewer", "parent_correspondence", "seal_check", "canary",
    "prior_canary_observed_at_utc", "denominator", "rows", "canonical_evidence_inventory",
    "counts", "inputs", "sealed_input_union", "original_input_unions", "call_scope",
    "source_wide_quote_allocation", "canonical_pairs_verified", "canonical_persistence",
    "native_admission", "scientific_approval", "calibration_credit", "production_credit",
    "finalizer_integration", "observed_at_utc", "execution",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def same(left, right):
    return canonical(left) == canonical(right)


def closed(value, fields, label):
    require(type(value) is dict and set(value) == fields, "Closed " + label + " required")
    return value


def full_pin(value):
    closed(value, {"path", "sha256", "bytes"}, "full pin")
    path = value["path"]
    require(type(path) is str and Path(path).is_absolute()
            and str(Path(path)) == path and ".." not in Path(path).parts, "Absolute canonical pin")
    digest = value["sha256"]
    require(type(digest) is str and len(digest) == 64
            and all(c in "0123456789abcdef" for c in digest), "SHA256 pin")
    require(type(value["bytes"]) is int and 0 < value["bytes"] <= MAX_BYTES, "Bounded pin size")
    return value


def read_regular(pin):
    """Same owned, stable, no-follow/nonblocking handle boundary as predecessor."""
    full_pin(pin)
    path = Path(pin["path"])
    current = Path(path.anchor)
    for part in path.parts[1:-1]:
        current /= part
        info = current.lstat()
        require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode), "Indirect ancestor")
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid()
            and before.st_size == pin["bytes"], "Owned exact regular input")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(fd)
        require((before.st_dev, before.st_ino) == (opened.st_dev, opened.st_ino), "Input handle changed")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(MAX_BYTES + 1)
        after = os.fstat(fd)
    finally:
        os.close(fd)
    def identity(info):
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
                info.st_ctime_ns, info.st_mode, info.st_uid)
    require(identity(before) == identity(after) == identity(path.lstat())
            and len(raw) == pin["bytes"]
            and hashlib.sha256(raw).hexdigest() == pin["sha256"], "Input bytes/identity changed")
    return raw


def _pairs(rows):
    result = {}
    for key, value in rows:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def _invalid(value):
    raise ValueError("Nonfinite JSON: " + value)


class Inputs:
    def __init__(self):
        self.pins = {}

    def raw(self, pin):
        raw = read_regular(pin)
        require(self.pins.setdefault(pin["path"], deepcopy(pin)) == pin, "Rebound input")
        return raw

    def document(self, pin):
        value = json.loads(self.raw(pin), object_pairs_hook=_pairs, parse_constant=_invalid)
        require(type(value) is dict, "JSON object required")
        canonical(value)
        return value

    def recheck(self):
        for pin in list(self.pins.values()):
            self.raw(pin)


class Modules:
    """Own only named new outer/host imports; never patch a native dispatch."""
    def __init__(self, inputs):
        self.inputs = inputs
        self.loaded = {}

    def load(self, name, pin):
        require(name not in sys.modules and name not in self.loaded, "Preloaded/repeated module")
        raw = self.inputs.raw(pin)
        spec = importlib.util.spec_from_file_location(name, pin["path"])
        require(spec is not None, "Python module source required")
        module = importlib.util.module_from_spec(spec)
        self.loaded[name] = module
        sys.modules[name] = module
        exec(compile(raw, pin["path"], "exec"), vars(module))
        return module

    def close(self):
        errors = []
        for name, module in reversed(list(self.loaded.items())):
            if sys.modules.get(name) is not module:
                errors.append(ValueError("Owned module registry changed: " + name))
            else:
                del sys.modules[name]
                del self.loaded[name]
        if errors:
            raise ExceptionGroup("Outer module cleanup refused", errors)


def issued(value):
    require(value["issued"] is True and value["issuer"] == "Root", "Issued Root request")
    when = datetime.fromisoformat(value["issued_at_utc"])
    require(when.tzinfo is not None and when <= datetime.now(timezone.utc), "Nonfuture issuance")


def validate_records(inputs, request_pin, own_pin):
    request = closed(inputs.document(request_pin), REQUEST_FIELDS, "citation host request")
    require(request["schema"] == SCHEMA + "/request" and request["action"] == ACTION,
            "Citation-only request")
    issued(request)
    require(same(request["grants"], GRANTS), "Exact typed citation-only grants")
    require(same(request["implementation"], own_pin), "Executed host source differs")
    inputs.raw(own_pin)
    plan = closed(inputs.document(request["plan"]), PLAN_FIELDS, "citation host plan")
    require(plan["schema"] == SCHEMA + "/plan" and plan["action"] == ACTION
            and plan["qualification_action"] == "check_final", "Explicit check_final qualification")
    for key, digest, size in (("donor", DONOR_SHA, DONOR_BYTES),
                              ("citation_consumer", CITATION_SHA, CITATION_BYTES)):
        full_pin(plan[key])
        require(plan[key]["sha256"] == digest and plan[key]["bytes"] == size,
                "Reviewed external source differs: " + key)
        inputs.raw(plan[key])
    source = inputs.document(request["source_review"])
    require(source["source_readiness"] is True
            and same(source["implementation"], own_pin)
            and same(source["donor"], plan["donor"])
            and same(source["citation_consumer"], plan["citation_consumer"]),
            "Independent exact host source acceptance")
    data = closed(inputs.document(request["data_review"]),
                  {"schema", "accepted", "request_projection"}, "host data acceptance")
    require(data["schema"] == SCHEMA + "/acceptance" and data["accepted"] is True
            and same(data["request_projection"], {k: v for k, v in request.items() if k != "data_review"}),
            "Independent exact host request projection")
    native = inputs.document(plan["native_plan"])
    require(native["action"] == "check_final", "Only inner check_final")
    require(len({own_pin["path"], plan["donor"]["path"], plan["citation_consumer"]["path"]}) == 3,
            "Distinct host/donor/citation source files")
    return request, plan, native


def qualification_view(request, plan):
    """Explicit adapter only; no serialized request or original record is rewritten."""
    require(request["action"] == ACTION and plan["qualification_action"] == "check_final",
            "No arbitrary native action mapping")
    view = deepcopy(request)
    view["action"] = "check_final"
    return view


def historical_qualification_view(inputs, donor, request, plan, native):
    """Bind retained qualification identity without relabeling it as current.

    Only prepare_root receives this view. The outer request and check_final
    phase retain the actual current executor context. All original request
    bytes, composed registration and sealed parent correspondence stay fixed.
    """
    retained = closed(inputs.document(plan["qualification_context"]),
                      QUALIFICATION_CONTEXT_FIELDS, "historical qualification context")
    require(retained["schema"] == SCHEMA + "/historical-qualification-context",
            "Explicit historical qualification schema")
    require(same(retained["executor_session_id"], request["executor_session_id"])
            and same(retained["executor_settings"], request["executor_settings"]),
            "Historical qualification changed executor or controls")
    expected = {slot: native["per_root"][slot]["request"] for slot in donor.SLOTS}
    require(same(retained["requests"], expected), "Historical qualification request pins differ")
    # Keep the historical context among all success/failure rechecks, in
    # addition to the unchanged donor's own safe retained-context check.
    inputs.document(retained["executor_context"])
    donor.check_context(retained)
    for slot in donor.SLOTS:
        original = inputs.document(expected[slot])
        require(all(same(original[key], retained[key]) for key in CONTEXT_FIELDS),
                "Historical qualification request context differs: " + slot)
    view = qualification_view(request, plan)
    for key in CONTEXT_FIELDS:
        view[key] = deepcopy(retained[key])
    return view


def prepare_original_roots(inputs, donor, caller, request, plan, native):
    donor.check_context(request)
    historical = historical_qualification_view(inputs, donor, request, plan, native)
    return {slot: donor.prepare_root(caller, slot, native["per_root"][slot], historical)
            for slot in donor.SLOTS}


def boundaries(donor, request, plan, native, own_pin):
    donor.check_context(request)
    donor.interpreter_guard()
    control = donor.root_path(request["control_root"])
    require(Path.cwd() == control, "Exact reviewed control cwd")
    rel = donor.relative(request["attempt"])
    require(len(rel.parts) == 1 and rel.name.startswith("actual-citation-"), "One citation attempt child")
    attempt = control / rel
    require(not os.path.lexists(attempt), "Attempt occupied; no retry")
    view = qualification_view(request, plan)
    host = donor.check_plan(native, view, control)
    # External consumer/source/request records are not members of protected native registries.
    protected = [host]
    for row in native["per_root"].values():
        rq = donor.document(donor.held(row["request"]))
        protected.extend(Path(rq[k]) for k in ("root", "execution_root", "installed_root"))
    stage_rq = donor.document(donor.held(native["stage"]["request"]))
    protected.extend(Path(stage_rq[k]) for k in ("root", "execution_root", "installed_root"))
    for pin in (own_pin, plan["donor"], plan["citation_consumer"], plan["citation_registration"]):
        for root in protected:
            require(not Path(pin["path"]).is_relative_to(root), "External source/registration in frozen root")
    return control, attempt, host, view


def stage_and_registration(inputs, donor, citation, request, plan, native, prepared, host, control):
    donor.check_layout(native, prepared, host, control)
    donor.checked_registration(native, prepared)
    stage = donor.prepare_stage(native, qualification_view(request, plan), prepared, host, control)
    require(stage["outputs"] == {} and stage["request"]["operation"] == "check_final"
            and set(stage["request"]["operands"]) == {"seal_pin"}, "No target outputs or other operation")
    external = citation.External()
    reg = citation._registration_record(external, plan["citation_registration"])
    require(same(reg["implementation"], plan["citation_consumer"])
            and same(reg["phase_request"], stage["request_pin"])
            and all(same(reg["sources"][k], stage["request"][k])
                    for k in ("phase", "implementation", "parent_adapter")),
            "Citation registration/native qualification binding differs")
    inputs.raw(plan["citation_registration"])
    # Consumer owns full config/graph/semantic replay checks at its single actual call.
    return stage, reg, external


def module_identity(module, pin, function):
    require(type(module) is ModuleType and Path(module.__file__).absolute() == Path(pin["path"]),
            "External module origin differs")
    fn = getattr(module, function)
    require(type(fn) is FunctionType and fn.__globals__ is vars(module)
            and Path(fn.__code__.co_filename).absolute() == Path(pin["path"])
            and fn.__code__.co_name == function, "External callable/global identity differs")


def all_checks(checks):
    errors = []
    for check in checks:
        try:
            check()
        except BaseException as exc:
            errors.append(exc)
    if errors:
        raise BaseExceptionGroup("Final source/qualification checks refused", errors)


def execute_citation(inputs, modules, donor, citation, plan, native, prepared, stage, caller, scope):
    """Retained qualification sequence, explicit new dispatch, unconditional rechecks."""
    graphs = {}
    primary = comparison = phase = parent = stage_caller = host_shape = None
    initial = donor.check_host_modules(native, caller, scope)
    outer = {donor.__name__: donor, citation.__name__: citation, __name__: sys.modules[__name__]}
    outer_shape = scope._shape(outer)
    original_path = tuple(sys.path)

    def restored():
        require(tuple(sys.path) == original_path and scope._STACK == [], "Scope/path not restored")
        if phase is not None:
            require(phase._ACTIVE is None, "Stage phase not restored")

    def host_check():
        donor.check_host_modules(native, caller, scope, comparison, primary, host_shape,
                                 stage_caller=stage_caller, phase=phase, parent=parent)

    def graph_check(graph):
        with scope.activate(graph):
            scope.require_active(graph)

    try:
        for slot in donor.SLOTS:
            graphs[slot] = scope.construct_graph(caller, **prepared[slot])
            donor.check_host_modules(native, caller, scope, retained=initial)
        primary = graphs[native["primary_slot"]]
        with scope.activate(primary):
            comparison = modules.load("compare_scientific_context_composed_20261208",
                                      native["modules"]["consumer"])
        phase = modules.load("adjudicator_stage_phase_20261208", native["modules"]["phase"])
        parent = modules.load("adjudication_exposure_parents_20261208", native["modules"]["parent"])
        stage_caller = modules.load("_adjudicator_stage_caller", native["modules"]["caller"])
        host_shape = donor.check_host_modules(native, caller, scope, comparison, primary,
                                             stage_caller=stage_caller, phase=phase, parent=parent)
        graph = phase.qualify_stage(stage_caller, scope,
                                    request_pin=stage["request_pin"], request=stage["request"])
        host_check()
        def relative_pin(key):
            return {
                "path": str(Path(native["host_documents"][key]["path"]).relative_to(native["host_root"])),
                "sha256": native["host_documents"][key]["sha256"],
            }
        kwargs = {
            "root": Path(primary.request["root"]), "execution_root": Path(native["host_root"]),
            "registration_pin": relative_pin("parent_registration"),
            "context_pin": relative_pin("parent_context"), "consumer": comparison,
            "reader_modules": {slot: g.sealer for slot, g in graphs.items()},
            "reader_scopes": graphs, "enabled": True,
        }
        module_identity(citation, plan["citation_consumer"], ACTION)
        result = citation.replay_exposure_final_citations(
            phase, graph, parent_adapter=parent, parent_kwargs=kwargs,
            registration_pin=plan["citation_registration"])
        return result, {
            "qualifications": {s: g.qualification for s, g in graphs.items()},
            "stage_qualification": graph.qualification,
            "qualification_calls": {s: 1 for s in donor.SLOTS} | {"adjudicator": 1},
            "citation_calls": 1,
        }
    finally:
        checks = [restored, host_check, lambda: scope._same_shape(outer, outer_shape),
                  lambda: module_identity(citation, plan["citation_consumer"], ACTION),
                  caller.recheck, donor.recheck, inputs.recheck]
        if stage_caller is not None:
            checks.append(stage_caller.recheck)
        checks.extend(lambda g=g: graph_check(g) for g in graphs.values())
        all_checks(checks)


def verify_receipt(receipt, plan, registration):
    closed(receipt, RECEIPT_FIELDS, "bare citation receipt")
    require(receipt["schema"] == "edgemech-exposure-final-citation-replay/v1-candidate"
            and receipt["status"] == "EXPOSURE_FINAL_CITATIONS_VERIFIED_NOT_ADMITTED",
            "Exact citation receipt schema/status")
    for key, expected in (
        ("implementation", plan["citation_consumer"]), ("config", registration["config"]),
        ("native_sources", registration["sources"]), ("mode", registration["mode"]),
        ("selected_case", registration["case_id"]), ("canary", registration["canary"]),
        ("execution", {"registration": plan["citation_registration"],
                       "phase_request": registration["phase_request"]}),
        ("call_scope", {"check_final": 1, "intrinsic_complete_final_replay": 1,
                        "complete_parent_open": 1, "standalone_validate_final": 0}),
        ("native_admission", False), ("scientific_approval", False),
        ("calibration_credit", 0), ("production_credit", 0), ("canonical_pairs_verified", 0),
        ("canonical_persistence", "not_attempted"),
        ("source_provenance", "separately_registered_after_original_authorship"),
        ("finalizer_integration", "not_implemented"),
    ):
        require(same(receipt[key], expected), "Citation result binding/limit differs: " + key)
    return receipt


def guarded_action(donor, attempt, before, protected_check, stage_check, action, verify, intent,
                   final_check):
    """No successful bare receipt is published before the action and postguards pass."""
    attempt.mkdir(mode=0o700)
    donor.save(attempt / "INTENT.json", intent)
    action_error = None
    receipt = details = None
    try:
        try:
            receipt, details = action()
        except BaseException as exc:
            action_error = exc
        observations = {}
        def protected():
            observations["protected"] = protected_check()
            require(same(observations["protected"], before["protected"]), "Original/host postguard differs")
        def stage():
            observations["stage"] = stage_check()
            require(same(observations["stage"], before["stage"]), "Read-only stage postguard differs")
        all_checks([protected, stage])
        if action_error is None:
            verify(receipt)
        final_check()
        donor.save(attempt / "POST-GUARD.json", {
            "status": "MATCH_NO_TARGET_DELTA", "before": before, "after": observations,
            "declared_outputs": {}, "operation_returned": action_error is None,
        })
        if action_error is not None:
            raise action_error
        bare = donor.save(attempt / "CITATION-RESULT.json", receipt)
        require(same(donor.document(donor.read_regular(bare["path"], bare["sha256"], bare["bytes"])),
                     receipt), "Bare saved receipt differs")
        envelope = {
            "schema": SCHEMA + "/result", "status": "CITATION_REPLAY_COMPLETED_NOT_ADMITTED",
            "citation_result": bare, "qualification_evidence": details,
            "executor_context": deepcopy(intent["executor_context"]),
            "historical_qualification_context": deepcopy(intent["historical_qualification_context"]),
            "operation": ACTION, "input_recheck": "MATCH", "whole_owner_postguard": "MATCH_NO_TARGET_DELTA",
            "emitted_target_outputs": {}, "finished_at_utc": datetime.now(timezone.utc).isoformat(),
            "SAVE": 0, "seal": 0, "scientist": 0, "acquisition": 0, "canonical_write": 0,
            "scientific_approval": False, "protocol_admission": False,
            "calibration_credit": 0, "production_credit": 0, "retry_authorized": False,
        }
        return donor.save(attempt / "RESULT.json", envelope)
    except BaseException as exc:
        donor.save(attempt / "FAILURE.json", {
            "status": "CITATION_ACTION_OR_POSTGUARD_REFUSED", "accepted": False,
            "operation_returned": action_error is None,
            "original_error": None if action_error is None else type(action_error).__name__ + ": " + str(action_error),
            "error": type(exc).__name__ + ": " + str(exc),
            "partial_outputs_preserved": True, "retry_authorized": False,
        })
        raise


def run(request_pin, own_pin):
    inputs = Inputs()
    request, plan, native = validate_records(inputs, request_pin, own_pin)
    modules = Modules(inputs)
    try:
        donor = modules.load("_registered_stage_host", plan["donor"])
        control, attempt, host, _ = boundaries(donor, request, plan, native, own_pin)
        caller = modules.load("_exposure_host_caller", native["modules"]["caller"])
        prepared = prepare_original_roots(inputs, donor, caller, request, plan, native)
        citation = modules.load("_registered_exposure_citations", plan["citation_consumer"])
        stage, registration, external = stage_and_registration(
            inputs, donor, citation, request, plan, native, prepared, host, control)
        before = {"protected": donor.preservation(native, prepared),
                  "stage": donor.stage_preservation(native, stage)}
        scope = modules.load("exposure_reader_scopes_20261208", native["modules"]["scope"])

        def protected_check():
            all_checks([donor.interpreter_guard, caller.recheck, donor.recheck,
                        inputs.recheck, external.recheck])
            return donor.preservation(native, prepared)

        result = guarded_action(
            donor, attempt, before, protected_check,
            lambda: donor.stage_preservation(native, stage),
            lambda: execute_citation(inputs, modules, donor, citation, plan, native, prepared, stage, caller, scope),
            lambda receipt: verify_receipt(receipt, plan, registration),
            {"schema": SCHEMA + "/intent", "started_at_utc": datetime.now(timezone.utc).isoformat(),
             "request": request_pin, "implementation": own_pin, "plan": request["plan"],
             "executor_context": request["executor_context"],
             "historical_qualification_context": plan["qualification_context"],
             "grants": request["grants"],
             "retry_authorized": False},
            lambda: all_checks([inputs.recheck, modules.close]),
        )
        return result
    finally:
        all_checks([inputs.recheck, modules.close])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--request-sha256", required=True)
    args = parser.parse_args()
    require(sys.dont_write_bytecode and sys.flags.isolated, "Required -I -B")
    own = Path(__file__).absolute()
    request = args.request
    own_pin = {"path": str(own), "sha256": args.source_sha256, "bytes": own.lstat().st_size}
    request_pin = {"path": str(request), "sha256": args.request_sha256, "bytes": request.lstat().st_size}
    print(json.dumps(run(request_pin, own_pin), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()

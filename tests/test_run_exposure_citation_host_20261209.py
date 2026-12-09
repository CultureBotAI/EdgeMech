"""Offline citation-host controls, 2026-12-09; issues 220/228/267.

All roots, registrations and callable graphs below are synthetic. No private
legacy host/native source is imported. These tests establish adapter/control
behavior, not real StageGraph qualification or scientific replay.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import unittest
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "scripts/adhoc/run_exposure_citation_host_20261209.py"
if "--host-source" in sys.argv:
    i = sys.argv.index("--host-source")
    SOURCE = Path(sys.argv[i + 1])
    del sys.argv[i:i + 2]
spec = importlib.util.spec_from_file_location("_citation_host_test_subject", SOURCE)
host = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = host
spec.loader.exec_module(host)


def pin(path):
    raw = path.read_bytes()
    return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = value if type(value) is bytes else (json.dumps(value, sort_keys=True) + "\n").encode()
    with path.open("xb") as stream:
        stream.write(raw)
    return pin(path)


def save(path, value):
    result = write(path, value)
    path.chmod(0o400)
    return result


def document(raw):
    return json.loads(raw)


def read(path, expected=None, size=None):
    raw = Path(path).read_bytes()
    if expected is not None:
        assert hashlib.sha256(raw).hexdigest() == expected
    if size is not None:
        assert len(raw) == size
    return raw


def fixture_module(path, text, name):
    write(path, text.encode())
    module = ModuleType(name)
    module.__file__ = str(path)
    exec(compile(text, str(path), "exec"), vars(module))
    return module


class Records:
    def __init__(self, root):
        self.root = root
        self.own = write(root / "host.py", b"# synthetic host\n")
        self.donor = write(root / "donor.py", b"# synthetic donor\n")
        self.citation = write(root / "citation.py", b"# synthetic citation\n")
        self.native = write(root / "native.json", {"action": "check_final"})
        self.registration = write(root / "registration.json", {"synthetic": True})
        self.qualification_context = write(root / "qualification-context.json", {"synthetic": True})
        self.plan = {
            "schema": host.SCHEMA + "/plan", "action": host.ACTION,
            "qualification_action": "check_final", "native_plan": self.native,
            "donor": self.donor, "citation_consumer": self.citation,
            "citation_registration": self.registration,
            "qualification_context": self.qualification_context,
        }
        self.source = {
            "source_readiness": True, "implementation": self.own,
            "donor": self.donor, "citation_consumer": self.citation,
        }
        self.request = {
            "schema": host.SCHEMA + "/request", "issued": True, "issuer": "Root",
            "issued_at_utc": "2026-01-01T00:00:00+00:00", "action": host.ACTION,
            "grants": deepcopy(host.GRANTS), "implementation": self.own,
            "plan": None, "source_review": None, "data_review": None,
            "executor_context": {"synthetic": True}, "executor_settings": {"synthetic": True},
            "executor_session_id": "synthetic-root", "executor_turn_id": "synthetic-turn",
            "control_root": str(root), "attempt": "actual-citation-01",
        }

    def freeze(self):
        self.request["plan"] = write(self.root / "plan.json", self.plan)
        self.request["source_review"] = write(self.root / "source-review.json", self.source)
        review = {
            "schema": host.SCHEMA + "/acceptance", "accepted": True,
            "request_projection": {k: v for k, v in self.request.items() if k != "data_review"},
        }
        self.request["data_review"] = write(self.root / "data-review.json", review)
        return write(self.root / "request.json", self.request)

    @contextmanager
    def pinned_fixture_sources(self):
        with patch.object(host, "DONOR_SHA", self.donor["sha256"]), \
             patch.object(host, "DONOR_BYTES", self.donor["bytes"]), \
             patch.object(host, "CITATION_SHA", self.citation["sha256"]), \
             patch.object(host, "CITATION_BYTES", self.citation["bytes"]):
            yield


class RootTest(unittest.TestCase):
    def setUp(self):
        # Final suites supply a durable external TMPDIR. Ordinary focused use
        # falls back to retained checkout state, never the system /tmp default.
        default = Path(__file__).resolve().parents[1] / ".temp/citation-host-tests"
        selected = os.environ.get("CITATION_HOST_TEST_STATE") or os.environ.get("TMPDIR")
        base = Path(selected).resolve() if selected else default
        if str(base).startswith(("/private/tmp", "/tmp", "/private/var/folders", "/var/folders")):
            base = default
        base = base / "citation-host-fixtures"
        base.mkdir(parents=True, exist_ok=True)
        self.root = base / (self.__class__.__name__ + "-" + self._testMethodName)
        self.root.mkdir(exist_ok=False)


class InputTests(RootTest):
    def test_exact_positive_and_recheck(self):
        p = write(self.root / "a.json", {"typed": [True, 1]})
        inputs = host.Inputs()
        self.assertEqual(inputs.document(p), {"typed": [True, 1]})
        inputs.recheck()

    def test_changed_input_refused(self):
        p = write(self.root / "a.json", {"n": 1})
        inputs = host.Inputs()
        inputs.document(p)
        Path(p["path"]).write_text('{"n": 2}\n')
        with self.assertRaisesRegex(ValueError, "changed"):
            inputs.recheck()

    def test_symlink_file_refused(self):
        target = write(self.root / "a", b"abc")
        link = self.root / "link"
        link.symlink_to(target["path"])
        with self.assertRaises(ValueError):
            host.read_regular({**target, "path": str(link)})

    def test_symlink_ancestor_refused(self):
        target = self.root / "real"
        target.mkdir()
        p = write(target / "a", b"x")
        link = self.root / "alias"
        link.symlink_to(target, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "ancestor"):
            host.read_regular({**p, "path": str(link / "a")})

    def test_fifo_refused_without_block(self):
        fifo = self.root / "fifo"
        os.mkfifo(fifo)
        with self.assertRaises(ValueError):
            host.read_regular({"path": str(fifo), "sha256": "0" * 64, "bytes": 1})

    def test_duplicate_json_refused(self):
        p = write(self.root / "a.json", b'{"x":1,"x":2}')
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            host.Inputs().document(p)

    def test_nonfinite_json_refused(self):
        p = write(self.root / "a.json", b'{"x":NaN}')
        with self.assertRaisesRegex(ValueError, "Nonfinite"):
            host.Inputs().document(p)

    def test_typed_value_distinctions(self):
        self.assertFalse(host.same({"x": True}, {"x": 1}))
        self.assertFalse(host.same({"x": False}, {"x": 0}))
        self.assertTrue(host.same({"x": [True, 1]}, {"x": [True, 1]}))

    def test_owner_refused(self):
        p = write(self.root / "a", b"x")
        with patch.object(host.os, "getuid", return_value=os.getuid() + 1):
            with self.assertRaisesRegex(ValueError, "Owned"):
                host.read_regular(p)

    def test_noncanonical_or_bad_pin(self):
        p = write(self.root / "a", b"x")
        for change in ({"bytes": True}, {"bytes": 0}, {"sha256": "z" * 64},
                       {"path": str(self.root / "sub" / ".." / "a")}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                host.full_pin({**p, **change})


class RecordTests(RootTest):
    def check(self, alter=None):
        fixture = Records(self.root)
        if alter:
            alter(fixture)
        request_pin = fixture.freeze()
        with fixture.pinned_fixture_sources():
            return host.validate_records(host.Inputs(), request_pin, fixture.own)

    def test_positive_closed_records(self):
        request, plan, native = self.check()
        self.assertEqual(native["action"], "check_final")
        old = deepcopy(request)
        mapped = host.qualification_view(request, plan)
        self.assertEqual(mapped["action"], "check_final")
        self.assertEqual(request, old)
        self.assertEqual({k: v for k, v in mapped.items() if k != "action"},
                         {k: v for k, v in old.items() if k != "action"})

    def test_unissued(self):
        with self.assertRaisesRegex(ValueError, "Issued"):
            self.check(lambda f: f.request.update(issued=False))

    def test_future_issuance(self):
        with self.assertRaisesRegex(ValueError, "Nonfuture"):
            self.check(lambda f: f.request.update(issued_at_utc="2999-01-01T00:00:00+00:00"))

    def test_wrong_action(self):
        with self.assertRaisesRegex(ValueError, "Citation-only"):
            self.check(lambda f: f.request.update(action="SAVE"))

    def test_boolean_count(self):
        with self.assertRaisesRegex(ValueError, "typed"):
            self.check(lambda f: f.request["grants"].update(check_final=True))

    def test_extra_grant(self):
        with self.assertRaisesRegex(ValueError, "typed"):
            self.check(lambda f: f.request["grants"].update(SAVE=1))

    def test_qualification_mapping(self):
        with self.assertRaisesRegex(ValueError, "qualification"):
            self.check(lambda f: f.plan.update(qualification_action="seal_final"))

    def test_extra_request_field(self):
        with self.assertRaisesRegex(ValueError, "Closed"):
            self.check(lambda f: f.request.update(callback="arbitrary"))

    def test_wrong_own_source(self):
        with self.assertRaisesRegex(ValueError, "Executed"):
            self.check(lambda f: f.request.update(implementation=f.donor))

    def test_source_not_accepted(self):
        with self.assertRaisesRegex(ValueError, "source acceptance"):
            self.check(lambda f: f.source.update(source_readiness=False))

    def test_source_review_mismatch(self):
        with self.assertRaisesRegex(ValueError, "source acceptance"):
            self.check(lambda f: f.source.update(citation_consumer=f.donor))

    def test_revised_request_after_review(self):
        f = Records(self.root)
        p = f.freeze()
        f.request["executor_turn_id"] = "another-turn"
        Path(p["path"]).write_text(json.dumps(f.request))
        p = pin(Path(p["path"]))
        with f.pinned_fixture_sources(), self.assertRaisesRegex(ValueError, "projection"):
            host.validate_records(host.Inputs(), p, f.own)

    def test_changed_source_before_load(self):
        f = Records(self.root)
        p = f.freeze()
        Path(f.citation["path"]).write_text("# changed")
        with f.pinned_fixture_sources(), self.assertRaises(ValueError):
            host.validate_records(host.Inputs(), p, f.own)

    def test_wrong_fixed_source_digest(self):
        f = Records(self.root)
        p = f.freeze()
        with self.assertRaisesRegex(ValueError, "external source"):
            host.validate_records(host.Inputs(), p, f.own)


class ContextTests(RootTest):
    def setUp(self):
        super().setUp()
        self.contexts = []
        self.prepared = []
        self.settings = {"model": "synthetic-model", "effort": "synthetic-effort",
                         "approval_policy": "synthetic-on-request", "approvals_reviewer": "fixture",
                         "sandbox_policy": {"network_access": False},
                         "file_system_sandbox_policy": {"fixture": True},
                         "permission_profile": {"fixture": True}, "cwd": str(self.root)}
        def context(turn):
            return {"thread_uuid": "synthetic-root", "actual_current_turn": turn,
                    "records": {"current_context": {"payload": {"turn_id": turn, **self.settings}}}}
        self.current_context = write(self.root / "current-context.json", context("current-turn"))
        self.old_context = write(self.root / "old-context.json", context("historical-turn"))
        self.request = {"action": host.ACTION, "executor_context": self.current_context,
                        "executor_settings": deepcopy(self.settings), "executor_session_id": "synthetic-root",
                        "executor_turn_id": "current-turn", "unrelated_outer_field": "unchanged"}
        self.retained = {"schema": host.SCHEMA + "/historical-qualification-context",
                         "requests": {}, "executor_context": self.old_context,
                         "executor_settings": deepcopy(self.settings), "executor_session_id": "synthetic-root",
                         "executor_turn_id": "historical-turn"}
        self.native = {"per_root": {}}
        for slot in ("reviewer-a", "reviewer-b"):
            old = {key: deepcopy(self.retained[key]) for key in host.CONTEXT_FIELDS}
            old.update(action="qualify", seal_output=None)
            p = write(self.root / (slot + ".json"), old)
            self.native["per_root"][slot] = {"request": p}
            self.retained["requests"][slot] = p
        self.plan = {"qualification_action": "check_final"}
        def check_context(value):
            held = json.loads(read(**{
                "path": value["executor_context"]["path"],
                "expected": value["executor_context"]["sha256"],
                "size": value["executor_context"]["bytes"],
            }))
            actual = held["records"]["current_context"]["payload"]
            host.require(value["executor_session_id"] == held["thread_uuid"] == "synthetic-root",
                         "Synthetic actual executor differs")
            host.require(value["executor_turn_id"] == held["actual_current_turn"] == actual["turn_id"],
                         "Pinned context turn differs")
            host.require(all(host.same(value["executor_settings"][key], actual[key]) for key in self.settings),
                         "Pinned context controls differ")
            self.contexts.append(value["executor_turn_id"])
        def prepare(_caller, slot, row, view):
            old = json.loads(read(row["request"]["path"]))
            host.require(all(host.same(old[key], view[key]) for key in host.CONTEXT_FIELDS),
                         "Predecessor request/current context equality refusal")
            self.prepared.append((slot, deepcopy(view)))
            return {"request_pin": row["request"], "request": old}
        self.donor = SimpleNamespace(SLOTS=("reviewer-a", "reviewer-b"),
                                     check_context=check_context, prepare_root=prepare)

    def invoke(self):
        self.plan["qualification_context"] = write(self.root / "historical-binding.json", self.retained)
        return host.prepare_original_roots(host.Inputs(), self.donor, object(),
                                           self.request, self.plan, self.native)

    def test_valid_context_separation(self):
        original_request = deepcopy(self.request)
        original_native = deepcopy(self.native)
        result = self.invoke()
        self.assertEqual(self.contexts, ["current-turn", "historical-turn"])
        self.assertEqual(self.request, original_request)
        self.assertEqual(self.native, original_native)
        for slot, view in self.prepared:
            self.assertEqual(view["executor_turn_id"], "historical-turn")
            fresh_view = host.qualification_view(self.request, self.plan)
            self.assertEqual({k: v for k, v in view.items() if k not in host.CONTEXT_FIELDS},
                             {k: v for k, v in fresh_view.items() if k not in host.CONTEXT_FIELDS})
            self.assertEqual(fresh_view["executor_turn_id"], "current-turn")
            self.assertEqual(result[slot]["request_pin"], original_native["per_root"][slot]["request"])

    def test_changed_current_session_refused(self):
        self.request["executor_session_id"] = "another-executor"
        with self.assertRaisesRegex(ValueError, "executor"):
            self.invoke()
        self.assertEqual(self.prepared, [])

    def test_changed_historical_session_refused(self):
        self.retained["executor_session_id"] = "another-executor"
        with self.assertRaisesRegex(ValueError, "executor or controls"):
            self.invoke()
        self.assertEqual(self.prepared, [])

    def test_changed_control_refused(self):
        self.retained["executor_settings"]["cwd"] = str(self.root / "other")
        with self.assertRaisesRegex(ValueError, "executor or controls"):
            self.invoke()
        self.assertEqual(self.prepared, [])

    def test_pinned_historical_turn_refused(self):
        self.retained["executor_turn_id"] = "current-turn"
        with self.assertRaisesRegex(ValueError, "Pinned context turn"):
            self.invoke()
        self.assertEqual(self.prepared, [])

    def test_pinned_current_turn_refused(self):
        self.request["executor_turn_id"] = "historical-turn"
        with self.assertRaisesRegex(ValueError, "Pinned context turn"):
            self.invoke()
        self.assertEqual(self.prepared, [])

    def test_changed_original_request_pin_refused(self):
        self.retained["requests"]["reviewer-b"] = self.old_context
        with self.assertRaisesRegex(ValueError, "request pins differ"):
            self.invoke()
        self.assertEqual(self.prepared, [])

    def test_original_request_context_refused(self):
        row = self.native["per_root"]["reviewer-b"]["request"]
        old = json.loads(read(row["path"]))
        old["executor_turn_id"] = "another-historical-turn"
        replacement = write(self.root / "changed-request.json", old)
        self.native["per_root"]["reviewer-b"]["request"] = replacement
        self.retained["requests"]["reviewer-b"] = replacement
        with self.assertRaisesRegex(ValueError, "request context differs"):
            self.invoke()
        self.assertEqual(self.prepared, [])

    def test_extra_historical_field_refused(self):
        self.retained["callback"] = "not-an-executor-field"
        with self.assertRaisesRegex(ValueError, "Closed historical"):
            self.invoke()
        self.assertEqual(self.prepared, [])

    def test_stage_receives_current_context(self):
        prepared = self.invoke()
        self.plan["citation_consumer"] = write(self.root / "stage-consumer.py", b"# fixture\n")
        self.plan["citation_registration"] = write(self.root / "stage-reg.json", {"synthetic": True})
        stage_request = {"operation": "check_final", "operands": {"seal_pin": {"fixture": True}},
                         "phase": {"fixture": "phase"}, "implementation": {"fixture": "implementation"},
                         "parent_adapter": {"fixture": "parent"}}
        stage_pin = {"fixture": "fresh-phase-request"}
        def stage(_native, current, _prepared, _host, _control):
            host.require(all(host.same(current[k], self.request[k]) for k in host.CONTEXT_FIELDS),
                         "Stage must receive actual current executor context")
            self.assertEqual(current["executor_turn_id"], "current-turn")
            return {"outputs": {}, "request": stage_request, "request_pin": stage_pin}
        self.donor.check_layout = lambda *a: None
        self.donor.checked_registration = lambda *a: None
        self.donor.prepare_stage = stage
        reg = {"implementation": self.plan["citation_consumer"], "phase_request": stage_pin,
               "sources": {k: stage_request[k] for k in ("phase", "implementation", "parent_adapter")}}
        citation = SimpleNamespace(External=object, _registration_record=lambda *a: reg)
        result, _, _ = host.stage_and_registration(host.Inputs(), self.donor, citation, self.request,
                                                   self.plan, self.native, prepared, self.root, self.root)
        self.assertEqual(result["request_pin"], stage_pin)


class ModuleTests(RootTest):
    def test_load_checked_bytes_and_remove(self):
        p = write(self.root / "module.py", b"def work():\n    return 7\n")
        owned = host.Modules(host.Inputs())
        module = owned.load("_synthetic_loaded", p)
        try:
            host.module_identity(module, p, "work")
            self.assertEqual(module.work(), 7)
            with self.assertRaisesRegex(ValueError, "repeated"):
                owned.load("_synthetic_loaded", p)
        finally:
            owned.close()
        self.assertNotIn("_synthetic_loaded", sys.modules)

    def test_failed_import_cleanup(self):
        p = write(self.root / "module.py", b"raise RuntimeError('fixture refusal')\n")
        owned = host.Modules(host.Inputs())
        try:
            with self.assertRaisesRegex(RuntimeError, "fixture refusal"):
                owned.load("_synthetic_failed", p)
        finally:
            owned.close()
        self.assertNotIn("_synthetic_failed", sys.modules)

    def test_function_replacement_refused(self):
        p = write(self.root / "module.py", b"def work():\n    return 7\n")
        owned = host.Modules(host.Inputs())
        module = owned.load("_synthetic_mutated", p)
        try:
            module.work = lambda: 7
            with self.assertRaisesRegex(ValueError, "callable"):
                host.module_identity(module, p, "work")
        finally:
            owned.close()

    def test_foreign_registry_refused(self):
        p = write(self.root / "module.py", b"x = 1\n")
        owned = host.Modules(host.Inputs())
        owned.load("_synthetic_foreign", p)
        sys.modules["_synthetic_foreign"] = ModuleType("foreign")
        try:
            with self.assertRaises(ExceptionGroup):
                owned.close()
        finally:
            del sys.modules["_synthetic_foreign"]


def receipt(plan, reg):
    value = dict.fromkeys(host.RECEIPT_FIELDS)
    value.update(
        schema="edgemech-exposure-final-citation-replay/v1-candidate",
        status="EXPOSURE_FINAL_CITATIONS_VERIFIED_NOT_ADMITTED",
        implementation=plan["citation_consumer"], config=reg["config"],
        native_sources=reg["sources"], mode=reg["mode"], selected_case=reg["case_id"],
        canary=reg["canary"],
        execution={"registration": plan["citation_registration"], "phase_request": reg["phase_request"]},
        call_scope={"check_final": 1, "intrinsic_complete_final_replay": 1,
                    "complete_parent_open": 1, "standalone_validate_final": 0},
        native_admission=False, scientific_approval=False, calibration_credit=0,
        production_credit=0, canonical_pairs_verified=0, canonical_persistence="not_attempted",
        source_provenance="separately_registered_after_original_authorship",
        finalizer_integration="not_implemented",
    )
    return value


class ReceiptTests(RootTest):
    def setUp(self):
        super().setUp()
        self.plan = {"citation_consumer": {"fixture": "source"},
                     "citation_registration": {"fixture": "registration"}}
        self.reg = {"config": {"fixture": "config"}, "sources": {"fixture": "sources"},
                    "mode": "canary", "case_id": "synthetic-case", "canary": None,
                    "phase_request": {"fixture": "request"}}
        self.bare = receipt(self.plan, self.reg)

    def test_bare_positive(self):
        old = deepcopy(self.bare)
        host.verify_receipt(self.bare, self.plan, self.reg)
        self.assertEqual(self.bare, old)

    def test_wrapped_result_refused(self):
        with self.assertRaisesRegex(ValueError, "Closed"):
            host.verify_receipt({"stage_result": self.bare}, self.plan, self.reg)

    def test_extra_receipt_field_refused(self):
        self.bare["input_recheck"] = "MATCH"
        with self.assertRaisesRegex(ValueError, "Closed"):
            host.verify_receipt(self.bare, self.plan, self.reg)

    def test_gate_and_binding_refusals(self):
        for key, replacement in (("native_admission", True), ("calibration_credit", False),
                                 ("implementation", {}), ("selected_case", "another"),
                                 ("execution", {}), ("call_scope", {})):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "differs"):
                host.verify_receipt({**self.bare, key: replacement}, self.plan, self.reg)


class GuardTests(RootTest):
    def setup_guard(self):
        donor = SimpleNamespace(save=save, document=document, read_regular=read)
        before = {"protected": {"originals": "same"}, "stage": {"files": "same"}}
        attempt = self.root / "actual-citation-test"
        bare = {"untouched": [True, 1]}
        calls = []
        args = [
            donor, attempt, before,
            lambda: calls.append("protected") or deepcopy(before["protected"]),
            lambda: calls.append("stage") or deepcopy(before["stage"]),
            lambda: (deepcopy(bare), {"synthetic_qualification": True}),
            lambda value: self.assertEqual(value, bare),
            {"fixture": "intent", "executor_context": {"fixture": "current"},
             "historical_qualification_context": {"fixture": "historical"}},
            lambda: calls.append("cleanup"),
        ]
        return args, attempt, bare, calls

    def test_positive(self):
        args, attempt, bare, calls = self.setup_guard()
        result_pin = host.guarded_action(*args)
        result = json.loads(Path(result_pin["path"]).read_bytes())
        self.assertEqual(result["citation_result"], pin(attempt / "CITATION-RESULT.json"))
        self.assertEqual(result["executor_context"], {"fixture": "current"})
        self.assertEqual(result["historical_qualification_context"], {"fixture": "historical"})
        self.assertEqual(json.loads((attempt / "CITATION-RESULT.json").read_bytes()), bare)
        self.assertEqual(calls, ["protected", "stage", "cleanup"])
        self.assertEqual((attempt / "CITATION-RESULT.json").stat().st_mode & 0o777, 0o400)
        self.assertFalse((attempt / "FAILURE.json").exists())

    def test_action_failure_still_checks_both(self):
        args, attempt, _, calls = self.setup_guard()
        def fail():
            raise RuntimeError("native fixture refusal")
        args[5] = fail
        with self.assertRaisesRegex(RuntimeError, "native fixture"):
            host.guarded_action(*args)
        self.assertEqual(calls, ["protected", "stage", "cleanup"])
        self.assertFalse((attempt / "CITATION-RESULT.json").exists())
        failure = json.loads((attempt / "FAILURE.json").read_bytes())
        self.assertFalse(failure["operation_returned"])
        self.assertFalse(failure["retry_authorized"])

    def test_final_guard_rejection(self):
        args, attempt, _, calls = self.setup_guard()
        args[3] = lambda: calls.append("protected") or {"originals": "changed"}
        with self.assertRaises(BaseExceptionGroup):
            host.guarded_action(*args)
        self.assertEqual(calls, ["protected", "stage"])
        self.assertFalse((attempt / "CITATION-RESULT.json").exists())
        self.assertFalse((attempt / "RESULT.json").exists())

    def test_stage_delta_refused(self):
        args, attempt, _, _ = self.setup_guard()
        args[4] = lambda: {"files": "extra"}
        with self.assertRaises(BaseExceptionGroup):
            host.guarded_action(*args)
        self.assertFalse((attempt / "CITATION-RESULT.json").exists())

    def test_cleanup_failure_withholds_bare(self):
        args, attempt, _, _ = self.setup_guard()
        def fail():
            raise RuntimeError("cleanup")
        args[8] = fail
        with self.assertRaisesRegex(RuntimeError, "cleanup"):
            host.guarded_action(*args)
        self.assertFalse((attempt / "CITATION-RESULT.json").exists())

    def test_no_overwrite_existing_attempt(self):
        args, attempt, _, _ = self.setup_guard()
        attempt.mkdir()
        write(attempt / "prior", b"retained")
        with self.assertRaises(FileExistsError):
            host.guarded_action(*args)
        self.assertEqual((attempt / "prior").read_bytes(), b"retained")

    def test_symlink_attempt_refused(self):
        args, attempt, _, _ = self.setup_guard()
        target = self.root / "elsewhere"
        target.mkdir()
        attempt.symlink_to(target, target_is_directory=True)
        with self.assertRaises(FileExistsError):
            host.guarded_action(*args)
        self.assertEqual(list(target.iterdir()), [])

    def test_post_bare_failure_preserves_partial(self):
        args, attempt, bare, _ = self.setup_guard()
        def fail_result(path, value):
            if path.name == "RESULT.json":
                raise OSError("fixture result write failure")
            return save(path, value)
        args[0] = SimpleNamespace(save=fail_result, document=document, read_regular=read)
        with self.assertRaisesRegex(OSError, "write failure"):
            host.guarded_action(*args)
        self.assertEqual(json.loads((attempt / "CITATION-RESULT.json").read_bytes()), bare)
        self.assertTrue((attempt / "FAILURE.json").exists())
        self.assertFalse((attempt / "RESULT.json").exists())


class QualificationTests(RootTest):
    def setup_execution(self, failure=None):
        calls = []
        modules = host.Modules(host.Inputs())
        caller = SimpleNamespace(recheck=lambda: calls.append("caller-recheck"))
        scope = SimpleNamespace(_STACK=[])
        graphs = {}
        @contextmanager
        def active(graph):
            saved = list(sys.path)
            scope._STACK.append(graph)
            sys.path[:] = [str(self.root)] + saved
            try:
                yield graph
            finally:
                sys.path[:] = saved
                scope._STACK.pop()
        scope.activate = active
        scope.require_active = lambda graph: self.assertIs(scope._STACK[-1], graph)
        def construct(_caller, **prepared):
            slot = prepared["slot"]
            calls.append("construct:" + slot)
            if failure == slot:
                raise RuntimeError("qualification refusal")
            graph = SimpleNamespace(request={"root": str(self.root / slot)},
                                    sealer=object(), qualification={"slot": slot})
            graphs[slot] = graph
            return graph
        scope.construct_graph = construct
        scope._shape = lambda rows: {key: value for key, value in rows.items()}
        scope._same_shape = lambda rows, old: self.assertEqual(rows, old)
        donor = ModuleType("_synthetic_donor")
        donor.SLOTS = ("reviewer-a", "reviewer-b")
        donor.check_host_modules = lambda *args, **kwargs: calls.append("host-audit") or {}
        donor.recheck = lambda: calls.append("donor-recheck")
        citation_text = """def replay_exposure_final_citations(phase, graph, *, parent_adapter, parent_kwargs, registration_pin):
    phase.calls.append("citation")
    assert graph.used is False
    graph.used = True
    assert parent_kwargs["reader_scopes"]["reviewer-a"].sealer is parent_kwargs["reader_modules"]["reviewer-a"]
    assert parent_kwargs["enabled"] is True
    if phase.fail:
        raise RuntimeError("citation refusal")
    return {"bare": True}
"""
        citation = fixture_module(self.root / "citation.py", citation_text, "_synthetic_citation")
        phase_text = """from types import SimpleNamespace
_ACTIVE = None
calls = []
fail = False
def qualify_stage(caller, scope, *, request_pin, request):
    calls.append("qualify-stage")
    return SimpleNamespace(qualification={"synthetic": True}, used=False)
def run_stage(*args, **kwargs):
    raise AssertionError("Old dispatch must never run")
"""
        phase_pin = write(self.root / "phase.py", phase_text.encode())
        parent_pin = write(self.root / "parent.py", b"# synthetic parent\n")
        caller_pin = write(self.root / "caller.py", b"def recheck():\n    pass\n")
        comparison_pin = write(self.root / "comparison.py", b"# synthetic comparison\n")
        native = {
            "primary_slot": "reviewer-a", "host_root": str(self.root),
            "host_documents": {
                "parent_registration": {"path": str(self.root / "reg.json"), "sha256": "a" * 64},
                "parent_context": {"path": str(self.root / "context.json"), "sha256": "b" * 64},
            },
            "modules": {"consumer": comparison_pin, "phase": phase_pin,
                        "parent": parent_pin, "caller": caller_pin},
        }
        original_load = modules.load
        def load(name, p):
            mod = original_load(name, p)
            if name == "adjudicator_stage_phase_20261208":
                mod.calls = calls
                mod.fail = failure == "citation"
            return mod
        modules.load = load
        plan = {"citation_consumer": pin(self.root / "citation.py"),
                "citation_registration": {"fixture": "registration"}}
        prepared = {s: {"slot": s} for s in donor.SLOTS}
        inputs = SimpleNamespace(recheck=lambda: calls.append("inputs-recheck"))
        stage = {"request_pin": {"fixture": "phase"}, "request": {"operation": "check_final"}}
        return (inputs, modules, donor, citation, plan, native, prepared, stage, caller, scope), calls

    def test_real_adapter_sequence_on_synthetic_interfaces(self):
        args, calls = self.setup_execution()
        path = tuple(sys.path)
        try:
            result, details = host.execute_citation(*args)
            self.assertEqual(result, {"bare": True})
            self.assertEqual(details["citation_calls"], 1)
            self.assertEqual(calls.count("qualify-stage"), 1)
            self.assertEqual(calls.count("citation"), 1)
            self.assertEqual(calls.count("construct:reviewer-a"), 1)
            self.assertEqual(calls.count("construct:reviewer-b"), 1)
            self.assertEqual(tuple(sys.path), path)
            self.assertEqual(args[-1]._STACK, [])
        finally:
            args[1].close()

    def test_consumer_refusal_finally(self):
        args, calls = self.setup_execution("citation")
        path = tuple(sys.path)
        try:
            with self.assertRaisesRegex(RuntimeError, "citation refusal"):
                host.execute_citation(*args)
            for name in ("caller-recheck", "donor-recheck", "inputs-recheck"):
                self.assertIn(name, calls)
            self.assertEqual(tuple(sys.path), path)
            self.assertEqual(args[-1]._STACK, [])
        finally:
            args[1].close()

    def test_partial_qualification_finally(self):
        args, calls = self.setup_execution("reviewer-b")
        try:
            with self.assertRaisesRegex(RuntimeError, "qualification refusal"):
                host.execute_citation(*args)
            self.assertNotIn("citation", calls)
            self.assertIn("caller-recheck", calls)
            self.assertIn("inputs-recheck", calls)
            self.assertEqual(args[-1]._STACK, [])
        finally:
            args[1].close()


class FreshProcessTests(RootTest):
    def test_historical_stage_context_contrast(self):
        original = SOURCE.read_text()
        old = "stage = donor.prepare_stage(native, qualification_view(request, plan), prepared, host, control)"
        self.assertEqual(original.count(old), 1)
        mutant = self.root / "host-historical-stage-mutant.py"
        replacement = ("stage = donor.prepare_stage(native, "
                       "historical_qualification_view(inputs, donor, request, plan, native), prepared, host, control)")
        write(mutant, original.replace(old, replacement, 1).encode())
        for name, source, expected in (("positive", SOURCE, 0), ("mutant", mutant, 1)):
            env = {**os.environ, "CITATION_HOST_TEST_STATE": str(self.root / name)}
            command = [sys.executable, "-I", "-B", str(Path(__file__).resolve()),
                       "--host-source", str(source), "ContextTests.test_stage_receives_current_context",
                       "ContextTests.test_changed_current_session_refused"]
            process = subprocess.run(command, env=env, capture_output=True, timeout=30, check=False)
            write(self.root / (name + ".stdout"), process.stdout)
            write(self.root / (name + ".stderr"), process.stderr)
            write(self.root / (name + ".command.json"),
                  {"argv": command, "exit_code": process.returncode, "source": pin(source)})
            self.assertEqual(process.returncode, expected, process.stderr.decode())
            if expected:
                self.assertIn(b"Stage must receive actual current executor context", process.stderr)

    def test_predecessor_context_mapping_contrast(self):
        original = SOURCE.read_text()
        old = "historical = historical_qualification_view(inputs, donor, request, plan, native)"
        self.assertEqual(original.count(old), 1)
        mutant = self.root / "host-single-context-mutant.py"
        write(mutant, original.replace(old, "historical = qualification_view(request, plan)", 1).encode())
        for name, source, expected in (("positive", SOURCE, 0), ("mutant", mutant, 1)):
            env = {**os.environ, "CITATION_HOST_TEST_STATE": str(self.root / name)}
            command = [sys.executable, "-I", "-B", str(Path(__file__).resolve()),
                       "--host-source", str(source), "ContextTests.test_valid_context_separation",
                       "ContextTests.test_changed_current_session_refused"]
            process = subprocess.run(command, env=env, capture_output=True, timeout=30, check=False)
            write(self.root / (name + ".stdout"), process.stdout)
            write(self.root / (name + ".stderr"), process.stderr)
            write(self.root / (name + ".command.json"),
                  {"argv": command, "exit_code": process.returncode, "source": pin(source)})
            self.assertEqual(process.returncode, expected, process.stderr.decode())
            if expected:
                self.assertIn(b"Predecessor request/current context equality refusal", process.stderr)

    def test_postguard_removal_contrast(self):
        original = SOURCE.read_text()
        old = 'require(same(observations["protected"], before["protected"]), "Original/host postguard differs")'
        self.assertEqual(original.count(old), 1)
        mutant = self.root / "host-postguard-mutant.py"
        write(mutant, original.replace(old, "pass  # deliberately removed guard", 1).encode())
        for name, source, expected in (("positive", SOURCE, 0), ("mutant", mutant, 1)):
            env = {**os.environ, "CITATION_HOST_TEST_STATE": str(self.root / name)}
            command = [sys.executable, "-I", "-B", str(Path(__file__).resolve()),
                       "--host-source", str(source), "GuardTests.test_positive",
                       "GuardTests.test_final_guard_rejection"]
            process = subprocess.run(command, env=env, capture_output=True, timeout=30, check=False)
            write(self.root / (name + ".stdout"), process.stdout)
            write(self.root / (name + ".stderr"), process.stderr)
            write(self.root / (name + ".command.json"),
                  {"argv": command, "exit_code": process.returncode, "source": pin(source)})
            self.assertEqual(process.returncode, expected, process.stderr.decode())
            if expected:
                self.assertIn(b"not raised", process.stderr)

    def test_dispatch_predecessor_contrast(self):
        original = SOURCE.read_text()
        old = "result = citation.replay_exposure_final_citations("
        self.assertEqual(original.count(old), 1)
        mutant = self.root / "host-old-dispatch-mutant.py"
        write(mutant, original.replace(old, "result = phase.run_stage(", 1).encode())
        env = {**os.environ, "CITATION_HOST_TEST_STATE": str(self.root / "child")}
        command = [sys.executable, "-I", "-B", str(Path(__file__).resolve()),
                   "--host-source", str(mutant),
                   "QualificationTests.test_real_adapter_sequence_on_synthetic_interfaces",
                   "GuardTests.test_positive"]
        process = subprocess.run(command, env=env, capture_output=True, timeout=30, check=False)
        write(self.root / "mutant.stdout", process.stdout)
        write(self.root / "mutant.stderr", process.stderr)
        write(self.root / "mutant.command.json",
              {"argv": command, "exit_code": process.returncode, "source": pin(mutant)})
        self.assertEqual(process.returncode, 1, process.stderr.decode())
        self.assertIn(b"Old dispatch must never run", process.stderr)


if __name__ == "__main__":
    unittest.main()

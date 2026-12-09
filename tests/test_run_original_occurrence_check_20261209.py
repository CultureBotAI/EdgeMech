"""Synthetic CHECK companion controls; 2026-12-09, issues 220/228/267.

No private native runtime or original scientific inputs are imported. Fixtures
and fresh-process contrast outputs are retained under an explicit durable root.
"""
from __future__ import annotations

import hashlib
import importlib.machinery
import importlib.util
import json
import os
import stat
import subprocess
import sys
import unittest
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from types import ModuleType
from unittest.mock import patch
from uuid import uuid4

SOURCE = Path(os.environ.get("ORIGINAL_CHECK_SOURCE", str(
    Path(__file__).resolve().parents[1] / "scripts/adhoc/run_original_occurrence_check_20261209.py")))
spec = importlib.util.spec_from_file_location("check_companion_tested", SOURCE)
h = importlib.util.module_from_spec(spec)
exec(compile(SOURCE.read_bytes(), str(SOURCE), "exec"), vars(h))


def pin(path):
    raw = path.read_bytes()
    return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def write(path, value, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = value if type(value) is bytes else json.dumps(value, sort_keys=True).encode()
    with path.open("xb") as stream:
        stream.write(raw)
    path.chmod(mode)
    return pin(path)


def tuple_of(path):
    return {**{k: v for k, v in pin(path).items() if k != "path"},
            "mode": stat.S_IMODE(path.lstat().st_mode)}


def inventory(root):
    result = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("Synthetic indirect path")
        if path.is_file():
            result[str(path.relative_to(root))] = tuple_of(path)
    return result


@contextmanager
def isolated_lease_modules():
    """Give synthetic lease fixtures a clean namespace and restore its owners."""
    def selected(name):
        return name == "plugins" or name.startswith("plugins.")

    previous = {name: module for name, module in tuple(sys.modules.items()) if selected(name)}
    for name in previous:
        del sys.modules[name]
    try:
        yield
    finally:
        for name in tuple(sys.modules):
            if selected(name):
                del sys.modules[name]
        sys.modules.update(previous)


class FakeHost:
    P = Path("/synthetic/interpreter")

    def __init__(self, fixture):
        self.fixture = fixture
        self.calls = []

    def state(self, root, installed, base):
        self.calls.append(("state", str(root)))
        h.require(inventory(root) == base["files"], "Synthetic owner drift")
        h.require(inventory(installed) == base["installed_files"], "Synthetic installed drift")
        return deepcopy(base)

    def git(self, root, *args):
        self.calls.append(("index", str(root)))
        return self.fixture.indices[str(root)].encode()

    def recheck(self):
        self.calls.append(("sources", None))

    def interpreter_guard(self):
        self.calls.append(("interpreter", None))

    def check_context(self, request):
        context = json.loads(Path(request["executor_context"]["path"]).read_bytes())
        h.require(context["thread_uuid"] == request["executor_session_id"]
                  == os.environ["CODEX_THREAD_ID"], "Synthetic Root UUID")
        payload = context["records"]["current_context"]["payload"]
        h.require(context["actual_current_turn"] == request["executor_turn_id"] == payload["turn_id"],
                  "Synthetic Root turn")
        h.require(h.same({k: payload[k] for k in h.SETTINGS}, request["executor_settings"]),
                  "Synthetic eight controls")

    def read_regular(self, path):
        return h.read_regular(pin(path))


class FakeIO:
    def __init__(self, fixture):
        self.fixture = fixture
        self.expired = False
        self.lease_entered = self.lease_exited = False
        self.after_write_error = False

    def flush_directory(self, path):
        h.directory(str(path))

    def publish(self, path, value):
        return write(path, value, 0o400)

    def exclusive_bytes(self, path, raw, mode):
        write(path, raw, mode)
        if self.after_write_error:
            raise OSError("Synthetic failure after exclusive write")

    @contextmanager
    def bounded(self, seconds):
        h.require(seconds == 120, "Exact deadline")
        yield

    def remaining(self):
        h.require(not self.expired, "Synthetic expired deadline")
        return 100

    @contextmanager
    def metadata_lease(self, claw):
        self.lease_entered = True
        package = importlib.machinery.PathFinder.find_spec("plugins", sys.path)
        expected = self.fixture.plan["lease"]["sources"]["plugins"]["path"]
        if package is None or package.origin != expected:
            raise ModuleNotFoundError("Synthetic plugins binding unavailable; no fallback import")
        for name in self.fixture.plan["lease"]["sources"]:
            importlib.import_module(name)
        try:
            yield
        finally:
            self.lease_exited = True


class Fixture:
    def __init__(self, parent):
        self.parent = parent
        self.root = parent / "original"
        self.installed = parent / "installed"
        self.control = parent / "control"
        self.claw = parent / "lease-library"
        for path in (self.root, self.installed, self.control, self.claw):
            path.mkdir()
        write(self.installed / "runtime.py", b"# synthetic installed runtime\n")
        write(self.root / "unrelated.txt", b"preserve this unpinned whole-owner member\n")
        self.entry = write(self.root / "scripts/adhoc/run_occurrence_profile_canary_20261201.py",
                           b"# synthetic CLI only\n", 0o644)
        self.local = write(self.root / "src/edgemech/occurrence_profile.py",
                           b"# synthetic profile only\n", 0o644)
        declared = write(self.root / "source.txt", b"synthetic source bytes\n")
        source_map = {"source.txt": declared["sha256"]}
        review = {"review_id": "synthetic-original-first-43", "repository": "CultureBotAI/EdgeMech",
                  "source": {"git_revision": "a" * 40, "state": "working_tree",
                             "inputs": [{"path": "source.txt", "sha256": declared["sha256"]}]},
                  "synthetic": {"flag": True, "value": 1}}
        anchors = {"protocol": "synthetic-protocol", "protocol_id": "synthetic-id",
                   "source_inputs": source_map}
        review_pin = write(self.root / "inputs/review.json", review)
        anchor_pin = write(self.root / "inputs/anchors.json", anchors)
        packet = write(self.root / "inputs/packet.json", {"synthetic": "packet"})
        proofs = write(self.root / "inputs/proofs.json", {"synthetic": "proofs"})
        pair = self.root / "reviews/structured/synthetic-original-first-43"
        yaml = write(pair / "review.yaml", b"synthetic: true\n")
        markdown = write(pair / "review.md", b"# synthetic pair\n")
        result = {"profile": h.PROFILE,
                  "status": "OFFLINE_V4_INSPECTION_CANDIDATE_VALIDATED_NOT_ADMITTED",
                  "protocol_admitted": False, "native_capability_enabled": False,
                  "native_profile_admitted": False, "scientific_approval": False,
                  "context_scientifically_verified": False, "kg_admissions": 0,
                  "calibration_credit": 0, "production_credit": 0,
                  "synthetic": {"boolean": True, "integer": 1}}
        self.case = {"reviewer": "reviewer-a", "case_id": "first-43",
                     "review_id": review["review_id"], "repository": review["repository"],
                     "source_git_revision": "a" * 40, "review": review_pin, "anchors": anchor_pin,
                     "packet": packet, "proofs": proofs,
                     "review_sha256": h.digest(h.canonical(review)),
                     "anchors_sha256": h.digest(h.canonical(anchors)), "runtime_sha256": "f" * 64,
                     "protocol": anchors["protocol"], "protocol_id": anchors["protocol_id"],
                     "source_inputs": [declared], "yaml": yaml, "markdown": markdown,
                     "accepted_validation": write(parent / "accepted-validation.json", result),
                     "save_acceptance": write(parent / "accepted-save.json", {"accepted": True})}
        self.base = {"root": str(self.root), "head": "a" * 40, "tree": "b" * 40,
                     "branch": "synthetic-original", "files": inventory(self.root),
                     "index": {"tracked": {"git_mode": "100644", "git_blob": "c" * 40}},
                     "canonical_files": inventory(self.root), "installed_files": inventory(self.installed)}
        self.base["canonical_files"] = {k: v for k, v in self.base["files"].items()
                                       if k.startswith("reviews/structured/")}
        base_pin = write(parent / "baseline.json", self.base)
        idx = write(parent / "raw-index", b"synthetic index\n")
        self.indices = {str(self.root): idx["path"]}
        libraries = {name: write(parent / (name + ".py"), b"# synthetic library\n")
                     for name in ("host", "io")}
        lease_sources = {}
        for name in ("plugins", "plugins.lock_manager", "plugins.repository_settings"):
            filename = "__init__.py" if name == "plugins" else name.split(".")[-1] + ".py"
            lease_sources[name] = write(self.claw / "plugins" / filename, b"# synthetic lease source\n")
        self.registration = {"profile": h.REGPROFILE, "registration_id": "synthetic-check-only",
                             "review_profile": h.PROFILE, "root": str(self.root),
                             "git_head": "a" * 40, "repository": self.case["repository"],
                             "review_sha256": self.case["review_sha256"],
                             "anchors_sha256": self.case["anchors_sha256"],
                             "runtime_sha256": self.case["runtime_sha256"],
                             "protocol": self.case["protocol"], "protocol_id": self.case["protocol_id"],
                             "actions": ["check"], "storage_authorization": None}
        self.plan = {"schema": h.SCHEMA + "/plan", "selection": ["reviewer-a", "first-43"],
                     "root": str(self.root), "installed_root": str(self.installed),
                     "control_root": str(self.control), "host_library": libraries["host"],
                     "io_library": libraries["io"], "entry": self.entry, "local_action": self.local,
                     "case": write(parent / "case.json", self.case),
                     "registration": write(parent / "registration.json", self.registration),
                     "registration_destination": ".temp/new-check/CHECK-REGISTRATION.json",
                     "baseline": base_pin, "baseline_acceptance": write(parent / "accepted-state.json",
                         {"accepted": True, "recorded_poststate": base_pin}),
                     "raw_index": idx, "raw_index_mode": 0o600, "protected": [],
                     "lease": {"claw_root": str(self.claw), "sources": lease_sources}}
        (self.root / ".temp").mkdir()
        self.bind_original20()
        self.plan_pin = write(parent / "plan.json", self.plan)
        self.settings = {key: "synthetic-" + key for key in h.SETTINGS}
        self.settings.update(model="gpt-6-astra", effort="ultra")
        self.context = write(parent / "context.json", {
            "thread_uuid": "synthetic-root", "actual_current_turn": "synthetic-turn",
            "records": {"current_context": {"payload": {**self.settings, "turn_id": "synthetic-turn"}}}})
        self.host = FakeHost(self)
        self.io = FakeIO(self)
        self.inputs = h.Inputs()
        self.own = pin(SOURCE)
        self.source_review = write(parent / "source-acceptance.json", {
            "source_readiness": True, "implementation": self.own,
            "dependencies": {k: self.plan[k] for k in ("host_library", "io_library", "entry", "local_action")}})
        self.placement = None

    def bind_original20(self):
        other = self.parent / "original-b"
        other.mkdir()
        self.mapping = {"schema": h.SCHEMA + "/binding-map", "profile": h.PROFILE,
                        "roots": {slot: {"root": str(root), "installed_root": str(self.installed),
                                         "source_git_revision": "a" * 40}
                                  for slot, root in zip(h.SLOTS, (self.root, other), strict=True)},
                        "entries": []}
        self.mapped_cases = {}
        for slot in h.SLOTS:
            root = Path(self.mapping["roots"][slot]["root"])
            for case_id in h.CASES:
                selection = [slot, case_id]
                if selection == h.CANARY:
                    metadata, case_pin = self.case, self.plan["case"]
                else:
                    metadata = deepcopy(self.case)
                    metadata.update(reviewer=slot, case_id=case_id,
                                    review_id="synthetic-" + slot + "-" + case_id,
                                    runtime_sha256=("f" if slot == "reviewer-a" else "e") * 64)
                    folder = root / "inputs" / case_id
                    source_file = root / "source.txt"
                    if not source_file.exists():
                        write(source_file, b"synthetic source bytes\n")
                    metadata["source_inputs"] = [pin(source_file)]
                    original = json.loads(Path(self.case["review"]["path"]).read_bytes())
                    original["review_id"] = metadata["review_id"]
                    metadata["review"] = write(folder / "review.json", original)
                    metadata["review_sha256"] = h.digest(h.canonical(original))
                    for key in ("anchors", "packet", "proofs"):
                        metadata[key] = write(folder / (key + ".json"),
                                              Path(self.case[key]["path"]).read_bytes())
                    for key, filename in (("yaml", "review.yaml"), ("markdown", "review.md")):
                        metadata[key] = write(root / "reviews/structured" / metadata["review_id"] / filename,
                                              Path(self.case[key]["path"]).read_bytes())
                    case_pin = write(self.parent / "map-cases" / (slot + "-" + case_id + ".json"), metadata)
                self.mapping["entries"].append({"selection": selection, "case": case_pin})
                self.mapped_cases[tuple(selection)] = metadata
        self.plan["binding_map"] = write(self.parent / "binding-map.json", self.mapping)
        self.plan["binding_map_acceptance"] = write(self.parent / "map-acceptance.json", {
            "schema": h.SCHEMA + "/binding-map-acceptance", "accepted": True,
            "candidate": self.plan["binding_map"]})
        self.base["files"] = inventory(self.root)
        self.base["canonical_files"] = {k: v for k, v in self.base["files"].items()
                                       if k.startswith("reviews/structured/")}
        self.plan["baseline"] = write(self.parent / "full-map-baseline.json", self.base)
        self.plan["baseline_acceptance"] = write(self.parent / "full-map-state-acceptance.json", {
            "accepted": True, "recorded_poststate": self.plan["baseline"]})

    def selected_plan(self, selection):
        plan = deepcopy(self.plan)
        plan["selection"] = selection
        row = next(row for row in self.mapping["entries"] if row["selection"] == selection)
        plan["case"] = row["case"]
        root = self.mapping["roots"][selection[0]]
        plan.update(root=root["root"], installed_root=root["installed_root"])
        return plan

    def map_variant(self, mapping, label):
        plan = deepcopy(self.plan)
        plan["binding_map"] = write(self.parent / (label + "-map.json"), mapping)
        plan["binding_map_acceptance"] = write(self.parent / (label + "-acceptance.json"), {
            "schema": h.SCHEMA + "/binding-map-acceptance", "accepted": True,
            "candidate": plan["binding_map"]})
        return plan

    def accepted_canary(self):
        self.place()
        completion = self.check()
        attempt = self.control / "actual-check-01"
        value = {"schema": h.SCHEMA + "/canary-acceptance", "accepted": True,
                 "completion": pin(attempt / "COMPLETION.json"), "request": completion["request"],
                 "child_return": completion["child_return"], "postguard": completion["postguard"]}
        accepted = write(self.parent / "accepted-canary.json", value)
        plan = self.selected_plan(["reviewer-b", "fresh-47"])
        request = {"implementation": self.own, "canary_acceptance": accepted}
        return request, plan, self.mapped_cases[tuple(plan["selection"])], deepcopy(self.base), value

    @contextmanager
    def synthetic_pins(self):
        with patch.object(h, "HOST", (self.plan["host_library"]["sha256"], self.plan["host_library"]["bytes"])), \
             patch.object(h, "IO", (self.plan["io_library"]["sha256"], self.plan["io_library"]["bytes"])), \
             patch.object(h, "ENTRY", (self.entry["sha256"], self.entry["bytes"])), \
             patch.object(h, "LOCAL", (self.local["sha256"], self.local["bytes"])):
            yield

    def request(self, operation, suffix=""):
        value = {"schema": h.SCHEMA + "/request", "operation": operation,
                 "implementation": self.own, "plan": self.plan_pin, "source_review": self.source_review,
                 "data_review": None, "issued": operation != "plan", "issuer": "Root",
                 "issued_at_utc": None if operation == "plan" else "2020-01-01T00:00:00+00:00",
                 "grants": h.grants(operation), "executor_context": self.context,
                 "executor_settings": self.settings, "executor_session_id": "synthetic-root",
                 "executor_turn_id": "synthetic-turn", "attempt": str(self.control / ("actual-" + operation + "-01")),
                 "placement": self.placement if operation == "check" else None,
                 "placement_acceptance": None, "canary_acceptance": None}
        if operation == "check" and self.placement:
            value["placement_acceptance"] = write(self.parent / ("accepted-placement" + suffix + ".json"),
                {"accepted": True, "completion": self.placement})
        return self.save_request(value, operation + suffix)

    def save_request(self, value, name):
        value = deepcopy(value)
        data = {"schema": h.SCHEMA + "/acceptance", "accepted": True,
                "request_projection": {k: v for k, v in value.items() if k != "data_review"}}
        value["data_review"] = write(self.parent / (name + "-data-review.json"), data)
        return value, write(self.parent / (name + "-request.json"), value)

    def validated(self, operation, suffix=""):
        request, rp = self.request(operation, suffix)
        with self.synthetic_pins():
            result = h.validate_request(self.inputs, rp, self.own)
        return result

    def place(self):
        request, plan, _, base, _ = self.validated("place")
        result = h.place(self.inputs, self.host, self.io, request, plan, base)
        self.placement = pin(Path(request["attempt"]) / "COMPLETION.json")
        return result

    def native_success(self, argv, plan, attempt):
        native = self.control / "native-check-01"
        native.mkdir()
        result = json.loads(Path(self.case["accepted_validation"]["path"]).read_bytes())
        result_pin = write(native / "VALIDATION-RESULT.json", result)
        final = {"profile": h.LOCAL_PROFILE, "status": "LOCAL_ACTION_COMPLETED_NOT_ADMITTED",
                 "action": "check", "review": argv[argv.index("--review") + 1],
                 "v4_validation_calls_attempted": 1, "shared_save_calls_attempted": 0,
                 "postchecks": "MATCH", "native_admission": False, "scientific_approval": False,
                 "calibration_credit": 0, "production_credit": 0,
                 "validation_result": {**result_pin, "path": "VALIDATION-RESULT.json"}}
        write(native / "FINAL.json", final)
        write(native / "INTENT.json", {
            "profile": h.LOCAL_PROFILE, "action": "check", "root": str(self.root),
            "canonical_review": final["review"], "review_sha256": self.case["review_sha256"],
            "expected_anchors_sha256": self.case["anchors_sha256"],
            "expected_runtime_sha256": self.case["runtime_sha256"],
            "expected_registration_sha256": h.digest(h.canonical(self.registration)),
            "native_admission": False, "scientific_approval": False})
        return 0

    def check(self, invoke=None):
        request, plan, case, base, registration = self.validated("check")
        with patch.object(h, "invoke", invoke or self.native_success):
            return h.check(self.inputs, self.host, self.io, request, plan, case, base, registration)


class Controls(unittest.TestCase):
    def setUp(self):
        self.enterContext(isolated_lease_modules())
        base = Path(os.environ.get("ORIGINAL_CHECK_TEST_STATE", os.environ.get("TMPDIR",
                    str(Path(__file__).resolve().parents[1] / ".temp/original-check-tests")))).absolute()
        if str(base).startswith(("/tmp", "/private/tmp", "/var/folders", "/private/var/folders")):
            raise ValueError("Durable fixture directory required")
        base.mkdir(parents=True, exist_ok=True)
        self.directory = base / (self._testMethodName + "-" + uuid4().hex[:8])
        self.directory.mkdir()
        self.f = Fixture(self.directory)

    def test_equal_boolean_integer_distinct(self):
        self.assertTrue(h.same({"x": True}, {"x": True}))
        self.assertFalse(h.same({"x": True}, {"x": 1}))

    def test_plan_is_unissued_no_operation(self):
        request, _, _, _, _ = self.f.validated("plan")
        self.assertFalse(request["issued"])
        self.assertEqual(sum(request["grants"].values()), 0)

    def test_valid_place_then_check_separate(self):
        result = self.f.place()
        self.assertEqual(result["native_calls"], 0)
        self.assertTrue(self.f.io.lease_exited)
        self.assertEqual(result["recorded_poststate"], h.registration_state(self.f.plan, self.f.base))
        checked = self.f.check()
        self.assertEqual(checked["CHECK_cli_calls"], 1)
        self.assertEqual(checked["shared_SAVE_calls"], 0)
        self.assertTrue(h.same(checked["before"], checked["after"]))

    def test_native_argv_check_only(self):
        argv = h.check_argv(self.f.host, self.f.plan, self.f.case, self.f.registration)
        self.assertEqual(argv[3], "check")
        self.assertNotIn("save", argv)
        self.assertEqual(argv[argv.index("--review-profile") + 1], h.PROFILE)
        self.assertEqual(argv[argv.index("--review") + 1],
                         "reviews/structured/synthetic-original-first-43/review.yaml")

    def test_registration_rejects_save_and_profile_changes(self):
        for key, value in (("actions", ["save"]), ("actions", ["check", "save"]),
                           ("storage_authorization", {"action": "append"}),
                           ("review_profile", "old"), ("profile", "old"),
                           ("root", "/other"), ("git_head", "b" * 40),
                           ("review_sha256", "1" * 64), ("anchors_sha256", "2" * 64)):
            with self.subTest(key=key, value=value):
                modified = {**self.f.registration, key: value}
                with self.assertRaises(ValueError):
                    h.registration_value(self.f.case, self.f.root, self.f.base, modified)

    def test_wrong_action_or_boolean_grant(self):
        for action, grant in (("save", {}), ("place", {**h.grants("place"), "CHECK": True})):
            with self.subTest(action=action):
                request, _ = self.f.request("plan", action)
                request.update(operation=action, grants=grant)
                _, rp = self.f.save_request(request, "bad-" + action)
                with self.f.synthetic_pins(), self.assertRaises(ValueError):
                    h.validate_request(h.Inputs(), rp, self.f.own)

    def test_wrong_source_review(self):
        value = json.loads(Path(self.f.source_review["path"]).read_bytes())
        value["source_readiness"] = False
        self.f.source_review = write(self.directory / "bad-source-review.json", value)
        with self.assertRaises(ValueError):
            self.f.validated("place")

    def test_wrong_data_projection(self):
        request, rp = self.f.request("place")
        data = json.loads(Path(request["data_review"]["path"]).read_bytes())
        data["request_projection"]["executor_turn_id"] = "other"
        bad = write(self.directory / "bad-data.json", data)
        request["data_review"] = bad
        rp = write(self.directory / "bad-request.json", request)
        with self.f.synthetic_pins(), self.assertRaises(ValueError):
            h.validate_request(h.Inputs(), rp, self.f.own)

    def test_wrong_uuid_turn_controls(self):
        request, _ = self.f.request("place")
        with patch.dict(os.environ, CODEX_THREAD_ID="synthetic-root"):
            self.f.host.check_context(request)
            for key, value in (("executor_session_id", "other"), ("executor_turn_id", "other"),
                               ("executor_settings", {**self.f.settings, "effort": "low"})):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    self.f.host.check_context({**request, key: value})

    def test_wrong_original_case(self):
        plan = deepcopy(self.f.plan)
        plan["selection"] = ["reviewer-b", "first-43"]
        with self.assertRaises(ValueError):
            h.validate_case(h.Inputs(), plan, self.f.base)

    def test_all20_exact_metadata_selections(self):
        for slot in h.SLOTS:
            for case_id in h.CASES:
                with self.subTest(slot=slot, case=case_id):
                    plan = self.f.selected_plan([slot, case_id])
                    case = h.selected_original(h.Inputs(), plan)
                    self.assertEqual([case["reviewer"], case["case_id"]], [slot, case_id])
                    root = Path(plan["root"])
                    base = {**self.f.base, "root": str(root), "files": inventory(root)}
                    base["canonical_files"] = {k: v for k, v in base["files"].items()
                                               if k.startswith("reviews/structured/")}
                    self.assertEqual(h.validate_case(h.Inputs(), plan, base), case)

    def test_map_missing_duplicate_extra_unknown_refused(self):
        for label in ("missing", "duplicate", "extra", "unknown"):
            with self.subTest(label=label):
                mapping = deepcopy(self.f.mapping)
                if label == "missing":
                    mapping["entries"].pop()
                elif label == "duplicate":
                    mapping["entries"][-1] = mapping["entries"][0]
                elif label == "extra":
                    mapping["entries"].append(mapping["entries"][0])
                else:
                    mapping["entries"][0]["selection"][1] = "unknown"
                plan = self.f.map_variant(mapping, label)
                with self.assertRaises(ValueError):
                    h.selected_original(h.Inputs(), plan)

    def test_map_wrong_root_case_or_head_refused(self):
        for label in ("root", "case", "head", "identity", "save"):
            with self.subTest(label=label):
                mapping = deepcopy(self.f.mapping)
                if label == "root":
                    mapping["roots"]["reviewer-b"]["root"] = str(self.f.root)
                elif label == "head":
                    mapping["roots"]["reviewer-b"]["source_git_revision"] = "c" * 40
                elif label == "case":
                    mapping["entries"][-1]["case"] = mapping["entries"][0]["case"]
                else:
                    entry = mapping["entries"][-1]
                    case = deepcopy(self.f.mapped_cases[tuple(entry["selection"])])
                    if label == "identity":
                        case["yaml"] = deepcopy(self.f.case["yaml"])
                    else:
                        case["save_acceptance"] = write(self.directory / "unaccepted-save.json", {"accepted": False})
                    entry["case"] = write(self.directory / (label + "-metadata.json"), case)
                with self.assertRaises(ValueError):
                    h.selected_original(h.Inputs(), self.f.map_variant(mapping, label))

    def test_selected_metadata_cannot_cross_bind(self):
        plan = self.f.selected_plan(["reviewer-b", "fresh-47"])
        plan["case"] = self.f.plan["case"]
        with self.assertRaisesRegex(ValueError, "Selected map binding differs"):
            h.selected_original(h.Inputs(), plan)

    def test_map_acceptance_must_bind_exact_map(self):
        plan = deepcopy(self.f.plan)
        plan["binding_map_acceptance"] = write(self.directory / "wrong-map-review.json", {
            "schema": h.SCHEMA + "/binding-map-acceptance", "accepted": True,
            "candidate": {**plan["binding_map"], "sha256": "0" * 64}})
        with self.assertRaises(ValueError):
            h.selected_original(h.Inputs(), plan)

    def test_noncanary_refuses_missing_canary_before_launch(self):
        self.f.place()
        request, plan, case, base, registration = self.f.validated("check")
        plan = {**plan, "selection": ["reviewer-b", "fresh-47"]}
        with patch.object(h, "invoke", side_effect=self.f.native_success) as native:
            with self.assertRaises(ValueError):
                h.check(self.f.inputs, self.f.host, self.f.io, request, plan, case, base, registration)
        native.assert_not_called()
        self.assertFalse((self.f.control / "actual-check-01").exists())

    def test_actual_canary_acceptance_allows_distinct_bound_b_runtime(self):
        request, plan, case, base, _ = self.f.accepted_canary()
        self.assertNotEqual(case["runtime_sha256"], self.f.case["runtime_sha256"])
        with patch.object(h, "invoke") as native:
            h.canary_gate(h.Inputs(), self.f.host, request, plan, case, base)
        native.assert_not_called()

    def test_canary_false_or_wrong_source_map_profile_runtime_refused(self):
        request, plan, case, base, acceptance = self.f.accepted_canary()
        path = Path(acceptance["completion"]["path"])
        original = json.loads(path.read_bytes())
        path.chmod(0o600)  # Only this synthetic receipt is intentionally mutated.
        changes = {
            "source": {"implementation": {**self.f.own, "sha256": "0" * 64}},
            "map": {"binding_map": {**plan["binding_map"], "sha256": "0" * 64}},
            "profile": {"profile": "wrong"}, "runtime": {"runtime_sha256": "0" * 64},
            "count": {"CHECK_cli_calls": True}, "child": {"child_exit": 1},
            "identity": {"selection": ["reviewer-b", "first-43"]},
            "limits": {"scientific_approval": True},
        }
        for label, delta in changes.items():
            with self.subTest(label=label):
                path.write_text(json.dumps({**original, **delta}))
                updated = {**acceptance, "completion": pin(path)}
                accepted = write(self.directory / ("canary-" + label + ".json"), updated)
                with self.assertRaises(ValueError):
                    h.canary_gate(h.Inputs(), self.f.host, {**request, "canary_acceptance": accepted}, plan, case, base)
        path.write_text(json.dumps(original))
        updated = {**acceptance, "completion": pin(path), "accepted": False}
        accepted = write(self.directory / "false-canary.json", updated)
        with self.assertRaises(ValueError):
            h.canary_gate(h.Inputs(), self.f.host, {**request, "canary_acceptance": accepted}, plan, case, base)

    def test_canary_preservation_and_runtime_bytes_refused(self):
        request, plan, case, base, acceptance = self.f.accepted_canary()
        changed = deepcopy(base)
        changed["installed_files"]["runtime.py"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "Shared installed bytes differ"):
            h.canary_gate(h.Inputs(), self.f.host, request, plan, case, changed)
        path = Path(acceptance["completion"]["path"])
        value = json.loads(path.read_bytes())
        path.chmod(0o600)
        value["after"]["raw_indices"]["selected"] = "0" * 64
        path.write_text(json.dumps(value))
        accepted = write(self.directory / "drift-canary.json", {**acceptance, "completion": pin(path)})
        with self.assertRaisesRegex(ValueError, "Actual whole preservation"):
            h.canary_gate(h.Inputs(), self.f.host, {**request, "canary_acceptance": accepted}, plan, case, base)

    def test_canary_saved_native_result_is_rechecked(self):
        request, plan, case, base, acceptance = self.f.accepted_canary()
        completion_path = Path(acceptance["completion"]["path"])
        completion = json.loads(completion_path.read_bytes())
        completion_path.chmod(0o600)
        final_path = Path(completion["native_artifacts"]["FINAL.json"]["path"])
        final = json.loads(final_path.read_bytes())
        final["shared_save_calls_attempted"] = 1
        final_path.write_text(json.dumps(final))
        completion["native_artifacts"]["FINAL.json"] = pin(final_path)
        completion_path.write_text(json.dumps(completion))
        accepted = write(self.directory / "native-save-canary.json", {**acceptance, "completion": pin(completion_path)})
        with self.assertRaisesRegex(ValueError, "Exactly CHECK"):
            h.canary_gate(h.Inputs(), self.f.host, {**request, "canary_acceptance": accepted}, plan, case, base)

    def test_wrong_whole_review(self):
        path = Path(self.f.case["review"]["path"])
        path.write_bytes(path.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            h.validate_case(h.Inputs(), self.f.plan, self.f.base)

    def test_missing_source_declaration(self):
        case = deepcopy(self.f.case)
        case["source_inputs"] = []
        plan = {**self.f.plan, "case": write(self.directory / "missing-source-case.json", case)}
        with self.assertRaises(ValueError):
            h.validate_case(h.Inputs(), plan, self.f.base)

    def test_pair_missing_changed_or_symlink(self):
        path = Path(self.f.case["markdown"]["path"])
        path.rename(path.with_suffix(".old"))
        path.symlink_to(path.with_suffix(".old"))
        with self.assertRaises(ValueError):
            h.validate_case(h.Inputs(), self.f.plan, self.f.base)

    def test_writable_other_source_refused(self):
        Path(self.f.case["yaml"]["path"]).chmod(0o666)
        with self.assertRaises(ValueError):
            h.validate_case(h.Inputs(), self.f.plan, self.f.base)

    def test_duplicate_json_refused(self):
        row = write(self.directory / "duplicate.json", b'{"x":1,"x":2}')
        with self.assertRaises(ValueError):
            h.Inputs().document(row)

    def test_nonfinite_refused(self):
        row = write(self.directory / "nonfinite.json", b'{"x":NaN}')
        with self.assertRaises(ValueError):
            h.Inputs().document(row)

    def test_rebound_pin_refused(self):
        self.f.inputs.raw(self.f.case["proofs"])
        path = Path(self.f.case["proofs"]["path"])
        path.write_bytes(b'{"changed":true}')
        with self.assertRaises(ValueError):
            self.f.inputs.raw(pin(path))

    def test_existing_attempt_refused(self):
        (self.f.control / "actual-place-01").mkdir()
        with self.assertRaises(ValueError):
            self.f.validated("place")

    def test_dangling_attempt_refused(self):
        (self.f.control / "actual-place-01").symlink_to(self.directory / "missing")
        with self.assertRaises(ValueError):
            self.f.validated("place")

    def test_existing_namespace_refused(self):
        (self.f.root / ".temp/new-check").mkdir()
        request, plan, _, base, _ = self.f.validated("place")
        with self.assertRaises(BaseExceptionGroup):
            h.place(self.f.inputs, self.f.host, self.f.io, request, plan, base)
        self.assertFalse(self.f.io.lease_entered)

    def test_deadline_before_write(self):
        request, plan, _, base, _ = self.f.validated("place")
        self.f.io.expired = True
        with self.assertRaises(BaseExceptionGroup):
            h.place(self.f.inputs, self.f.host, self.f.io, request, plan, base)
        self.assertFalse((self.f.root / self.f.plan["registration_destination"]).exists())
        self.assertTrue(self.f.io.lease_exited)
        self.assertTrue((Path(request["attempt"]) / "FAILURE.json").exists())

    def test_partial_write_preserved(self):
        request, plan, _, base, _ = self.f.validated("place")
        self.f.io.after_write_error = True
        with self.assertRaises(BaseExceptionGroup):
            h.place(self.f.inputs, self.f.host, self.f.io, request, plan, base)
        self.assertTrue((self.f.root / self.f.plan["registration_destination"]).exists())
        self.assertTrue(self.f.io.lease_exited)
        self.assertTrue((Path(request["attempt"]) / "FAILURE.json").exists())

    def test_lease_import_path_and_cleanup(self):
        before = tuple(sys.path)
        self.f.place()
        self.assertEqual(tuple(sys.path), before)
        self.assertNotIn("plugins.lock_manager", sys.modules)

    def test_preloaded_lease_module_still_refused(self):
        request, plan, _, base, _ = self.f.validated("place")
        with patch.dict(sys.modules, {"plugins": ModuleType("plugins")}):
            with self.assertRaisesRegex(ValueError, "Lease import preloaded"):
                h.place(self.f.inputs, self.f.host, self.f.io, request, plan, base)
        self.assertFalse(self.f.io.lease_entered)
        self.assertFalse(Path(request["attempt"]).exists())
        self.assertFalse((self.f.root / plan["registration_destination"]).exists())

    def test_unreviewed_placement_refused(self):
        self.f.place()
        request, _ = self.f.request("check")
        request["placement_acceptance"] = write(self.directory / "not-accepted-placement.json",
                                               {"accepted": False, "completion": self.f.placement})
        with self.assertRaises(ValueError):
            h.placement_state(self.f.inputs, request, self.f.plan, self.f.base)

    def test_predicted_state_is_not_placement(self):
        request, _ = self.f.request("check")
        request["placement"] = write(self.directory / "prediction.json",
                                      {"recorded_poststate": h.registration_state(self.f.plan, self.f.base)})
        request["placement_acceptance"] = write(self.directory / "fake-placement-review.json",
                                               {"accepted": True, "completion": request["placement"]})
        with self.assertRaises((KeyError, ValueError)):
            h.placement_state(self.f.inputs, request, self.f.plan, self.f.base)

    def test_child_nonzero_terminal_before_interpretation(self):
        self.f.place()
        with patch.object(h, "interpret") as interpretation:
            with self.assertRaises(BaseExceptionGroup):
                self.f.check(lambda *args: 7)
        interpretation.assert_not_called()
        attempt = self.f.control / "actual-check-01"
        self.assertEqual(json.loads((attempt / "CHILD-RETURN.json").read_bytes())["returncode"], 7)
        self.assertTrue((attempt / "POST-GUARD.json").exists())
        self.assertTrue((attempt / "FAILURE.json").exists())
        self.assertFalse((attempt / "COMPLETION.json").exists())

    def test_child_exception_still_postguard(self):
        self.f.place()
        def explode(*args):
            raise subprocess.TimeoutExpired(["synthetic"], 600)
        with self.assertRaises(BaseExceptionGroup):
            self.f.check(explode)
        attempt = self.f.control / "actual-check-01"
        self.assertTrue((attempt / "CHILD-EXCEPTION.json").exists())
        self.assertTrue((attempt / "POST-GUARD.json").exists())

    def test_child_return_record_failure_still_checks_state(self):
        self.f.place()
        original = self.f.io.publish
        def recording(path, value):
            if path.name == "CHILD-RETURN.json":
                raise OSError("Synthetic failed child-return recording")
            return original(path, value)
        calls_before = len(self.f.host.calls)
        with patch.object(self.f.io, "publish", recording), self.assertRaises(BaseExceptionGroup):
            self.f.check()
        self.assertGreater(len(self.f.host.calls), calls_before)
        attempt = self.f.control / "actual-check-01"
        self.assertTrue((attempt / "POST-GUARD.json").exists())
        self.assertTrue((attempt / "FAILURE.json").exists())

    def test_postguard_rejects_unrelated_owner_change(self):
        self.f.place()
        def changed(*args):
            code = self.f.native_success(*args)
            (self.f.root / "unrelated.txt").write_bytes(b"changed whole owner\n")
            return code
        with self.assertRaises(BaseExceptionGroup):
            self.f.check(changed)
        self.assertFalse((self.f.control / "actual-check-01/COMPLETION.json").exists())

    def test_installed_drift_refused(self):
        self.f.place()
        def changed(*args):
            code = self.f.native_success(*args)
            (self.f.installed / "runtime.py").write_bytes(b"changed installed\n")
            return code
        with self.assertRaises(BaseExceptionGroup):
            self.f.check(changed)

    def test_raw_index_drift_refused(self):
        self.f.place()
        def changed(*args):
            code = self.f.native_success(*args)
            Path(self.f.plan["raw_index"]["path"]).write_bytes(b"changed raw index\n")
            return code
        with self.assertRaises(BaseExceptionGroup):
            self.f.check(changed)

    def test_all_protected_guards_attempted_after_first_failure(self):
        other = self.directory / "other"
        other.mkdir()
        other_installed = self.directory / "other-installed"
        other_installed.mkdir()
        other_index = write(self.directory / "other-index", b"other index")
        base = {**self.f.base, "root": str(other), "files": {}, "canonical_files": {}, "installed_files": {}}
        row = {"root": str(other), "installed_root": str(other_installed),
               "baseline": write(self.directory / "other-baseline.json", base),
               "raw_index": other_index, "raw_index_mode": 0o600}
        self.f.indices[str(other)] = other_index["path"]
        plan = {**self.f.plan, "protected": [row]}
        (self.f.root / "unrelated.txt").write_bytes(b"drift")
        with self.assertRaises(BaseExceptionGroup):
            h.guard(h.Inputs(), self.f.host, plan, self.f.base)
        self.assertIn(("state", str(other)), self.f.host.calls)
        self.assertIn(("index", str(other)), self.f.host.calls)
        self.assertIn(("interpreter", None), self.f.host.calls)

    def test_native_save_counter_refused(self):
        self.f.place()
        def wrong(*args):
            self.f.native_success(*args)
            path = self.f.control / "native-check-01/FINAL.json"
            value = json.loads(path.read_bytes())
            value["shared_save_calls_attempted"] = 1
            path.write_bytes(json.dumps(value).encode())
            return 0
        with self.assertRaises(BaseExceptionGroup):
            self.f.check(wrong)

    def test_native_boolean_counter_refused(self):
        self.f.place()
        def wrong(*args):
            self.f.native_success(*args)
            path = self.f.control / "native-check-01/FINAL.json"
            value = json.loads(path.read_bytes())
            value["v4_validation_calls_attempted"] = True
            path.write_bytes(json.dumps(value).encode())
            return 0
        with self.assertRaises(BaseExceptionGroup):
            self.f.check(wrong)

    def test_whole_result_mismatch_refused(self):
        self.f.place()
        def wrong(*args):
            self.f.native_success(*args)
            result_path = self.f.control / "native-check-01/VALIDATION-RESULT.json"
            result = json.loads(result_path.read_bytes())
            result["synthetic"]["boolean"] = 1
            result_path.write_bytes(json.dumps(result).encode())
            final_path = self.f.control / "native-check-01/FINAL.json"
            final = json.loads(final_path.read_bytes())
            final["validation_result"] = {**pin(result_path), "path": "VALIDATION-RESULT.json"}
            final_path.write_bytes(json.dumps(final).encode())
            return 0
        with self.assertRaises(BaseExceptionGroup):
            self.f.check(wrong)

    def test_native_attempt_symlink_refused(self):
        self.f.place()
        (self.f.control / "native-check-01").symlink_to(self.directory / "absent")
        with self.assertRaises(ValueError):
            self.f.check()


class LeaseFixtureIsolation(unittest.TestCase):
    def namespace(self):
        return {name: module for name, module in sys.modules.items()
                if name == "plugins" or name.startswith("plugins.")}

    def sentinels(self):
        return {name: ModuleType(name) for name in (
            "plugins", "plugins.lock_manager", "plugins.repository_settings", "plugins.retained")}

    def assert_restored(self, previous):
        current = self.namespace()
        self.assertEqual(set(current), set(previous))
        for name, module in previous.items():
            self.assertIs(current[name], module)

    def test_existing_modules_restored_after_real_fixture_success(self):
        with patch.dict(sys.modules, self.sentinels()):
            previous = self.namespace()
            result = unittest.TestResult()
            Controls("test_valid_place_then_check_separate").run(result)
            self.assertTrue(result.wasSuccessful(), repr(result.errors + result.failures))
            self.assertEqual(result.testsRun, 1)
            self.assert_restored(previous)

    def test_existing_modules_restored_after_fixture_construction_failure(self):
        def refuse(_directory):
            self.assertEqual(self.namespace(), {})
            raise RuntimeError("synthetic fixture construction failure")

        with patch.dict(sys.modules, self.sentinels()):
            previous = self.namespace()
            result = unittest.TestResult()
            with patch.dict(Controls.setUp.__globals__, {"Fixture": refuse}):
                Controls("test_native_argv_check_only").run(result)
            self.assertEqual(len(result.errors), 1)
            self.assertIn("synthetic fixture construction failure", result.errors[0][1])
            self.assert_restored(previous)

    def test_exception_removes_synthetic_entries_preserves_unrelated_modules(self):
        unrelated = ModuleType("plugins_extra_fixture")
        with patch.dict(sys.modules, {**self.sentinels(), "plugins_extra_fixture": unrelated}):
            previous = self.namespace()
            with self.assertRaisesRegex(RuntimeError, "synthetic body failure"):
                with isolated_lease_modules():
                    self.assertEqual(self.namespace(), {})
                    self.assertIs(sys.modules["plugins_extra_fixture"], unrelated)
                    sys.modules["plugins.synthetic_new"] = ModuleType("plugins.synthetic_new")
                    raise RuntimeError("synthetic body failure")
            self.assertIs(sys.modules["plugins_extra_fixture"], unrelated)
            self.assert_restored(previous)


class FreshProcessContrasts(unittest.TestCase):
    setUp = Controls.setUp

    def child(self, source, tests, label):
        command = [sys.executable, "-I", "-B", str(Path(__file__).absolute()), "-q",
                   *(name.split(".", 1)[1] for name in tests)]
        environment = {**os.environ, "ORIGINAL_CHECK_SOURCE": str(source),
                       "ORIGINAL_CHECK_TEST_STATE": str(self.directory / label / "fixtures"),
                       "PYTHONDONTWRITEBYTECODE": "1"}
        folder = self.directory / label
        folder.mkdir()
        with (folder / "stdout").open("xb") as out, (folder / "stderr").open("xb") as err:
            result = subprocess.run(command, cwd=Path(__file__).parent, env=environment,
                                    stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                    timeout=90, check=False)
        write(folder / "COMMAND.json", {"argv": command, "source": pin(source),
                                      "exit_code": result.returncode,
                                      "stdout": pin(folder / "stdout"), "stderr": pin(folder / "stderr")})
        return result.returncode, (folder / "stderr").read_text()

    def test_changed_dispatch_contrast(self):
        raw = SOURCE.read_text()
        before = 'plan["entry"]["path"], "check", "--review-profile"'
        self.assertEqual(raw.count(before), 1)
        mutant = self.directory / "save-dispatch-mutant.py"
        write(mutant, raw.replace(before, 'plan["entry"]["path"], "save", "--review-profile"', 1).encode())
        names = ["test_run_original_occurrence_check_20261209.Controls.test_native_argv_check_only",
                 "test_run_original_occurrence_check_20261209.Controls.test_plan_is_unissued_no_operation"]
        self.assertEqual(self.child(SOURCE, names, "positive")[0], 0)
        code, stderr = self.child(mutant, names, "mutant")
        self.assertEqual(code, 1)
        self.assertIn("FAIL:", stderr)
        self.assertIn("'save' != 'check'", stderr)
        self.assertIn("Ran 2 tests", stderr)

    def test_postguard_removal_contrast(self):
        raw = SOURCE.read_text()
        before = "lambda: guard(inputs, host, plan, base)"
        self.assertEqual(raw.count(before), 1)
        mutant = self.directory / "postguard-mutant.py"
        replacement = ('lambda: {"states": {"selected": base}, "raw_indices": '
                       '{"selected": plan["raw_index"]["sha256"]}}')
        write(mutant, raw.replace(before, replacement, 1).encode())
        names = ["test_run_original_occurrence_check_20261209.Controls.test_postguard_rejects_unrelated_owner_change",
                 "test_run_original_occurrence_check_20261209.Controls.test_native_argv_check_only"]
        self.assertEqual(self.child(SOURCE, names, "positive")[0], 0)
        code, stderr = self.child(mutant, names, "mutant")
        self.assertEqual(code, 1)
        self.assertIn("not raised", stderr)
        self.assertIn("Ran 2 tests", stderr)

    def test_isolated_lease_import_setup_contrast(self):
        raw = SOURCE.read_text()
        before = "sys.path[:0] = [str(claw), str(claw / \"src\")]"
        self.assertEqual(raw.count(before), 1)
        mutant = self.directory / "lease-import-mutant.py"
        write(mutant, raw.replace(before, "pass  # omitted registered lease import path", 1).encode())
        names = ["test_run_original_occurrence_check_20261209.Controls.test_lease_import_path_and_cleanup",
                 "test_run_original_occurrence_check_20261209.Controls.test_native_argv_check_only"]
        self.assertEqual(self.child(SOURCE, names, "positive")[0], 0)
        code, stderr = self.child(mutant, names, "mutant")
        self.assertEqual(code, 1)
        self.assertIn("ModuleNotFoundError", stderr)
        self.assertIn("plugins", stderr)
        self.assertIn("Ran 2 tests", stderr)

    def test_removed_selected_map_binding_contrast(self):
        raw = SOURCE.read_text()
        before = 'same(plan["case"], row["case"]) and plan["root"] == original["root"]'
        self.assertEqual(raw.count(before), 1)
        mutant = self.directory / "selection-mutant.py"
        write(mutant, raw.replace(before, 'plan["root"] == original["root"]', 1).encode())
        names = ["module.Controls.test_selected_metadata_cannot_cross_bind",
                 "module.Controls.test_all20_exact_metadata_selections"]
        self.assertEqual(self.child(SOURCE, names, "positive")[0], 0)
        code, stderr = self.child(mutant, names, "mutant")
        self.assertEqual(code, 1)
        self.assertIn("not raised", stderr)
        self.assertIn("Ran 2 tests", stderr)

    def test_removed_actual_canary_gate_contrast(self):
        raw = SOURCE.read_text()
        before = "    canary_gate(inputs, host, request, plan, case, base)\n"
        self.assertEqual(raw.count(before), 1)
        mutant = self.directory / "canary-gate-mutant.py"
        write(mutant, raw.replace(before, "    pass  # missing actual canary gate\n", 1).encode())
        names = ["module.Controls.test_noncanary_refuses_missing_canary_before_launch",
                 "module.Controls.test_actual_canary_acceptance_allows_distinct_bound_b_runtime"]
        self.assertEqual(self.child(SOURCE, names, "positive")[0], 0)
        code, stderr = self.child(mutant, names, "mutant")
        self.assertEqual(code, 1)
        self.assertIn("FAIL:", stderr)
        self.assertIn("not raised", stderr)
        self.assertIn("Ran 2 tests", stderr)


if __name__ == "__main__":
    unittest.main()

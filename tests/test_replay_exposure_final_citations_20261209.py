"""Offline component contracts, 2026-12-09; issues 220/228/267.

Synthetic registered modules model the lifecycle boundary; they are explicitly
NOT native qualification or a real StageSession validation. Typed fixtures have
ten cases, sixty axes, paper/authority/structured/inspection representations.
No private data, live sources, target inventory, native import or subprocess CLI.
Use a durable --basetemp beneath this checkout's .temp.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import os
import subprocess
import sys
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/adhoc/replay_exposure_final_citations_20261209.py"
CATEGORIES = ("claim", "literature", "subject_node", "relation", "object_node", "source_fidelity")


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def consumer():
    return load(Path(os.environ.get("EXPOSURE_CITATIONS_TEST_SOURCE", SOURCE)), "citations_test")


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def pin(path):
    raw = path.read_bytes()
    return {"path": str(path), "sha256": sha256(raw).hexdigest(), "bytes": len(raw)}


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value if isinstance(value, bytes) else encoded(value))
    return pin(path)


def relative(path):
    return {"path": path, "sha256": "a" * 64}


NATIVE_FIXTURE = """
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

READY = True
_GRAPH = None
_ACTIVE = None
EVENTS = []
FAULT = None
LIVE_REGISTRY = {}

class StageGraph:
    def __init__(self, request, request_pin, stage):
        global _GRAPH
        self.request, self.request_pin, self.stage = request, request_pin, stage
        self.used = self.poisoned = False
        self.roots = (Path(request["root"]), Path(request["root"] + "-installed"),
                      Path(request["root"] + "-execution"))
        self.caller = SimpleNamespace(canonical=ENCODE, recheck=lambda: EVENTS.append("caller-recheck"))
        self.path = (*sys.path, str(self.roots[2] / "synthetic-active-path"))
        self.modules = {"synthetic_stage": stage}
        _GRAPH = self

def _audit(graph):
    assert type(graph) is StageGraph and graph is _GRAPH
    if tuple(sys.path) != graph.path:
        raise ValueError("Stage module path changed")
    if LIVE_REGISTRY.keys() != graph.modules.keys() or any(
            LIVE_REGISTRY[name] is not module for name, module in graph.modules.items()):
        raise ValueError("Stage canonical module registry differs")
    EVENTS.append("audit")

def assert_active(graph):
    assert _ACTIVE is graph
    _audit(graph)

def check_snapshot(graph, bindings, correspondence):
    assert_active(graph)
    assert graph.snapshot == ENCODE({"bindings": bindings, "correspondence": correspondence})

def recheck(graph):
    assert_active(graph)

@contextmanager
def _activate(graph):
    global _ACTIVE, LIVE_REGISTRY
    assert _ACTIVE is None
    oldpath, old_registry = list(sys.path), LIVE_REGISTRY
    sys.path[:] = graph.path
    LIVE_REGISTRY = dict(graph.modules)
    _ACTIVE = graph
    EVENTS.append("activate")
    try:
        _audit(graph)
        yield
        _audit(graph)
    except BaseException:
        graph.poisoned = True
        raise
    finally:
        _ACTIVE = None
        sys.path[:] = oldpath
        LIVE_REGISTRY = old_registry
        EVENTS.append("restore")

class StageSession:
    def __init__(self, phase, graph, rows, correspondence):
        self.phase, self.graph = phase, graph
        phase.check_snapshot(graph, rows, correspondence)
    def runtime_manifest(self):
        return DOCUMENT["runtime"]
    def _selector(self):
        self.phase.assert_active(self.graph)
    def _context(self):
        self.phase.assert_active(self.graph)
    def _recheck(self, root, result):
        self.phase.assert_active(self.graph)
        EVENTS.append("stage-recheck")
        assert result["runtime"] == RUNTIME
        assert result["stage_context"] == self.graph.request["context"]
    def _outputs(self, root, seal_pin):
        self.phase.assert_active(self.graph)
        return DOCUMENT, MATRIX, RECEIPT
    def validate_final_v4(self, root):
        self.phase.assert_active(self.graph)
        EVENTS.append("intrinsic-full-replay")
        if FAULT == "validation":
            raise ValueError("synthetic intrinsic replay refusal")
        assert DOCUMENT["runtime"] == RUNTIME
    def check_final_v4(self, root, *, seal_pin):
        EVENTS.append("check-final")
        self.validate_final_v4(root)
        return {"status": "FINAL_V4_DRAFT_SEAL_CHECKED_NOT_ADMITTED",
                "seal": seal_pin, "receipt": RECEIPT, "cases": 10, "authored_axes": 60,
                "native_admission": False, "scientific_approval": False,
                "calibration_credit": 0, "production_credit": 0,
                "canonical_persistence": "not_attempted"}

class Parent:
    def recheck(self):
        assert PHASE._ACTIVE is None
        EVENTS.append("parent-recheck")
        if FAULT == "parent-after" and EVENTS.count("parent-recheck") > 1:
            raise ValueError("synthetic parent recheck refusal")
    def original_bindings(self):
        return CAPTURED
    def correspondence(self):
        return CORRESPONDENCE

@contextmanager
def open_parent_context(**kwargs):
    EVENTS.append("parent-open")
    handle = Parent()
    try:
        yield handle
    finally:
        handle.recheck()
        EVENTS.append("parent-close")
"""


class Reader:
    def __init__(self, root, docs):
        self.root, self.docs, self.pins = root, docs, {}

    def json(self, value):
        self.pins[value["path"]] = value["sha256"]
        return deepcopy(self.docs[value["path"]])

    def recheck(self):
        pass


def binding_fixture(docs):
    def links(review, eid):
        axes, dimensions = [], []
        for row in review["assessments"]:
            if eid in row["evidence_ids"]:
                axes.append(next(d["value"] for d in row["dimensions"] if d["name"] == "axis"))
                dimensions.extend(d["name"] for d in row["dimensions"] if eid in d["evidence_ids"])
        return axes, sorted(set(dimensions)), []

    def coverage(witnesses, eid, *, eligible):
        assert eligible is True
        return [c for c in witnesses[eid]["coverage"] if c["eligible"] is True]

    def matches(cell, purpose, axis, dimension, field, scope):
        return (cell["purpose"], cell["axis"], cell["dimension"], cell["field"], cell["scope"]) == (
            purpose, axis, dimension, field, scope)

    def limits(actual):
        assert actual["native_admission"] is False and actual["scientific_approval"] is False
        assert type(actual["production_credit"]) is int and actual["production_credit"] == 0

    native = SimpleNamespace(
        STRUCTURED="structured", ROLE_STRUCTURED="role", CATEGORY_STRUCTURED="category",
        FIELDS={"relation": ["relation"]}, literal=SimpleNamespace(DETAILS={"relation": ["definition"]}),
        _coverage=coverage, _matches=matches)
    return SimpleNamespace(
        rounds=SimpleNamespace(CATEGORIES=CATEGORIES),
        local=SimpleNamespace(adapter=SimpleNamespace(prior=native, _links=links), _result_limits=limits),
        Reader=lambda root: Reader(root, docs))


def data_fixture():
    manifest, audit, validations, docs = {"cases": []}, {"final_cases": []}, [], {}
    kinds = ["packet", "jats", "europepmc_abstract", "authority", "structured", "role", "category",
             "inspection", "jats", "inspection"]
    for number, kind in enumerate(kinds):
        cid, occurrence, eid, mid = f"case-{number}", f"occurrence-{number}", f"evidence-{number}", f"source-{number}"
        input_pin = relative(f"source/{number}.json")
        evidence = {"evidence_id": eid, "quote": "synthetic literal" if kind in {
            "jats", "europepmc_abstract", "authority"} else None}
        assessments = []
        for axis in CATEGORIES:
            values = {"axis": axis, "category": "INCORRECT" if axis == "relation" else "CONSISTENT",
                      "scope": "exact", "definition": "synthetic"}
            assessments.append({"evidence_ids": [eid], "dimensions": [
                {"name": name, "value": value, "evidence_ids": [eid]} for name, value in values.items()]})
        review = {"evidence": [evidence], "assessments": assessments}
        proof = {"evidence_id": eid, "input": input_pin, "kind": kind, "scope": "exact",
                 "support": "refutes", "axes": list(CATEGORIES)}
        actual = {"occurrence_id": occurrence, "native_admission": False,
                  "scientific_approval": False, "production_credit": 0,
                  "inspection_context": {}, "authority_candidates": {}}
        mapping = {"manifest_evidence_id": mid, "input": input_pin,
                   "representation": "proof", "proof_verified": True}
        catalog = {"entries": []}
        if kind == "inspection":
            mapping.update(representation="inspection_context", proof_verified=False, eligibility="none")
            catalog["entries"] = [{"evidence_id": eid, "input": input_pin,
                                   "canonical_evidence": evidence, "inspection": {"exposure": "declared"}}]
            actual["inspection_context"][eid] = {"input": input_pin, "proof_verified": False,
                                                "eligibility": "none"}
        elif kind in {"structured", "role", "category"}:
            actual["authority_candidates"][eid] = {
                "candidate_replay": proof, "evidence_use": proof, "qualification": {"verified": True},
                "coverage": [{"eligible": True, "purpose": "definition", "axis": "relation",
                              "dimension": "definition", "field": "relation", "scope": "exact"},
                             {"eligible": False, "purpose": "definition", "axis": "relation",
                              "dimension": "definition", "field": "relation", "scope": "exact"}]}
        review_pin, proof_pin, catalog_pin = (relative(f"{cid}/{name}.json")
                                             for name in ("review", "proofs", "catalog"))
        docs[review_pin["path"]] = review
        docs[proof_pin["path"]] = {"proofs": [] if kind == "inspection" else [proof],
                                   "inspection_catalog": catalog_pin}
        docs[catalog_pin["path"]] = catalog
        validations.append({"case_id": cid, "review": review_pin, "proofs": proof_pin,
                            "result": {"evidence_mapping": {eid: mapping}, "validation": actual}})
        manifest["cases"].append({"case_id": cid, "occurrence_id": occurrence, "evidence_ids": [mid]})
        audit["final_cases"].append({"case_id": cid, "occurrence_id": occurrence,
                                    "assessments": [{"axis": a, "evidence_ids": [mid]} for a in CATEGORIES]})
    return manifest, audit, validations, docs


@pytest.fixture
def prepared(tmp_path, consumer):
    stage = load(Path(put(tmp_path / "stage.py", NATIVE_FIXTURE.encode())["path"]), "fixture_stage")
    phase = load(Path(put(tmp_path / "phase.py", NATIVE_FIXTURE.encode())["path"]), "fixture_phase")
    parent = load(Path(put(tmp_path / "parent.py", NATIVE_FIXTURE.encode())["path"]), "fixture_parent")
    phase.ENCODE = encoded
    parent.PHASE = phase
    root = tmp_path / "stage-root"
    root.mkdir()
    config = {"schema": consumer.CONFIG, "review_profile": consumer.PROFILE,
              **{k: relative(k + ".json") for k in (
                  "manifest", "selector", "stage_context", "final_seal", "audit")}}
    sources = {"phase": pin(Path(phase.__file__)), "implementation": pin(Path(stage.__file__)),
               "parent_adapter": pin(Path(parent.__file__))}
    request = {**sources, "root": str(root), "operation": "check_final",
               "operands": {"seal_pin": config["final_seal"]}, "manifest": config["manifest"],
               "selector": config["selector"], "context": config["stage_context"],
               "initial_selector": relative("initial-selector.json"),
               "parent_context": {"root": str(tmp_path / "parents"), "context": relative("parents.json")},
               "original_roots": {s: str(tmp_path / s) for s in ("reviewer-a", "reviewer-b")}}
    request_pin = put(tmp_path / "phase-request.json", request)
    graph = phase.StageGraph(request, request_pin, stage)
    rows = []
    identities = {f"case-{n}": {"reviewer": {"id": f"old-{n}", "historical_exposure": "declared"},
                               "authored_identity": {"id": f"author-{n}"}} for n in range(10)}
    for slot, original_root in request["original_roots"].items():
        rows.append({"root": original_root, "record": {
            "slot": slot, "root": original_root, "seal_root": original_root + "-seal"},
            "document": {"manifest": request["manifest"], "selector": request["initial_selector"],
                         "case_identities": identities},
            "matrix": {"case_identities": identities}, "inputs": []})
    parent.CAPTURED = {"context_reference": request["parent_context"], "originals": rows}
    parent.CORRESPONDENCE = {"retained_parent_context": request["parent_context"],
                             "exact_registration_projection": True}
    manifest, audit, validations, docs = data_fixture()
    docs[config["manifest"]["path"]], docs[config["audit"]["path"]] = manifest, audit
    stage.binding = binding_fixture(docs)
    stage.RUNTIME = {"binding": "synthetic-exact-runtime", "phase": sources["phase"]["sha256"]}
    stage.DOCUMENT = {"schema": consumer.SEAL, "scope": consumer.SCOPE,
                      "review_profile": consumer.PROFILE, **{k: config[k] for k in (
                          "manifest", "selector", "stage_context", "audit")},
                      "runtime": deepcopy(stage.RUNTIME), "validations": validations,
                      "reviewer": {"historical_exposure": "own-prior and parent exposure retained"},
                      "saved_at": "2026-01-01T00:00:00+00:00", "inputs": [],
                      "original_inputs": [{"root": r["root"], "inputs": r["inputs"]} for r in rows]}
    stage.MATRIX, stage.RECEIPT = {"cases": audit["final_cases"]}, relative("seal-receipt.json")
    reg = {"schema": consumer.REGISTRATION, "issued": True, "issuer": "Root",
           "issued_at_utc": "2026-01-01T00:00:00+00:00", "implementation": pin(Path(consumer.__file__)),
           "sources": sources, "phase_request": request_pin,
           "config": put(tmp_path / "config.json", config), "mode": "canary", "case_id": "case-0",
           "canary": None, "grants": consumer.GRANTS,
           "source_review": put(tmp_path / "source-review.json", {
               "source_readiness": True, "implementation": pin(Path(consumer.__file__)),
               "sources": sources})}
    data = SimpleNamespace(consumer=consumer, root=root, directory=tmp_path, phase=phase,
                           stage=stage, parent=parent, graph=graph, reg=reg, config=config,
                           docs=docs, manifest=manifest, audit=audit, request=request)
    bind_registration(data, "original")
    return data


def bind_registration(data, suffix):
    reg = deepcopy(data.reg)
    reg.pop("configuration_review", None)
    review = {"schema": data.consumer.REGISTRATION + "/acceptance", "accepted": True,
              "registration_projection": deepcopy(reg)}
    reg["configuration_review"] = put(data.directory / f"review-{suffix}.json", review)
    data.reg = reg
    data.registration = put(data.directory / f"registration-{suffix}.json", reg)
    return data.registration


def run(data):
    return data.consumer.replay_exposure_final_citations(
        data.phase, data.graph, parent_adapter=data.parent, parent_kwargs={},
        registration_pin=data.registration)


def test_complete_synthetic_registered_canary(prepared):
    d = prepared
    result = run(d)
    assert result["denominator"] == {"cases": 10, "axes": 60, "source_slots": 10, "source_axis_links": 60}
    assert len(result["canonical_evidence_inventory"]) == 10
    assert d.stage.EVENTS.count("check-final") == d.stage.EVENTS.count("intrinsic-full-replay") == 1
    assert d.parent.EVENTS.count("parent-open") == 1
    assert d.parent.EVENTS.count("parent-recheck") == 3
    assert d.phase._ACTIVE is None and d.graph.used
    assert tuple(sys.path) != d.graph.path and d.phase.LIVE_REGISTRY == {}
    assert result["reviewer"]["historical_exposure"] == d.stage.DOCUMENT["reviewer"]["historical_exposure"]
    assert result["source_provenance"] == "separately_registered_after_original_authorship"
    assert result["native_admission"] is result["scientific_approval"] is False
    assert result["calibration_credit"] == result["production_credit"] == 0
    with pytest.raises(ValueError, match="Unused genuine"):
        run(d)


@pytest.mark.parametrize("changed", ["schema", "profile", "context", "selector", "seal", "extra"])
def test_config_refusal(prepared, changed):
    d = prepared
    config = deepcopy(d.config)
    key = {"profile": "review_profile", "context": "stage_context", "seal": "final_seal"}.get(changed, changed)
    config[key] = "legacy" if key in {"schema", "review_profile", "extra"} else relative("other.json")
    d.reg["config"] = put(d.directory / "changed-config.json", config)
    bind_registration(d, "changed")
    with pytest.raises(ValueError):
        run(d)
    assert not d.graph.used and not d.parent.EVENTS


@pytest.mark.parametrize("changed", ["implementation", "phase", "parent", "stage", "review", "request", "grants"])
def test_registered_source_and_request_refusal(prepared, changed):
    d = prepared
    if changed == "implementation":
        d.reg["implementation"]["sha256"] = "0" * 64
    elif changed in {"phase", "parent", "stage"}:
        module = getattr(d, changed)
        Path(module.__file__).write_text(Path(module.__file__).read_text() + "\n# changed\n")
    elif changed == "review":
        d.reg["source_review"] = put(d.directory / "bad-review.json", {"source_readiness": False})
    elif changed == "request":
        d.graph.request["context"] = relative("changed.json")
    else:
        d.reg["grants"] = {**d.reg["grants"], "SAVE": 1}
    bind_registration(d, "changed")
    with pytest.raises((ValueError, KeyError)):
        run(d)
    assert not d.parent.EVENTS


@pytest.mark.parametrize("changed", ["parent-context", "identities", "duplicate-parent", "parent-manifest"])
def test_parent_snapshot_refusal_is_rechecked(prepared, changed):
    d = prepared
    if changed == "parent-context":
        d.parent.CAPTURED["context_reference"] = {"root": "other", "context": relative("bad.json")}
    elif changed == "identities":
        d.parent.CAPTURED["originals"][0]["document"]["case_identities"] = {}
    elif changed == "duplicate-parent":
        d.parent.CAPTURED["originals"][1] = deepcopy(d.parent.CAPTURED["originals"][0])
    else:
        d.parent.CAPTURED["originals"][0]["document"]["manifest"] = relative("other.json")
    with pytest.raises(ValueError):
        run(d)
    assert d.graph.used and d.graph.poisoned and d.phase._ACTIVE is None
    assert d.parent.EVENTS.count("parent-recheck") == 3
    assert "caller-recheck" in d.phase.EVENTS


@pytest.mark.parametrize("failure", ["validation", "runtime", "parent-after", "projection"])
def test_exception_restores_phase_and_rechecks_actual_parent(prepared, failure):
    d = prepared
    if failure == "validation":
        d.stage.FAULT = "validation"
    elif failure == "runtime":
        d.stage.DOCUMENT["runtime"]["binding"] = "changed"
    elif failure == "parent-after":
        d.parent.FAULT = "parent-after"
    else:
        d.audit["final_cases"].pop()
    with pytest.raises((ValueError, AssertionError)):
        run(d)
    assert d.phase._ACTIVE is None and d.graph.poisoned and d.graph.used
    assert tuple(sys.path) != d.graph.path and d.phase.LIVE_REGISTRY == {}
    assert d.parent.EVENTS.count("parent-recheck") == 3
    assert "caller-recheck" in d.phase.EVENTS
    if failure != "parent-after":
        assert "restore" in d.phase.EVENTS


@pytest.mark.parametrize("changed", ["duplicate-case", "omitted-case", "duplicate-axis", "omitted-axis",
                                    "duplicate-source", "wrong-source", "wrong-occurrence"])
def test_exact_audit_denominator_refusal(prepared, changed):
    d = prepared
    audit = d.audit
    if changed == "duplicate-case":
        audit["final_cases"][-1] = deepcopy(audit["final_cases"][0])
    elif changed == "omitted-case":
        audit["final_cases"].pop()
    elif changed == "duplicate-axis":
        audit["final_cases"][0]["assessments"][-1] = deepcopy(audit["final_cases"][0]["assessments"][0])
    elif changed == "omitted-axis":
        audit["final_cases"][0]["assessments"].pop()
    elif changed == "duplicate-source":
        audit["final_cases"][0]["assessments"][0]["evidence_ids"] *= 2
    elif changed == "wrong-source":
        audit["final_cases"][0]["assessments"][0]["evidence_ids"] = ["outside"]
    else:
        audit["final_cases"][0]["occurrence_id"] = "other"
    with pytest.raises(ValueError):
        run(d)


@pytest.mark.parametrize("changed", ["duplicate-proof", "duplicate-context", "overlap",
                                    "omitted-evidence", "context-proof", "context-eligible",
                                    "duplicate-dimension", "missing-axis"])
def test_evidence_partition_refusal(prepared, changed):
    d = prepared
    if changed == "duplicate-proof":
        d.docs["case-0/proofs.json"]["proofs"] *= 2
    elif changed == "duplicate-context":
        d.docs["case-7/catalog.json"]["entries"] *= 2
    elif changed == "overlap":
        d.docs["case-7/proofs.json"]["proofs"] = [{"evidence_id": "evidence-7"}]
    elif changed == "omitted-evidence":
        d.docs["case-0/review.json"]["evidence"] = []
    elif changed in {"context-proof", "context-eligible"}:
        item = d.stage.DOCUMENT["validations"][7]["result"]["evidence_mapping"]["evidence-7"]
        item["proof_verified" if changed == "context-proof" else "eligibility"] = (
            True if changed == "context-proof" else "exact")
    elif changed == "duplicate-dimension":
        row = d.docs["case-0/review.json"]["assessments"][0]
        row["dimensions"].append(deepcopy(row["dimensions"][0]))
    else:
        d.docs["case-0/review.json"]["assessments"].pop()
    with pytest.raises(ValueError):
        run(d)


def test_typed_paths_and_no_context_credit(prepared):
    items = run(prepared)["canonical_evidence_inventory"]
    for i in items:
        if i["representation"] == "inspection_context":
            assert i["proof_verified"] is i["literal_quote_verified"] is False
            assert i["eligibility"] == "none" and not i["qualified_exact_refuting_cells"]
        elif i["kind"] in {"jats", "europepmc_abstract"}:
            assert i["literal_quote_verified"] and i["exact_paper_directions"] == ["refutes"]
        elif i["kind"] == "authority":
            assert i["literal_quote_verified"] and not i["exact_paper_directions"]
        elif i["kind"] in {"structured", "role", "category"}:
            assert len(i["qualified_exact_refuting_cells"]) == 1
            assert i["qualification"] == {"verified": True}


@pytest.mark.parametrize("field,value", [
    ("scope", "context"), ("support", "supports"), ("axes", ["claim"]),
])
def test_structured_requires_exact_refuting_covered_cell(prepared, field, value):
    d = prepared
    proof = d.docs["case-4/proofs.json"]["proofs"][0]
    proof[field] = value
    actual = d.stage.DOCUMENT["validations"][4]["result"]["validation"]["authority_candidates"]["evidence-4"]
    actual["candidate_replay"] = proof
    items = run(d)["canonical_evidence_inventory"]
    item = next(i for i in items if i["case_id"] == "case-4")
    assert item["qualified_exact_refuting_cells"] == []


@pytest.mark.parametrize("field,value", [("scope", "context"), ("support", "context_only"),
                                        ("axes", ["claim"])])
def test_paper_direction_requires_exact_two_axis_binding(prepared, field, value):
    d = prepared
    d.docs["case-1/proofs.json"]["proofs"][0][field] = value
    item = next(i for i in run(d)["canonical_evidence_inventory"] if i["case_id"] == "case-1")
    assert item["literal_quote_verified"] and item["exact_paper_directions"] == []


def test_missing_literal_refuses(prepared):
    prepared.docs["case-1/review.json"]["evidence"][0]["quote"] = None
    with pytest.raises(ValueError, match="literal quote"):
        run(prepared)


def test_canary_then_separately_registered_batch(prepared):
    d = prepared
    canary = run(d)
    canary_pin = put(d.directory / "canary.json", canary)
    d.graph = d.phase.StageGraph(d.request, d.graph.request_pin, d.stage)
    d.reg.update(mode="batch", case_id=None, canary=canary_pin)
    bind_registration(d, "batch")
    result = run(d)
    assert result["counts"]["selected_source_slots"] == 10
    assert result["prior_canary_observed_at_utc"] == canary["observed_at_utc"]
    assert result["inputs"] == canary["inputs"]
    assert result["canonical_evidence_inventory"] == canary["canonical_evidence_inventory"]
    assert d.stage.EVENTS.count("check-final") == 2


@pytest.mark.parametrize("change", ["numeric-false", "runtime", "parent", "rows", "identity", "clock"])
def test_repinned_canary_correspondence_refuses(prepared, change):
    d = prepared
    canary = run(d)
    if change == "numeric-false":
        canary["native_admission"] = 0
    elif change == "runtime":
        canary["native_runtime"]["binding"] = "different"
    elif change == "parent":
        canary["parent_correspondence"] = {}
    elif change == "rows":
        canary["rows"] = []
    elif change == "identity":
        canary["reviewer"]["historical_exposure"] = "blind"
    else:
        canary["observed_at_utc"] = ""
    d.graph = d.phase.StageGraph(d.request, d.graph.request_pin, d.stage)
    d.reg.update(mode="batch", case_id=None, canary=put(d.directory / "bad-canary.json", canary))
    bind_registration(d, "bad-batch")
    with pytest.raises(ValueError):
        run(d)
    assert d.phase._ACTIVE is None


@pytest.mark.parametrize("changed", ["symlink", "nonregular", "hash", "size", "duplicate", "nonfinite"])
def test_external_reader_refuses(tmp_path, consumer, changed):
    path = tmp_path / "input.json"
    item = put(path, {"value": 1})
    if changed == "symlink":
        target = tmp_path / "target.json"
        path.rename(target)
        path.symlink_to(target)
    elif changed == "nonregular":
        path.unlink()
        path.mkdir()
    elif changed == "hash":
        item["sha256"] = "0" * 64
    elif changed == "size":
        item["bytes"] = True
    elif changed == "duplicate":
        item = put(path, b'{"x":1,"x":2}')
    else:
        item = put(path, b'{"x":NaN}')
    with pytest.raises(ValueError):
        consumer.External().json(item)


def test_value_comparison_is_type_faithful(consumer):
    assert consumer.same({"a": [1, False]}, {"a": [1, False]})
    assert not consumer.same({"a": [1]}, {"a": [True]})
    assert not consumer.same({"a": [0]}, {"a": [False]})
    assert not consumer.same({"a": [1]}, {"a": [1.0]})


def test_foreign_graph_refuses(prepared):
    d = prepared
    d.graph = SimpleNamespace(**vars(d.graph))
    with pytest.raises(ValueError, match="genuine StageGraph"):
        run(d)


def test_legacy_predecessor_profile_is_not_relabelled(consumer):
    original = (ROOT / "scripts/adhoc/replay_m5_final_citations_v4_20261201.py").read_bytes()
    assert sha256(original).hexdigest() == "35f45e2142e540784fa83eb3e96b9239dfe71916c8ca31695bfd7dd3c75a169c"
    assert b"config[\"review_profile\"] == binding.local.adapter.PROFILE" in original
    assert consumer.PROFILE.endswith("nonpaper-applicability-candidate/v1")


def test_legacy_function_rejects_current_profile_without_runtime_import(prepared):
    """Execute the exact predecessor's entry function in isolated synthetic globals.

    This proves its fixed-profile refusal, not a legacy or current native replay.
    """
    d = prepared
    path = ROOT / "scripts/adhoc/replay_m5_final_citations_v4_20261201.py"
    tree = ast.parse(path.read_text(), filename=str(path))
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == "replay_final_citations_v4")
    old_config = {k: deepcopy(d.config[k]) for k in ("review_profile", "manifest", "final_seal", "audit")}
    old_config.update(schema="edgemech-final-v4-citation-config/v1", consumer_sha256="a" * 64)
    binding = SimpleNamespace(
        Reader=lambda root: SimpleNamespace(json=lambda pin: old_config),
        closed=d.consumer.closed,
        local=SimpleNamespace(adapter=SimpleNamespace(PROFILE="edgemech-occurrence-review/v4-inspection-candidate")))
    namespace = {"binding": binding, "_require": d.consumer.require, "CONFIG": old_config["schema"]}
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), "exec"), namespace)
    with pytest.raises(ValueError, match="Wrong final citation profile"):
        namespace["replay_final_citations_v4"](d.root, config_pin=relative("config.json"), mode="canary")
    assert run(d)["denominator"]["axes"] == 60


@pytest.mark.parametrize("kind", ["parent-context", "inspection-proof", "prior-canary-registration"])
def test_fresh_process_guard_removal_contrasts(tmp_path, consumer, kind):
    source = Path(consumer.__file__).read_text()
    if kind == "parent-context":
        before = 'require(same(captured["context_reference"], graph.request["parent_context"])\n            and {row["record"]["slot"]: row["root"] for row in rows} == graph.request["original_roots"],'
        after = "require(True,"
        target = "test_parent_snapshot_refusal_is_rechecked[parent-context]"
    elif kind == "prior-canary-registration":
        before = 'old = _registration_record(external, execution["registration"])'
        after = 'old = closed(external.json(execution["registration"]), REG_FIELDS, "prior canary registration")'
        target = "test_prior_canary_registration_is_revalidated[issued]"
    else:
        before = 'require(mapping["proof_verified"] is False and mapping["eligibility"] == "none"'
        after = 'require(True and mapping["eligibility"] == "none"'
        target = "test_evidence_partition_refusal[context-proof]"
    assert source.count(before) == 1
    mutated = tmp_path / "guard_removed.py"
    mutated.write_text(source.replace(before, after, 1))
    env = {**os.environ, "EXPOSURE_CITATIONS_TEST_SOURCE": str(mutated),
           "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    process = subprocess.run(
        [sys.executable, "-I", "-m", "pytest", "-q", str(Path(__file__)) + "::" + target,
         str(Path(__file__)) + "::test_complete_synthetic_registered_canary",
         str(Path(__file__)) + "::test_legacy_function_rejects_current_profile_without_runtime_import",
         "--basetemp=" + str(tmp_path / "child-fixtures"), "-p", "no:cacheprovider"],
        cwd=ROOT, env=env, capture_output=True, text=True, check=False)
    (tmp_path / "stdout.txt").write_text(process.stdout)
    (tmp_path / "stderr.txt").write_text(process.stderr)
    assert process.returncode == 1, (process.stdout, process.stderr)
    assert "DID NOT RAISE" in process.stdout
    assert "1 failed, 2 passed" in process.stdout, process.stdout


def test_genuine_interface_order_predecessor_contrast(tmp_path, consumer):
    """Reintroduce only the pre-fix audit order; no private source/native import."""
    source = Path(consumer.__file__).read_text()
    inside = "                with phase._activate(graph):\n                    phase._audit(graph)\n"
    before_return = "    return reg, config\n"
    assert source.count(inside) == source.count(before_return) == 1
    # Reproduce the original audit at the end of _registered_graph, retaining
    # subsequent independent registration fixes. This is an ordering mutant,
    # not a claim that all of the frozen predecessor bytes are executed.
    boundary = "            and set(graph.request[\"operands\"]) == {\"seal_pin\"}, \"One check_final request required\")\n"
    assert source.count(boundary) == 1
    predecessor = source.replace(inside, "                with phase._activate(graph):\n", 1)
    predecessor = predecessor.replace(boundary, boundary + "    phase._audit(graph)\n", 1)
    assert predecessor != source
    path = tmp_path / "predecessor_audit_order.py"
    path.write_text(predecessor)
    env = {**os.environ, "EXPOSURE_CITATIONS_TEST_SOURCE": str(path),
           "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    process = subprocess.run(
        [sys.executable, "-I", "-m", "pytest", "-q",
         str(Path(__file__)) + "::test_complete_synthetic_registered_canary",
         str(Path(__file__)) + "::test_external_reader_refuses[hash]",
         "--basetemp=" + str(tmp_path / "predecessor-fixtures"), "-p", "no:cacheprovider"],
        cwd=ROOT, env=env, capture_output=True, text=True, check=False)
    (tmp_path / "stdout.txt").write_text(process.stdout)
    (tmp_path / "stderr.txt").write_text(process.stderr)
    assert process.returncode == 1
    assert "Stage module path changed" in process.stdout
    assert "1 failed, 1 passed" in process.stdout


def test_inactive_and_active_registry_distinction(prepared):
    d = prepared
    oldpath = tuple(sys.path)
    with pytest.raises(ValueError, match="Stage module path changed"):
        d.phase._audit(d.graph)
    with d.phase._activate(d.graph):
        d.phase._audit(d.graph)
        assert tuple(sys.path) == d.graph.path
        d.phase.LIVE_REGISTRY.clear()
        with pytest.raises(ValueError, match="canonical module registry"):
            d.phase._audit(d.graph)
        d.phase.LIVE_REGISTRY.update(d.graph.modules)
    assert tuple(sys.path) == oldpath and d.phase.LIVE_REGISTRY == {}
    assert d.phase._ACTIVE is None


@pytest.mark.parametrize("change", ["schema", "issued", "issuer", "time", "grants",
                                    "source-review", "configuration-review", "historical-request"])
def test_prior_canary_registration_is_revalidated(prepared, change):
    d = prepared
    canary = run(d)
    old = deepcopy(d.reg)
    old.pop("configuration_review")
    if change == "schema":
        old["schema"] = "wrong-schema"
    elif change == "issued":
        old["issued"] = False
    elif change == "issuer":
        old["issuer"] = "not-root"
    elif change == "time":
        old["issued_at_utc"] = "2999-01-01T00:00:00+00:00"
    elif change == "grants":
        old["grants"] = {**old["grants"], "SAVE": 1}
    elif change == "source-review":
        old["source_review"] = put(d.directory / "old-bad-source-review.json", {
            "source_readiness": False, "implementation": old["implementation"], "sources": old["sources"]})
    elif change == "historical-request":
        request = deepcopy(d.request)
        request["context"] = relative("wrong-context.json")
        old["phase_request"] = put(d.directory / "old-wrong-request.json", request)
        canary["execution"]["phase_request"] = old["phase_request"]
    projection = deepcopy(old)
    if change == "configuration-review":
        projection["case_id"] = "case-9"
    old["configuration_review"] = put(d.directory / "old-reviewed-projection.json", {
        "schema": d.consumer.REGISTRATION + "/acceptance", "accepted": True,
        "registration_projection": projection})
    canary["execution"]["registration"] = put(d.directory / "changed-old-registration.json", old)
    d.graph = d.phase.StageGraph(d.request, d.graph.request_pin, d.stage)
    d.reg.update(mode="batch", case_id=None,
                 canary=put(d.directory / "changed-old-canary.json", canary))
    bind_registration(d, "batch-after-old-change")
    with pytest.raises(ValueError):
        run(d)
    assert d.phase._ACTIVE is None and d.phase.LIVE_REGISTRY == {}

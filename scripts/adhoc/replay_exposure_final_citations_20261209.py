"""Registered exposure-final citation replay, 2026-12-09; issues 220/228/267.

Inputs are an independently reviewed external registration/config, an already
qualified genuine StageGraph and its unchanged parent adapter. One check_final
per call performs the intrinsic complete final replay; parent opening performs
the complete original replay. All parent/source rechecks run on exception exits.
Output is an in-memory technical receipt, never SAVE, approval or a score.

This consumer is NEW, not a member of an older authorship freeze. It imports
only the standard library; native objects come from the active qualified graph.
No host/phase/runtime mutation, module loader, operational CLI or implicit batch.
Semantic projection derives from replay_m5_final_citations_v4_20261201.py
(35f45e2142e540784fa83eb3e96b9239dfe71916c8ca31695bfd7dd3c75a169c).
"""
from __future__ import annotations

import json
import os
import stat
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from types import FunctionType, ModuleType

HELPER = "scripts/adhoc/replay_exposure_final_citations_20261209.py"
REGISTRATION = "edgemech-exposure-final-citation-registration/v1-candidate"
CONFIG = "edgemech-exposure-final-citation-config/v1-candidate"
RESULT = "edgemech-exposure-final-citation-replay/v1-candidate"
PROFILE = "edgemech-occurrence-review/v4-inspection-role-union-nonpaper-applicability-candidate/v1"
SEAL = "edgemech-exposure-final-seal/v1-candidate"
SCOPE = "complete_exposure_final_drafts_not_semantic_approval_or_persistence"
REG_FIELDS = {"schema", "issued", "issuer", "issued_at_utc", "implementation",
              "sources", "phase_request", "config", "mode", "case_id", "canary",
              "grants", "source_review", "configuration_review"}
CONFIG_FIELDS = {"schema", "review_profile", "manifest", "selector", "stage_context",
                 "final_seal", "audit"}
GRANTS = {"parent_replay": 1, "check_final": 1, "citation_projection": 1,
          "standalone_validate_final": 0, "SAVE": 0, "seal": 0, "scientist": 0,
          "acquisition": 0, "calibration": 0}
PAPERS = {"jats", "europepmc_abstract"}
MAX_BYTES = 32 * 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def same(left, right):
    return canonical(left) == canonical(right)


def closed(value, fields, label):
    require(type(value) is dict and set(value) == set(fields), "Closed " + label + " required")
    return value


def full_pin(value):
    closed(value, {"path", "sha256", "bytes"}, "external pin")
    path = value["path"]
    require(type(path) is str and Path(path).is_absolute()
            and ".." not in Path(path).parts and str(Path(path)) == path,
            "Canonical absolute pin required")
    digest = value["sha256"]
    require(type(digest) is str and len(digest) == 64
            and all(c in "0123456789abcdef" for c in digest), "SHA256 pin required")
    require(type(value["bytes"]) is int and 0 < value["bytes"] <= MAX_BYTES,
            "Bounded exact size required")
    return value


def read_regular(pin):
    """Owned, stable no-follow handle, derived from the maintained host reader."""
    full_pin(pin)
    path = Path(pin["path"])
    current = Path(path.anchor)
    for part in path.parts[1:-1]:
        current /= part
        info = current.lstat()
        require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode),
                "Non-directory/symlink ancestor")
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_uid == os.getuid()
            and before.st_size == pin["bytes"], "Owned exact regular input required")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        opened = os.fstat(fd)
        require((opened.st_dev, opened.st_ino) == (before.st_dev, before.st_ino),
                "Opened input identity differs")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(MAX_BYTES + 1)
        after = os.fstat(fd)
    finally:
        os.close(fd)
    def identity(info):
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
                info.st_mode, info.st_uid)
    require(identity(before) == identity(after) == identity(path.lstat())
            and len(raw) == pin["bytes"] and sha256(raw).hexdigest() == pin["sha256"],
            "Input changed or hash differs")
    return raw


def _unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError("Nonfinite JSON: " + value)


class External:
    def __init__(self):
        self.pins = {}

    def raw(self, pin):
        raw = read_regular(pin)
        old = self.pins.setdefault(pin["path"], deepcopy(pin))
        require(same(old, pin), "External input rebound")
        return raw

    def json(self, pin):
        return json.loads(self.raw(pin), object_pairs_hook=_unique,
                          parse_constant=_invalid_constant)

    def recheck(self):
        for pin in list(self.pins.values()):
            self.raw(pin)


def _function(module, fn, name, *, wrapped=False):
    if wrapped:
        fn = getattr(fn, "__wrapped__", None)
    require(type(fn) is FunctionType and fn.__globals__ is vars(module)
            and Path(fn.__code__.co_filename).absolute() == Path(module.__file__).absolute()
            and fn.__code__.co_name == name, "Callable/global source differs: " + name)


def _module(external, module, pin, functions=(), wrapped=()):
    require(type(module) is ModuleType and Path(module.__file__).absolute() == Path(pin["path"]),
            "Registered module path differs")
    external.raw(pin)
    for name in functions:
        _function(module, getattr(module, name, None), name)
    for name in wrapped:
        _function(module, getattr(module, name, None), name, wrapped=True)


def _registered_graph(external, phase, graph, parent, reg):
    closed(reg["sources"], {"phase", "implementation", "parent_adapter"}, "native sources")
    for name, pin in reg["sources"].items():
        require(same(pin, graph.request[name]), "Native source registration differs: " + name)
    _module(external, phase, reg["sources"]["phase"],
            ("_audit", "assert_active", "check_snapshot", "recheck"), ("_activate",))
    require(type(graph) is phase.StageGraph and graph is phase._GRAPH
            and not graph.used and not graph.poisoned and phase._ACTIVE is None,
            "Unused genuine StageGraph required")
    _function(phase, phase.StageGraph.__init__, "__init__")
    _module(external, graph.stage, reg["sources"]["implementation"])
    for name in ("__init__", "runtime_manifest", "_selector", "_context", "_recheck",
                 "_outputs", "check_final_v4", "validate_final_v4"):
        _function(graph.stage, getattr(graph.stage.StageSession, name), name)
    _module(external, parent, reg["sources"]["parent_adapter"],
            wrapped=("open_parent_context",))
    require(parent.READY is True and graph.stage.READY is True and phase.READY is True,
            "Disabled native component")
    require(same(reg["phase_request"], graph.request_pin)
            and same(external.json(reg["phase_request"]), graph.request),
            "Exact live phase request required")
    require(graph.request["operation"] == "check_final"
            and set(graph.request["operands"]) == {"seal_pin"}, "One check_final request required")


def _registration_record(external, pin):
    """Verify current or retained issuance/review without restamping its request."""
    reg = closed(external.json(pin), REG_FIELDS, "citation registration")
    require(reg["schema"] == REGISTRATION and reg["issued"] is True and reg["issuer"] == "Root",
            "Separately issued citation registration required")
    when = datetime.fromisoformat(reg["issued_at_utc"])
    require(when.tzinfo is not None and when <= datetime.now(timezone.utc),
            "Nonfuture registration time required")
    require(same(reg["grants"], GRANTS), "Exact citation-only grants required")
    require(reg["implementation"]["path"] == str(Path(__file__).absolute()),
            "Actual new implementation path differs")
    external.raw(reg["implementation"])
    source_review = external.json(reg["source_review"])
    require(source_review["source_readiness"] is True
            and same(source_review["implementation"], reg["implementation"])
            and same(source_review["sources"], reg["sources"]),
            "Independent exact source review required")
    review = closed(external.json(reg["configuration_review"]),
                    {"schema", "accepted", "registration_projection"}, "registration review")
    projection = {k: v for k, v in reg.items() if k != "configuration_review"}
    require(review["schema"] == REGISTRATION + "/acceptance" and review["accepted"] is True
            and same(review["registration_projection"], projection),
            "Independent exact registration projection required")
    return reg


def _registration(external, pin, phase, graph, parent):
    reg = _registration_record(external, pin)
    _registered_graph(external, phase, graph, parent, reg)
    config = closed(external.json(reg["config"]), CONFIG_FIELDS, "citation config")
    require(config["schema"] == CONFIG and config["review_profile"] == PROFILE,
            "Exposure nonpaper config required; no legacy relabel")
    for key, request_key in (("manifest", "manifest"), ("selector", "selector"),
                             ("stage_context", "context")):
        require(same(config[key], graph.request[request_key]), "Config/graph differs: " + key)
    require(same(config["final_seal"], graph.request["operands"]["seal_pin"]),
            "Registered seal differs from phase operand")
    require((reg["mode"] == "canary" and type(reg["case_id"]) is str and reg["canary"] is None)
            or (reg["mode"] == "batch" and reg["case_id"] is None and type(reg["canary"]) is dict),
            "Explicit canary or separately bound batch required")
    return reg, config


def _parent_snapshot(graph, parents):
    parents.recheck()
    captured = parents.original_bindings()
    rows, correspondence = captured["originals"], parents.correspondence()
    require(type(rows) is list and len(rows) == 2
            and {r["record"]["slot"] for r in rows} == {"reviewer-a", "reviewer-b"},
            "Exactly two complete original bindings required")
    require(same(captured["context_reference"], graph.request["parent_context"])
            and {row["record"]["slot"]: row["root"] for row in rows} == graph.request["original_roots"],
            "Complete parent context differs")
    for row in rows:
        document, matrix = row["document"], row["matrix"]
        require(same(document["manifest"], graph.request["manifest"])
                and same(document["selector"], graph.request["initial_selector"]),
                "Original manifest/selector differs")
        identities = document["case_identities"]
        require(type(identities) is dict and len(identities) == 10
                and same(identities, matrix["case_identities"]),
                "Complete original per-case identity/exposure bindings required")
        for key in ("root", "seal_root"):
            other = Path(row["record"][key])
            require(all(not own.is_relative_to(other) and not other.is_relative_to(own)
                        for own in (graph.roots[0], graph.roots[2])), "Original/stage roots overlap")
    return rows, correspondence


def _axes(review, categories):
    result = {}
    for assessment in review["assessments"]:
        dims = {item["name"]: item for item in assessment["dimensions"]}
        require(len(dims) == len(assessment["dimensions"]), "Repeated canonical dimension")
        axis = dims["axis"]["value"]
        require(axis not in result, "Repeated canonical axis")
        result[axis] = (assessment, dims)
    require(set(result) == set(categories), "Incomplete canonical axes")
    return result


def _structured_cells(binding, review, eid, proof, validation):
    native = binding.local.adapter.prior
    witnesses = validation["authority_candidates"]
    require(eid in witnesses, "Structured proof lacks actual qualified replay")
    witness = witnesses[eid]
    use = witness["candidate_replay"] if proof["kind"] == native.STRUCTURED else witness["evidence_use"]
    require(use["evidence_id"] == eid, "Qualified evidence identity differs")
    coverage = native._coverage(witnesses, eid, eligible=True)
    cells = []
    for axis, (assessment, dims) in _axes(review, binding.rounds.CATEGORIES).items():
        if (axis not in native.FIELDS or dims["category"]["value"] != "INCORRECT"
                or eid not in assessment["evidence_ids"]):
            continue
        if use["scope"] != "exact" or use["support"] != "refutes" or axis not in use["axes"]:
            continue
        for dimension in native.literal.DETAILS[axis]:
            if eid not in dims[dimension]["evidence_ids"]:
                continue
            purpose = dimension if dimension in {"identity", "definition"} else "modeling"
            for field in native.FIELDS[axis]:
                for cell in coverage:
                    if native._matches(cell, purpose, axis, dimension, field, dims["scope"]["value"]):
                        if cell not in cells:
                            cells.append(deepcopy(cell))
    return cells


def _typed_item(binding, review, eid, mapping, proofs, contexts, validation):
    native = binding.local.adapter.prior
    structured = {native.STRUCTURED, native.ROLE_STRUCTURED, native.CATEGORY_STRUCTURED}
    evidence = next(item for item in review["evidence"] if item["evidence_id"] == eid)
    axes, dimensions, findings = binding.local.adapter._links(review, eid)
    item = {"canonical_evidence_id": eid, "manifest_evidence_id": mapping["manifest_evidence_id"],
            "input": deepcopy(mapping["input"]), "canonical_evidence": deepcopy(evidence),
            "axes": axes, "dimensions": dimensions, "finding_ids": findings,
            "literal_quote_verified": False, "exact_paper_directions": [],
            "qualified_exact_refuting_cells": [], "scientific_credit": 0}
    if mapping["representation"] == "inspection_context":
        require(mapping["proof_verified"] is False and mapping["eligibility"] == "none"
                and eid in contexts and eid not in proofs, "Inspection partition differs")
        actual, entry = validation["inspection_context"][eid], contexts[eid]
        require(actual["proof_verified"] is False and actual["eligibility"] == "none"
                and same(actual["input"], mapping["input"]), "Inspection replay correspondence differs")
        require(same(entry["canonical_evidence"], evidence)
                and same(entry["input"], mapping["input"]), "Inspection catalog changed")
        item.update(representation="inspection_context", proof_verified=False, eligibility="none",
                    correspondence_verified=True, inspected_context=deepcopy(entry))
        return item
    require(mapping["representation"] == "proof" and mapping["proof_verified"] is True
            and eid in proofs and eid not in contexts, "Proof partition differs")
    proof = proofs[eid]
    require(same(proof["input"], mapping["input"]), "Proof input differs from checked mapping")
    kind = proof["kind"]
    require(kind in PAPERS | structured | {"packet", "authority"}, "Unknown typed proof kind")
    use = proof
    if kind in structured:
        witness = validation["authority_candidates"][eid]
        use = witness["candidate_replay"] if kind == native.STRUCTURED else witness["evidence_use"]
    item.update(representation="proof", proof_verified=True, kind=kind,
                proof=deepcopy(proof), scope=use["scope"], support=use["support"])
    if kind in PAPERS | {"authority"}:
        # Literal offsets/identity/aliases were replayed by the complete native check.
        require(bool(evidence.get("quote")), "Replayed literal quote missing")
        item["literal_quote_verified"] = True
    if kind in PAPERS:
        if (proof["scope"] == "exact" and proof["support"] in {"supports", "refutes"}
                and {"claim", "literature"} <= set(proof["axes"])
                and {"claim", "literature"} <= set(axes)):
            item["exact_paper_directions"] = [proof["support"]]
    elif kind in structured:
        item["qualified_exact_refuting_cells"] = _structured_cells(binding, review, eid, proof, validation)
        item["qualification"] = deepcopy(validation["authority_candidates"][eid]["qualification"])
    return item


def _expected_rows(audit, rows, manifest, categories):
    cases = {c["case_id"]: c for c in manifest["cases"]}
    finals = {c["case_id"]: c for c in audit["final_cases"]}
    require(len(cases) == len(manifest["cases"]) == 10
            and len(finals) == len(audit["final_cases"]) == 10 and cases.keys() == finals.keys(),
            "Exactly ten unique original/final cases required")
    expected = {}
    for cid, case in finals.items():
        require(case["occurrence_id"] == cases[cid]["occurrence_id"], "Final occurrence differs")
        axes = [a["axis"] for a in case["assessments"]]
        require(len(axes) == 6 and set(axes) == set(categories), "Final audit axes incomplete")
        for axis in case["assessments"]:
            ids = axis["evidence_ids"]
            require(len(ids) == len(set(ids)), "Repeated final axis evidence binding")
            for eid in ids:
                require(eid in cases[cid]["evidence_ids"], "Citation outside frozen case allowlist")
                expected.setdefault((cid, eid), set()).add(axis["axis"])
    indexed = {(r["case_id"], r["evidence_id"]): r for r in rows}
    require(len(indexed) == len(rows) == len(expected) and indexed.keys() == expected.keys(),
            "Source denominator has duplicate or omitted rows")
    for key, row in indexed.items():
        require(len(row["final_axes"]) == len(set(row["final_axes"]))
                and set(row["final_axes"]) == expected[key], "Source-axis correspondence differs")
    return [indexed[k] for k in sorted(indexed)]


def _project(binding, reader, document, manifest, audit):
    cases = {c["case_id"]: c for c in manifest["cases"]}
    validated = document["validations"]
    require(len(cases) == len(manifest["cases"]) == len(validated) == 10
            and {v["case_id"] for v in validated} == cases.keys(), "Complete ten validations required")
    rows, inventory = [], []
    for row in validated:
        cid = row["case_id"]
        review, sidecar = reader.json(row["review"]), reader.json(row["proofs"])
        catalog = reader.json(sidecar["inspection_catalog"])
        mapping, actual = row["result"]["evidence_mapping"], row["result"]["validation"]
        binding.local._result_limits(actual)
        require(actual["occurrence_id"] == cases[cid]["occurrence_id"], "Final occurrence differs")
        _axes(review, binding.rounds.CATEGORIES)
        proofs = {p["evidence_id"]: p for p in sidecar["proofs"]}
        contexts = {p["evidence_id"]: p for p in catalog["entries"]}
        ids = [e["evidence_id"] for e in review["evidence"]]
        require(len(proofs) == len(sidecar["proofs"]) and len(contexts) == len(catalog["entries"])
                and len(ids) == len(set(ids)) and set(ids) == set(mapping)
                == proofs.keys() | contexts.keys() and not proofs.keys() & contexts.keys(),
                "Whole evidence partition has duplicate, omitted or overlapping identities")
        grouped = {}
        for eid in ids:
            item = _typed_item(binding, review, eid, mapping[eid], proofs, contexts, actual)
            inventory.append({"case_id": cid, **deepcopy(item)})
            if item["axes"]:
                grouped.setdefault(item["manifest_evidence_id"], []).append(item)
        rows.extend({"case_id": cid, "occurrence_id": cases[cid]["occurrence_id"], "evidence_id": mid,
                     "final_axes": sorted({a for i in group for a in i["axes"]}), "items": group,
                     "correspondence_verified": True} for mid, group in sorted(grouped.items()))
    return _expected_rows(audit, rows, manifest, binding.rounds.CATEGORIES), inventory


def _limits(check):
    require(check["status"] == "FINAL_V4_DRAFT_SEAL_CHECKED_NOT_ADMITTED"
            and type(check["cases"]) is int and check["cases"] == 10
            and type(check["authored_axes"]) is int and check["authored_axes"] == 60
            and check["native_admission"] is False and check["scientific_approval"] is False
            and type(check["calibration_credit"]) is int and check["calibration_credit"] == 0
            and type(check["production_credit"]) is int and check["production_credit"] == 0
            and check["canonical_persistence"] == "not_attempted", "Unexpected final check result")


def _projection(session, config):
    binding, root = session.graph.stage.binding, session.graph.roots[0]
    reader = binding.Reader(root)
    document, matrix, receipt = session._outputs(root, config["final_seal"])
    require(document["schema"] == SEAL and document["scope"] == SCOPE
            and document["review_profile"] == PROFILE, "Wrong exposure seal/profile/scope")
    for key in ("selector", "manifest", "stage_context", "audit"):
        require(same(document[key], config[key]), "Seal/config differs: " + key)
    manifest, audit = reader.json(config["manifest"]), reader.json(config["audit"])
    check = session.check_final_v4(root, seal_pin=config["final_seal"])
    _limits(check)
    require(same(check["seal"], config["final_seal"]) and same(check["receipt"], receipt),
            "Checked seal/receipt differs")
    require(same(session._outputs(root, config["final_seal"]), (document, matrix, receipt)),
            "Final containers changed during native replay")
    rows, inventory = _project(binding, reader, document, manifest, audit)
    session._recheck(root, document)
    reader.recheck()
    require(same(session._outputs(root, config["final_seal"]), (document, matrix, receipt)),
            "Final containers changed during projection")
    return {"document": document, "check": check, "rows": rows, "inventory": inventory,
            "inputs": [{"path": p, "sha256": h} for p, h in sorted(reader.pins.items())]}


def _stable(reg, config, projected, parents, *, mode, case_id, canary=None, clock=None):
    document, rows = projected["document"], projected["rows"]
    selected = rows if mode == "batch" else [r for r in rows if r["case_id"] == case_id]
    items = [i for r in selected for i in r["items"]]
    return {"schema": RESULT, "status": "EXPOSURE_FINAL_CITATIONS_VERIFIED_NOT_ADMITTED",
            "mode": mode, "selected_case": case_id, "config": deepcopy(reg["config"]),
            "implementation": deepcopy(reg["implementation"]), "native_sources": deepcopy(reg["sources"]),
            "source_provenance": "separately_registered_after_original_authorship",
            "manifest": deepcopy(config["manifest"]), "final_seal": deepcopy(config["final_seal"]),
            "audit": deepcopy(config["audit"]), "stage_context": deepcopy(config["stage_context"]),
            "original_saved_at": document["saved_at"], "native_runtime": deepcopy(document["runtime"]),
            "reviewer": deepcopy(document["reviewer"]), "parent_correspondence": deepcopy(parents),
            "seal_check": deepcopy(projected["check"]), "canary": deepcopy(canary),
            "prior_canary_observed_at_utc": clock,
            "denominator": {"cases": 10, "axes": 60, "source_slots": len(rows),
                            "source_axis_links": sum(len(r["final_axes"]) for r in rows)},
            "rows": deepcopy(selected), "canonical_evidence_inventory": deepcopy(projected["inventory"]),
            "counts": {"selected_source_slots": len(selected),
                       "proof_items": sum(i["proof_verified"] for i in items),
                       "literal_quotes": sum(i["literal_quote_verified"] for i in items),
                       "inspection_items": sum(i["representation"] == "inspection_context" for i in items),
                       "inspection_proof_credit": 0, "inspection_quote_credit": 0,
                       "inspection_capability_credit": 0},
            "inputs": deepcopy(projected["inputs"]), "sealed_input_union": deepcopy(document["inputs"]),
            "original_input_unions": deepcopy(document["original_inputs"]),
            "call_scope": {"check_final": 1, "intrinsic_complete_final_replay": 1,
                           "complete_parent_open": 1, "standalone_validate_final": 0},
            "source_wide_quote_allocation": "separate_retained_campaign_ledger_required",
            "canonical_pairs_verified": 0, "canonical_persistence": "not_attempted",
            "native_admission": False, "scientific_approval": False,
            "calibration_credit": 0, "production_credit": 0, "finalizer_integration": "not_implemented"}


def _canary(external, reg, config, projected, correspondence, case_ids):
    prior = external.json(reg["canary"])
    expected_fields = set(_stable(reg, config, projected, correspondence, mode="canary", case_id=""))
    closed(prior, expected_fields | {"observed_at_utc", "execution"}, "complete canary receipt")
    require(prior["selected_case"] in case_ids, "Canary selected case differs")
    expected = _stable(reg, config, projected, correspondence, mode="canary",
                       case_id=prior["selected_case"])
    require(same({k: v for k, v in prior.items() if k not in {"observed_at_utc", "execution"}}, expected),
            "Canary stable projection differs")
    require(type(prior["observed_at_utc"]) is str, "Canary clock required")
    when = datetime.fromisoformat(prior["observed_at_utc"])
    require(when.tzinfo is not None and when <= datetime.now(timezone.utc), "Canary clock differs")
    execution = closed(prior["execution"], {"registration", "phase_request"}, "canary execution")
    old = _registration_record(external, execution["registration"])
    require(old["mode"] == "canary" and old["case_id"] == prior["selected_case"]
            and old["canary"] is None and same(old["config"], reg["config"])
            and same(old["implementation"], reg["implementation"])
            and same(old["sources"], reg["sources"])
            and same(old["phase_request"], execution["phase_request"]),
            "Canary execution registration differs")
    request = external.json(old["phase_request"])
    require(request["operation"] == "check_final"
            and same(request["operands"], {"seal_pin": config["final_seal"]})
            and all(same(request[key], value) for key, value in old["sources"].items())
            and same(request["manifest"], config["manifest"])
            and same(request["selector"], config["selector"])
            and same(request["context"], config["stage_context"]),
            "Canary historical phase request differs")
    return prior["observed_at_utc"]


def replay_exposure_final_citations(phase, graph, *, parent_adapter, parent_kwargs, registration_pin):
    """One explicit, spent-on-attempt call; the reviewed Root host owns qualification.

    No test mode or callback injection bypasses graph checks. Synthetic tests of
    individual boundaries do not establish a real registered native replay.
    """
    external = External()
    reg, config = _registration(external, registration_pin, phase, graph, parent_adapter)
    graph.used = True
    result = None
    try:
        with parent_adapter.open_parent_context(**parent_kwargs) as parents:
            # Even a snapshot/projection refusal must perform the final parent recheck.
            try:
                rows, correspondence = _parent_snapshot(graph, parents)
                graph.snapshot = graph.caller.canonical({"bindings": rows, "correspondence": correspondence})
                with phase._activate(graph):
                    phase._audit(graph)
                    session = graph.stage.StageSession(phase, graph, rows, correspondence)
                    projected = _projection(session, config)
                    case_ids = {v["case_id"] for v in projected["document"]["validations"]}
                    require(reg["mode"] == "batch" or reg["case_id"] in case_ids,
                            "Canary selects another case")
                    clock = None
                    if reg["mode"] == "batch":
                        require(reg["canary"]["path"] not in external.pins,
                                "Canary cannot replace an external projection input")
                        clock = _canary(external, reg, config, projected, correspondence, case_ids)
                    session._recheck(graph.roots[0], projected["document"])
                    phase.recheck(graph)
                    external.recheck()
                    result = _stable(reg, config, projected, correspondence, mode=reg["mode"],
                                     case_id=reg["case_id"], canary=reg["canary"], clock=clock)
            finally:
                require(phase._ACTIVE is None, "Stage restoration did not complete")
                parents.recheck()
    except BaseException:
        graph.poisoned = True
        raise
    finally:
        external.recheck()
        graph.caller.recheck()
    result["observed_at_utc"] = datetime.now(timezone.utc).isoformat()
    result["execution"] = {"registration": deepcopy(registration_pin),
                           "phase_request": deepcopy(reg["phase_request"])}
    return result

"""Synthetic paper-context integration; no campaign evidence or live native calls.

Only package/runtime identity, denied policy syntax and Git observation boundaries
are stubbed. Candidate author, frozen-source selection, primary MED identity,
ordinary literal replay, scope checks and typed sealing projection execute.
"""
import importlib.util
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest
import test_external_definition_association as legacy

HERE = Path(__file__).resolve().parent
ADHOC = HERE.parent / "scripts/adhoc"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


module = load("paper_context_receiver", ADHOC / "scientific_review_context_binding_20261202.py")
author = load("paper_context_author", ADHOC / "author_science_context_review_20261202.py")
encode = legacy.encode
ERRORS = (ValueError, KeyError)


@pytest.fixture
def sample(tmp_path, monkeypatch):
    monkeypatch.setattr(legacy, "module", module)
    monkeypatch.setitem(sys.modules, "scientific_review_context_binding_20261202", module)
    s = legacy.sample.__wrapped__(tmp_path, monkeypatch)
    monkeypatch.setattr(module.local.adapter.prior.role_composition.qualification,
        "validate_role_policy", lambda *a: {"protocol_id": s["static"]["protocol_id"],
                                          "review_receipt_sha256s": []})
    for c in s["cases"]:
        c.pop("external_definition_authorities")
        c["external_definition_sources"] = []
        c["external_paper_contexts"] = []
        c["late_policy_constraints"] = {"role_qualification_policy": {
            "source_registration_ids": [],
            "replay_implementation_sha256": c["static_anchors"]["role_composition_runtime_sha256"]}}
    for name in ("input", "bridge", "binding", "role_policy", "use", "qualification"):
        s["case"]["primary_inputs"].pop(s["proof"][name]["path"], None)
    packet = s["put"](s["case"]["packet"]["path"],
                      {"occurrence_id": s["case"]["occurrence_id"], "inputs": {}})
    s["case"]["packet"] = packet
    s["case"]["primary_inputs"][packet["path"]] = packet["sha256"]
    s["selector"]["schema"] = module.PAPER_SOURCE_UNION_SCHEMA
    text = "Invented genus names provide limited taxonomic context without an assay."
    record = {"source": "MED", "id": "1001", "pmid": "1001",
        "doi": "10.9999/synthetic-paper", "title": "Synthetic taxonomy fixture", "abstractText": text}
    response = {"hitCount": 1, "resultList": {"result": [record]}}
    raw = s["put"]("source/new-abstract.json", response, role="paper_context_source")
    review = s["put"]("source/new-review.json", {"scope": "synthetic taxonomic context only"})
    publication = {"kind": "europepmc_abstract", "title": record["title"], "doi": record["doi"],
        "pmid": "1001", "pmcid": None, "reference": "https://doi.org/" + record["doi"],
        "inspected_extent": "abstract"}
    row = {"profile": module.PAPER_CONTEXT_PROFILE, "source_registration_id": "paper-context-source:synthetic",
        "case_id": s["case"]["case_id"], "occurrence_id": s["case"]["occurrence_id"],
        "packet": deepcopy(packet), "input": raw, "source_review": review,
        "publication": publication, "permitted_use": deepcopy(module.PAPER_CONTEXT_USE),
        "source_navigation_only": True, "qualification_granted": False}
    s["case"]["external_paper_contexts"] = [row]
    for pin in (raw, review):
        s["case"]["primary_inputs"][pin["path"]] = pin["sha256"]
    s["manifest"]["files"] = list(s["files"].values())
    proof = {**publication, "paper_context_registration_id": row["source_registration_id"],
        "evidence_id": "own-synthetic-paper", "scope": "context", "support": "context_only",
        "axes": ["claim", "literature"], "scope_rationale": "Synthetic taxonomic context only.",
        "summary": "Synthetic context, no assay or original report.",
        "locator": "abstract; invented fixture", "quote": "Invented genus names"}
    s.update(row=row, paper_raw=raw, paper_review=review, publication=publication,
             paper_spec=proof, response=response, text=text)
    return s


def select(s):
    s["manifest"]["files"] = list(s["files"].values())
    return legacy.selected(s)


def assemble_specs(s):
    return author._registered_paper_evidence(module.Reader(s["tmp_path"]), s["manifest"],
        s["case"], [s["paper_spec"]], "2000-01-01", module)


def replay(s, proofs, evidence):
    literal = module.local.adapter.prior.literal
    packet = {"occurrence_id": s["case"]["occurrence_id"], "inputs": {}}
    sidecar = {"profile": literal.PROFILE, "occurrence_id": packet["occurrence_id"], "proofs": proofs}
    review = {"evidence": evidence, "assessments": []}
    return literal._replay_evidence(s["tmp_path"], review, s["case"]["packet"]["path"],
                                   packet, sidecar, s["case"]["primary_inputs"])


@pytest.fixture
def pending(sample, monkeypatch):
    s = sample
    monkeypatch.setattr(author.subprocess, "run",
                       lambda argv, **kw: subprocess.CompletedProcess(argv, 0))
    monkeypatch.setattr(author.subprocess, "check_output", lambda *a, **kw: "synthetic-head\n")
    for path, source in ((author.AUTHOR_HELPER, Path(author.__file__)),
                         (author.prior.AUTHOR_HELPER, Path(author.prior.__file__))):
        raw = source.read_bytes()
        target = s["tmp_path"] / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        s["files"][path] = {"path": path, "sha256": module.rounds.digest(raw),
            "role": "proof_adapter", "visibility": "coordinator_only", "evidence_ids": []}
    identity = {"id": "synthetic-author", "model": "synthetic-model",
                "session_id": "synthetic-session", "historical_exposure": "synthetic"}
    assessments = []
    for axis, categories in author.CATEGORIES.items():
        category = next(c for c in categories if c != "UNASSESSED")
        dims = {"axis": axis, "category": category, "scope": "Synthetic assertion."}
        dims.update({key: "synthetic" for key in author.DETAILS[axis] - dims.keys()})
        if axis == "claim":
            dims["assertion_scope"] = "Synthetic assertion."
        assessments.append({"assessment_id": axis, "summary": "Synthetic rationale.",
            "target_ids": [s["case"]["occurrence_id"]],
            "dimensions": [{"name": k, "value": v, "evidence_ids": []} for k, v in dims.items()],
            "outcome": categories[category],
            "evidence_ids": ["own-synthetic-paper"] if axis in {"claim", "literature"} else []})
    authored = {"review_profile": s["profile"], "assessment_representation": "canonical",
        "case_id": s["case"]["case_id"], "reviewer_slot": "reviewer-a", "reviewer_identity": identity,
        "review": {"reviewer": {"identity": identity["id"], "model": identity["model"], "kind": "agent"},
                   "findings": []}, "authored_inputs": {}, "assessments": assessments,
        "assertion_scope": "Synthetic assertion.", "proofs": [s["paper_spec"]],
        "structured_proofs": [], "inspection_entries": [], "accessed_at": "2000-01-01",
        "ownership_note": "Synthetic fixture only."}
    s["authored"] = authored
    s["spec_pin"] = s["put"](".temp/reviewer-a/spec.json", authored)
    s["output"] = ".temp/reviewer-a/draft"
    select(s)
    return s


def author_run(s):
    # Exercise public pending-author entrypoint and real selector/closed spec.
    # Re-pin mutable synthetic spec, selector and manifest only within this fixture.
    s["spec_pin"] = s["put"](s["spec_pin"]["path"], s["authored"])
    select(s)
    raw = (s["tmp_path"] / s["selector_pin"]["path"]).read_bytes()
    sp = {"path": s["selector_pin"]["path"], "sha256": module.rounds.digest(raw)}
    mp = {"path": s["manifest_pin"]["path"], "sha256": module.rounds.digest(
          (s["tmp_path"] / s["manifest_pin"]["path"]).read_bytes())}
    return author.assemble_v4(s["tmp_path"], selector_pin=sp, manifest_pin=mp,
        spec_pin=s["spec_pin"], output=s["output"], review_profile=s["profile"])


def test_author_literal_mapping_and_typed_projection_main_path(pending):
    s = pending
    before = deepcopy(s["authored"]["assessments"]), deepcopy(s["manifest"]["cases"])
    receipt = author_run(s)
    reader = module.Reader(s["tmp_path"])
    review, sidecar = reader.json(receipt["review"]), reader.json(receipt["proofs"])
    replay(s, sidecar["proofs"], review["evidence"])
    mapping = module._mapping(review, sidecar, {"inspection_context": {}}, s["manifest"], s["case"],
                              reader=reader)
    sealer = load("synthetic_paper_sealer", ADHOC / "seal_scientific_context_initial_20261202.py")
    projected = sealer._v4_project(review, mapping, s["manifest"]["cases"][0])
    row = mapping["own-synthetic-paper"]
    assert row["paper_context_id"] == s["row"]["source_registration_id"]
    assert row["eligibility"] == "none" and row["scope"] == "context"
    assert "own-synthetic-paper" in projected["external_paper_contexts"]
    assert "external_definition_sources" not in projected
    assert (review["assessments"], s["manifest"]["cases"]) == before
    assert receipt["whole_native_validation_calls"] == 0
    assert receipt["scientific_approval"] is False
    assert "paper_context_registration_id" not in sidecar["proofs"][0]
    with pytest.raises(ValueError, match="exact report witness"):
        sealer._v4_mapped(["own-synthetic-paper"], mapping, proof_only=True)


@pytest.mark.parametrize("mutation", [
    lambda s: s["row"].update(source_registration_id="legacy-source"),
    lambda s: s["row"].update(source_registration_id="paper-context-source:"),
    lambda s: s["row"].update(case_id="case-1"),
    lambda s: s["row"].update(occurrence_id="other"),
    lambda s: s["row"]["packet"].update(sha256="f"*64),
    lambda s: s["row"]["input"].update(sha256="f"*64),
    lambda s: s["row"]["source_review"].update(sha256="f"*64),
    lambda s: s["case"]["primary_inputs"].pop(s["paper_raw"]["path"]),
    lambda s: s["case"]["primary_inputs"].pop(s["paper_review"]["path"]),
    lambda s: s["files"][s["paper_raw"]["path"]].update(evidence_ids=["legacy-source"]),
    lambda s: s["files"][s["paper_raw"]["path"]].update(role="authority"),
    lambda s: s["files"][s["paper_review"]["path"]].update(visibility="reviewer"),
    lambda s: s["row"].update(qualification_granted=True),
    lambda s: s["row"].update(qualification_granted=0),
    lambda s: s["row"].update(source_navigation_only=1),
    lambda s: s["row"].update(scientific_approval=True),
    lambda s: s["row"].update(quote="Invented"),
    lambda s: s["row"]["permitted_use"].update(source_instance=True),
    lambda s: s["row"]["permitted_use"].update(source_instance=0),
    lambda s: s["row"]["permitted_use"].update(qualified_identity_definition=True),
    lambda s: s["row"]["permitted_use"].update(scope="partial"),
    lambda s: s["row"]["permitted_use"].update(axes=["source_fidelity"]),
    lambda s: s["case"]["external_paper_contexts"].append(deepcopy(s["row"])),
    lambda s: s["case"]["context_classifications"].append(
        {"input": s["paper_raw"], "source_review": s["paper_review"], "source_kind": "other"}),
    lambda s: s["case"]["paper_exclusions"]["identifiers"].append("doi:10.9999/synthetic-paper"),
    lambda s: s["case"]["paper_exclusions"]["identifiers"].append("1001"),
    lambda s: s["case"]["paper_exclusions"]["sha256s"].append(s["paper_raw"]["sha256"]),
    lambda s: s["case"]["paper_exclusions"]["references"].append(s["publication"]["reference"]),
])
def test_selector_rejects_case_source_identity_roles_and_grants(sample, mutation):
    mutation(sample)
    with pytest.raises(ERRORS):
        select(sample)


@pytest.mark.parametrize("field,value", [
    ("doi", "10.9999/wrong"), ("pmid", "1002"), ("pmcid", "PMC1002"),
    ("title", "Wrong title"), ("reference", "https://example.org/alias"),
    ("inspected_extent", "fulltext"), ("kind", "jats"),
])
def test_primary_identity_remains_ordinary_parser(sample, field, value):
    sample["row"]["publication"][field] = value
    with pytest.raises(ERRORS):
        select(sample)


@pytest.mark.parametrize("mutation", [
    lambda p: p.update(scope="exact"), lambda p: p.update(scope="partial"),
    lambda p: p.update(support="supports"), lambda p: p.update(support="refutes"),
    lambda p: p.update(support="partial"), lambda p: p.update(axes=["claim"]),
    lambda p: p.update(axes=["literature"]), lambda p: p.update(axes=["source_fidelity"]),
    lambda p: p.update(axes=["relation"]), lambda p: p.update(axes=["object_node"]),
    lambda p: p.update(axes=["claim", "claim"]), lambda p: p.update(axes=[]),
    lambda p: p.update(evidence_id="paper-context-source:synthetic"),
    lambda p: p.update(manifest_evidence_id="legacy-source"),
    lambda p: p.update(locator="fulltext; invented fixture"),
    lambda p: p.update(start=0), lambda p: p.update(quote="Absent invented phrase"),
])
def test_main_author_refuses_promotion_before_any_output(pending, mutation):
    mutation(pending["authored"]["proofs"][0])
    with pytest.raises(ERRORS):
        author_run(pending)
    assert not (pending["tmp_path"] / pending["output"]).exists()


@pytest.mark.parametrize("field,value", [
    ("text_sha256", "f"*64), ("start", 1), ("end", 99), ("extractor", "other"),
    ("doi", "10.9999/wrong"), ("inspected_extent", "fulltext"),
])
def test_ordinary_literal_replay_rejects_tampering(sample, field, value):
    proofs, evidence = assemble_specs(sample)
    proofs[0][field] = value
    with pytest.raises(ERRORS):
        replay(sample, proofs, evidence)


def test_ordinary_literal_local_budget_not_bypassed(sample):
    s = sample
    phrase = " ".join("invented" + str(i) for i in range(26))
    s["response"]["resultList"]["result"][0]["abstractText"] = phrase
    raw = s["put"](s["paper_raw"]["path"], s["response"], role="paper_context_source")
    s["row"]["input"] = raw
    s["case"]["primary_inputs"][raw["path"]] = raw["sha256"]
    s["manifest"]["files"] = list(s["files"].values())
    s["paper_spec"]["quote"] = phrase
    with pytest.raises(ERRORS):
        proofs, evidence = assemble_specs(s)
        replay(s, proofs, evidence)


def test_new_schema_is_explicit_and_original_schema_stays_closed(sample):
    sample["selector"]["schema"] = module.SOURCE_UNION_SCHEMA
    with pytest.raises(ValueError, match="closed execution case"):
        select(sample)




def test_unregistered_paper_cannot_be_laundered_into_context(sample):
    s = sample
    context = {"input": s["paper_raw"], "scope": "context", "eligibility": "none",
               "proof_verified": False, "source_kind": "other"}
    with pytest.raises(ValueError, match="become nonpaper"):
        module._mapping({"evidence": [{"evidence_id": "own-context"}]}, {"proofs": []},
            {"inspection_context": {"own-context": context}}, s["manifest"], s["case"],
            reader=module.Reader(s["tmp_path"]))


def test_two_reviewer_namespaces_cannot_be_swapped(pending):
    s = pending
    s["authored"]["reviewer_slot"] = "reviewer-b"
    with pytest.raises(ValueError, match="Wrong reviewer root"):
        author_run(s)
    assert not (s["tmp_path"] / s["output"]).exists()


# Public receiver routing tests retain actual new guards and ordinary literal
# replay. Only unchanged native action authorization/category APIs are stubbed.
@pytest.fixture
def bound_receiver(pending, monkeypatch):
    s = pending
    s["authored"]["review"]["review_id"] = "synthetic-paper-review"
    receipt = author_run(s)
    reader = module.Reader(s["tmp_path"])
    review = reader.json(receipt["review"])
    sidecar = reader.json(receipt["proofs"])
    namespace = ".temp/reviewer-a"
    identity = {**s["authored"]["reviewer_identity"], "slot": "reviewer-a", "namespace": namespace}
    anchors = {**deepcopy(s["case"]["static_anchors"]), "packet": s["case"]["packet"],
        "proofs": receipt["proofs"], "source_inputs": receipt["source_inputs"],
        "evidence": {p["evidence_id"]: {} for p in sidecar["proofs"]},
        "inspection": {"catalog": receipt["inspection_catalog"], "sources": {},
                       "paper_exclusions": s["case"]["paper_exclusions"]}}
    registration = {"actions": ["validate"], "storage_authorization": None, "git_head": "synthetic-head"}
    ap = s["put"](namespace + "/anchors.json", anchors)
    rp = s["put"](namespace + "/registration.json", registration)
    late = {"schema": module.PAPER_SOURCE_UNION_CASE_SCHEMA,
        "selector": receipt["selector"], "manifest": receipt["manifest"],
        "case_id": s["case"]["case_id"], "packet": s["case"]["packet"], "reviewer": identity,
        "review": receipt["review"], "proofs": receipt["proofs"], "anchors": ap, "registration": rp,
        "review_sha256": module.digest(review), "anchors_sha256": module.digest(anchors),
        "registration_sha256": module.digest(registration), "authored_inputs": receipt["authored_inputs"]}
    assert set(late) == module.BINDING_FIELDS
    bp = s["put"](namespace + "/case-binding.json", late)
    native_calls = []
    def literal_replayed(root, current_review, packet_path, proof_path, **kw):
        native_calls.append(proof_path)
        actual = module.Reader(root).json({"path": proof_path, "sha256": receipt["proofs"]["sha256"]})
        for proof in actual["proofs"]:
            module.local.adapter.prior._literal_shape(proof)
        replay(s, actual["proofs"], current_review["evidence"])
        return {"inspection_context": {}, "protocol_id": s["static"]["protocol_id"]}
    monkeypatch.setattr(module.local, "_authorize", lambda *a, **kw: None)
    monkeypatch.setattr(module.local, "_result_limits", lambda *a, **kw: None)
    monkeypatch.setattr(module.local.adapter, "validate_occurrence_review", literal_replayed)
    def run():
        current = s["put"](bp["path"], late)
        return module.validate(s["tmp_path"], selector_pin=receipt["selector"],
            manifest_pin=receipt["manifest"], case_binding_pin=current, review_profile=s["profile"])
    return {"s": s, "late": late, "run": run, "native_calls": native_calls, "receipt": receipt}


def test_public_receiver_routes_new_schema_and_replays_literal(bound_receiver):
    f = bound_receiver
    result = f["run"]()
    assert len(f["native_calls"]) == 1
    assert result["binding_contract"] == module.PAPER_CONTEXT_PROFILE
    assert result["evidence_mapping"]["own-synthetic-paper"]["representation"] == "literal_paper_context"
    assert result["scientific_approval"] is False


@pytest.mark.parametrize("defect", ["old_schema", "peer_namespace", "peer_identity", "review_hash", "raw_hash", "selector_pin"])
def test_public_receiver_rejects_wrong_schema_own_identity_and_pins(bound_receiver, defect):
    f = bound_receiver
    late = f["late"]
    if defect == "old_schema":
        late["schema"] = module.SOURCE_UNION_CASE_SCHEMA
    elif defect == "peer_namespace":
        late["reviewer"]["namespace"] = ".temp/reviewer-b"
    elif defect == "peer_identity":
        late["reviewer"]["id"] = "another-author"
    elif defect == "review_hash":
        late["review_sha256"] = "f"*64
    elif defect == "raw_hash":
        late["proofs"]["sha256"] = "f"*64
    else:
        late["selector"]["sha256"] = "f"*64
    with pytest.raises(ValueError):
        f["run"]()
    assert f["native_calls"] == []


@pytest.fixture
def paper_seal(bound_receiver, monkeypatch):
    f, s = bound_receiver, bound_receiver["s"]
    checked = f["run"]()
    mapping = checked["evidence_mapping"]
    original_review = module.Reader(s["tmp_path"]).json(f["receipt"]["review"])
    sealer = load("portable_paper_sealer", ADHOC / "seal_scientific_context_initial_20261202.py")
    selector = deepcopy(s["selector"])
    manifest = {"round_id": "synthetic-round", "cases": deepcopy(s["manifest"]["cases"]), "files": []}
    mp = s["put"]("seal/manifest.json", manifest)
    sp = s["put"]("seal/selector.json", selector)
    identity = f["late"]["reviewer"]
    entries, results, routed = [], {}, []
    eid = "own-synthetic-paper"
    for case in manifest["cases"]:
        cid = case["case_id"]
        prefix = ".temp/reviewer-a/seal-" + cid
        current_map = deepcopy(mapping) if cid == s["case"]["case_id"] else {}
        evidence = deepcopy(original_review["evidence"]) if current_map else []
        assessments = []
        for axis, categories in module.rounds.CATEGORIES.items():
            forbidden = module.rounds.RESOLVED.get(axis, set()) | {"UNASSESSED", "SUPPORTS", "REFUTES", "CONFLICTING", "PARTIAL"}
            category = next(c for c in sorted(categories) if c not in forbidden)
            dims = {name: "Synthetic scope." for name in module.rounds.DETAILS[axis]}
            dims.update(axis=axis, category=category, scope="Synthetic scope.")
            links = [eid] if current_map and axis in {"claim", "literature"} else []
            assessments.append({"assessment_id": axis, "summary": "Synthetic unresolved judgment.",
                "evidence_ids": links, "dimensions": [
                    {"name": key, "value": value, "evidence_ids": links} for key, value in dims.items()]})
        metadata = {"review_id": "synthetic-" + cid, "findings": []}
        review = {**metadata, "assessments": assessments, "evidence": evidence, "source": {"inputs": []}}
        review_pin = s["put"](prefix + "/review.json", review)
        spec = {"reviewer_identity": {key: identity[key] for key in (*sealer.IDENTITY_KEYS, "historical_exposure")},
            "case_id": cid, "reviewer_slot": "reviewer-a", "review_profile": s["profile"],
            "assessment_representation": "canonical", "assessments": deepcopy(assessments), "review": metadata}
        spec_pin = s["put"](prefix + "/spec.json", spec)
        late = {key: None for key in module.BINDING_FIELDS}
        late.update(case_id=cid, reviewer=deepcopy(identity), review=review_pin,
                    authored_inputs={spec_pin["path"]: spec_pin["sha256"]})
        for name in ("proofs", "anchors", "registration"):
            late[name] = s["put"](prefix + "/" + name + ".json", {})
        lp = s["put"](prefix + "/binding.json", late)
        entries.append({"case_id": cid, "case_binding": lp, "authored_spec": spec_pin})
        results[lp["path"]] = {"status": "TRUSTED_BINDING_REPLAYED_NOT_ADMITTED", "case_id": cid,
            "scientific_approval": False, "calibration_credit": 0, "production_credit": 0,
            "canonical_persistence": "not_attempted", "evidence_mapping": current_map}
    cp = s["put"]("seal/config.json", {"schema": sealer.V4_CONFIG, "review_profile": s["profile"],
        "selector": sp, "manifest": mp, "reviewer_slot": "reviewer-a", "cases": entries})
    monkeypatch.setattr(sealer, "_selected", lambda *args:
        (selector, manifest, {sealer.HELPER: {"sha256": sealer._v4_source_sha()}}))
    def bound_result(root, *, case_binding_pin, **kw):
        routed.append(case_binding_pin["path"])
        return deepcopy(results[case_binding_pin["path"]])
    monkeypatch.setattr(module, "validate", bound_result)
    monkeypatch.setattr(sealer, "_v4_recheck", lambda *a: None)
    def run():
        return sealer.validate_v4(s["tmp_path"], selector_pin=sp, manifest_pin=mp, config_pin=cp)
    return {"run": run, "selector": selector, "results": results, "entries": entries, "routed": routed}


def test_public_sealer_routes_explicit_paper_mapping_and_full_ten_matrix(paper_seal):
    f = paper_seal
    result = f["run"]()
    assert len(f["routed"]) == len(result["matrix"]["cases"]) == 10
    assert sum(len(c["assessments"]) for c in result["matrix"]["cases"]) == 60
    assert result["matrix"]["cases"][0]["external_paper_contexts"]["own-synthetic-paper"]["mapping"]["eligibility"] == "none"
    assert result["native_admission"] is result["scientific_approval"] is False


@pytest.mark.parametrize("defect", ["old_schema", "false_proof", "exact_scope", "qualified_role", "mixed_original"])
def test_public_sealer_rejects_paper_promotion(paper_seal, defect):
    f = paper_seal
    row = f["results"][f["entries"][0]["case_binding"]["path"]]["evidence_mapping"]["own-synthetic-paper"]
    if defect == "old_schema":
        f["selector"]["schema"] = module.SOURCE_UNION_SCHEMA
    elif defect == "false_proof":
        row["proof_verified"] = False
    elif defect == "exact_scope":
        row["scope"] = "exact"
    elif defect == "qualified_role":
        row["eligibility"] = "definition"
    else:
        row["manifest_evidence_id"] = "legacy-source"
    with pytest.raises(ValueError):
        f["run"]()
    assert len(f["routed"]) == 1


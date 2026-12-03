"""Synthetic full replay of scoped literature availability, never scientific admission.

The positive fixture starts with no paper input or proof. Paper-negative cases
add an actually replayed synthetic publication; no inspected paper is deleted.
Reducer-only corruption cases separately test the already-replayed boundary.
"""

from copy import deepcopy

import pytest
import test_occurrence_review as legacy
import test_occurrence_review_v2 as v2case
import test_occurrence_review_v4 as inspection
import test_occurrence_role_union_profile_candidate as unioncase
from kg_microbe_reviews import ReviewError

from edgemech import occurrence_review_v3 as v3
from edgemech import occurrence_review_v4 as module
from edgemech.occurrence_packet import build_packet

encode, sha, put, bind_input = v2case.encode, v2case.sha, v2case.put, v2case.bind_input


@pytest.fixture
def nonpaper(tmp_path):
    """Fresh packet/context review: no paper fixture, deletion or inherited rating."""
    oid = "urn:kg-microbe:occurrence:v1:" + "2" * 64
    edge = {
        "occurrence_id": oid,
        "subject": "NCBITaxon:2",
        "predicate": "biolink:capable_of",
        "object": "GO:0008150",
        "origin_transform": "fixture/edges.tsv",
        "transform_row_number": 1,
        "relation": "RO:0002215",
        "subject_label": "Bacteria",
        "object_label": "biological_process",
        "subject_category": "biolink:OrganismTaxon",
        "object_category": "biolink:BiologicalProcess",
        "original_subject_node": {"id": "NCBITaxon:2", "name": "Bacteria"},
        "original_object_node": {"id": "GO:0008150", "name": "biological_process"},
    }
    body = encode({"synthetic_source_observation": "Retained original assertion"})
    source = {
        "edge": edge,
        "records": [
            {
                "text": body.decode(),
                "text_sha256": sha(body),
                "source_relative_path": "synthetic-source.json",
                "locator": "row1",
            }
        ],
    }
    source_pin = put(tmp_path, "source.json", source)
    packet = build_packet(
        edge, source, occurrence_input=source_pin, source_input=source_pin, root=tmp_path
    )
    packet_pin = put(tmp_path, "packet.json", packet)
    sidecar = {
        "profile": module.UNION_PROFILE,
        "occurrence_id": oid,
        "proofs": [
            {
                "evidence_id": "source",
                "kind": "packet",
                "input": packet_pin,
                "scope": "exact",
                "scope_rationale": "Exact synthetic original row",
                "support": "supports",
                "axes": ["source_fidelity"],
                "inspected_extent": "Whole synthetic packet",
                "reference": "packet.json",
            }
        ],
    }
    labels = {
        "claim": "INSUFFICIENT_EVIDENCE",
        "literature": "UNAVAILABLE",
        "relation": "UNRESOLVED",
        "subject_node": "UNRESOLVED",
        "object_node": "UNRESOLVED",
        "source_fidelity": "SUPPORTED",
    }
    assessments = []
    for axis, label in labels.items():
        ids = ["source"] if axis == "source_fidelity" else []
        dims = {
            "axis": axis,
            "category": label,
            "scope": v2case.SCOPE,
            **{name: "Explicit synthetic scope limitation" for name in legacy.module.DETAILS[axis]},
        }
        assessments.append(
            {
                "assessment_id": axis,
                "area": "evidence",
                "topic": axis,
                "outcome": legacy.module.CATEGORIES[axis][label],
                "summary": "Synthetic judgment; no publication text inspected",
                "target_ids": [oid],
                "evidence_ids": list(ids),
                "dimensions": [
                    {"name": name, "value": value, "definition": name, "evidence_ids": list(ids)}
                    for name, value in dims.items()
                ],
            }
        )
    review = {
        "schema_version": "1.0.0",
        "review_id": "20000101T000000Z-availability",
        "kind": "record",
        "repository": "CultureBotAI/EdgeMech",
        "title": "Synthetic publication availability boundary",
        "started_at": "2000-01-01T00:00:00Z",
        "finished_at": "2000-01-01T00:00:00Z",
        "reviewer": {
            "identity": "Fixture",
            "kind": "agent",
            "independence": "self_review",
            "independence_basis": "Synthetic, not a scientific vote",
        },
        "skill": module.UNION_PROFILE,
        "completion": "completed",
        "verdict": "needs_curation",
        "scientific_review": True,
        "summary": "Assessed coverage limit, not an exhaustive absence claim",
        "source": {
            "git_revision": "a" * 40,
            "state": "working_tree",
            "inputs": [{**p, "role": "Synthetic input"} for p in (source_pin, packet_pin)],
        },
        "scope": {
            "description": "One synthetic unit",
            "selection": "Synthetic fixture",
            "coverage": "full",
            "population_size": 1,
            "reviewed_target_ids": [oid],
        },
        "targets": [
            {
                "target_id": oid,
                "path": "packet.json",
                "selector": "occurrence_id=" + oid,
                "label": "Synthetic occurrence",
                "kind": "snapshot_row",
                "ownership_note": "Synthetic fixture has no maintained scientific owner",
            }
        ],
        "checks": [
            {
                "check_id": "fixture",
                "name": "Synthetic construction",
                "status": "passed",
                "required": True,
                "target_ids": [oid],
                "summary": "No scientific certification",
            }
        ],
        "evidence": [
            {
                "evidence_id": "source",
                "kind": "record_content",
                "reference": "packet.json",
                "locator": "original row",
                "accessed_at": "2000-01-01T00:00:00Z",
                "support": "supports",
                "summary": "Exact synthetic packet",
                "snapshot_sha256": packet_pin["sha256"],
            }
        ],
        "assessments": assessments,
        "findings": [],
        "actions": [],
        "limitations": ["No publication body inspected; no global absence or no-match inference"],
    }
    case = (tmp_path, review, sidecar)
    # Independently pinned unused qualification policies are not evidence.
    for path, composition in (
        ("policy.json", v3.composition),
        ("category-policy.json", v3.category_composition),
        ("union/qualification-policy.json", v3._union_composition()),
    ):
        policy = {
            "profile": composition.qualification.POLICY_PROFILE,
            "policy_id": "synthetic-unused-policy",
            "scope": "QUALIFICATION_CONTRACT_ONLY_NOT_NATIVE_ADMISSION",
            "protocol_id": "synthetic-198-unregistered",
            "registrations": [{"registration_id": "unused", "sha256": "0" * 64}],
            "review_receipt_sha256s": [],
            "replay_implementation_sha256s": [sha(encode(composition.runtime_manifest()))],
        }
        bind_input(review, put(tmp_path, path, policy))
    bind_input(
        review, put(tmp_path, "protocol.json", {"protocol_id": "synthetic-198-unregistered"})
    )
    v2case.repin(case)
    inspection.catalog(case, [inspection.context(case)])
    return case


def validate(case, frozen=None):
    return unioncase.validate(case, frozen)


def current_catalog(case):
    import json

    return json.loads((case[0] / "inspection-catalog.json").read_bytes())


def reducer(case, contexts, proofs=None, *, profile=module.UNION_PROFILE):
    """Corrupt only normalized boundary inputs; full replay is exercised separately."""
    proof = {
        "source": {
            "kind": "packet",
            "axes": ["source_fidelity"],
            "scope": "exact",
            "support": "supports",
        }
    }
    proof.update(proofs or {})
    return module._categorical(
        case[1], proof, contexts, {}, case[2]["occurrence_id"], review_profile=profile
    )


def normalized_context():
    return {
        "kind": module.CONTEXT,
        "axes": ["claim", "literature"],
        "support": "context_only",
        "scope": "context",
        "eligibility": "none",
        "proof_verified": False,
    }


def add_paper(case, kind="europepmc_abstract"):
    """Add, never replace, an inspected synthetic primary publication."""
    root, review, _ = case
    quote = "The synthetic strain was non-motile."
    if kind == "europepmc_abstract":
        record = {
            "id": "456",
            "source": "MED",
            "pmid": "456",
            "doi": "10.1234/fixture",
            "title": "Fixture study",
            "abstractText": quote,
        }
        raw = encode({"version": "fixture", "hitCount": 1, "resultList": {"result": [record]}})
        item = put(root, "abstract.json", raw)
        extracted = legacy.abstract_text(quote)
        document_kind = "abstract"
        identity = {"pmid": "456"}
    else:
        raw = (
            '<article><front><article-meta><article-id pub-id-type="doi">10.1234/fixture</article-id>'
            '<article-id pub-id-type="pmc">123</article-id><title-group><article-title>Fixture study'
            "</article-title></title-group></article-meta></front><body><sec><p>"
            + quote
            + "</p></sec></body></article>"
        ).encode()
        item = put(root, "paper.xml", raw)
        extracted = legacy.full_text(raw, "PMC123")
        document_kind = "oa_fulltext"
        identity = {"pmcid": "PMC123"}
    bind_input(review, item)
    document = legacy.LiteratureCache._document(
        {"response_sha256": item["sha256"]}, document_kind, extracted
    )
    span = legacy.verify_quote(document, quote)
    proof = {
        "evidence_id": "paper",
        "kind": kind,
        "input": item,
        "scope": "partial",
        "scope_rationale": "Synthetic partial scope",
        "inspected_extent": "abstract" if kind == "europepmc_abstract" else "Whole synthetic text",
        "support": "partial",
        "axes": ["claim", "literature"],
        "title": "Fixture study",
        "doi": "10.1234/fixture",
        "reference": "https://doi.org/10.1234/fixture",
        **identity,
        **{k: span[k] for k in ("text_sha256", "start", "end", "extractor")},
    }
    evidence = {
        "evidence_id": "paper",
        "kind": "primary_source",
        "reference": proof["reference"],
        "locator": f"{'abstract' if kind == 'europepmc_abstract' else 'body'}; chars {span['start']}:{span['end']}",
        "accessed_at": "2000-01-01T00:00:00Z",
        "support": "partial",
        "summary": "Synthetic primary text",
        "quote": quote,
        "snapshot_sha256": item["sha256"],
    }
    legacy.link_proof(case, proof, evidence)


def test_fresh_nonpaper_full_replay_preserves_links_and_no_capability(nonpaper):
    assert all(p["kind"] not in legacy.module.PAPER_KINDS for p in nonpaper[2]["proofs"])
    before = deepcopy(nonpaper[1])
    result = validate(nonpaper)
    assert result["assessments"]["literature"] == "UNAVAILABLE"
    assert v2case.assessment(nonpaper, "literature")["outcome"] == "unknown"
    assert result["verified_quotes"] == 0 and result["verified_evidence"] == 1
    assert result["inspected_context_entries"] == 1
    assert result["inspection_context"]["annotation"]["proof_verified"] is False
    assert result["inspection_context"]["annotation"]["eligibility"] == "none"
    assert before["assessments"] == nonpaper[1]["assessments"]
    assert before["evidence"] == nonpaper[1]["evidence"]
    for name in (
        "scientific_approval",
        "protocol_admitted",
        "native_profile_admitted",
        "native_capability_enabled",
        "context_scientifically_verified",
    ):
        assert result[name] is False
    for name in (
        "kg_admissions",
        "calibration_credit",
        "production_credit",
        "verified_structural_facts",
        "verified_role_definition_replays",
    ):
        assert result[name] == 0


@pytest.mark.parametrize("support", ["supports", "refutes", "context_only", "unknown"])
def test_all_nonpaper_kinds_retain_authored_labels_without_entailment(nonpaper, support):
    value = current_catalog(nonpaper)
    for kind in module.SOURCE_KINDS:
        value["entries"].append(inspection.context(nonpaper, eid=kind, kind=kind, support=support))
    inspection.store_catalog(nonpaper, value)
    result = validate(nonpaper)
    assert result["inspected_context_entries"] == 6
    assert result["assessments"]["claim"] == "INSUFFICIENT_EVIDENCE"
    assert all(
        result["inspection_context"][kind]["support"] == support for kind in module.SOURCE_KINDS
    )
    assert result["verified_quotes"] == 0


def test_empty_literature_links_remain_permitted_when_no_context_applies(nonpaper):
    # Retain the inspection on claim; do not drop it from evidence or the catalog.
    for item in [
        v2case.assessment(nonpaper, "literature"),
        *v2case.assessment(nonpaper, "literature")["dimensions"],
    ]:
        item["evidence_ids"] = []
    value = current_catalog(nonpaper)
    entry = value["entries"][0]
    entry["axes"] = ["claim"]
    del entry["dimensions"]["literature"]
    inspection.store_catalog(nonpaper, value)
    assert validate(nonpaper)["assessments"]["literature"] == "UNAVAILABLE"


@pytest.mark.parametrize("profile", [module.PROFILE, module.UNION_PROFILE])
@pytest.mark.parametrize("category", ["NOT_APPLICABLE", "UNASSESSED"])
def test_other_absence_categories_still_reject_linked_context(nonpaper, profile, category):
    legacy.category(nonpaper[1], "literature", category)
    nonpaper[1]["completion"] = "partial"
    with pytest.raises(ReviewError, match="cannot conceal inspected evidence"):
        reducer(nonpaper, {"annotation": normalized_context()}, profile=profile)


def test_default_v4_profile_keeps_unavailable_refusal(nonpaper):
    with pytest.raises(ReviewError, match="cannot conceal inspected evidence"):
        inspection.validate(nonpaper)


@pytest.mark.parametrize(
    "category,match",
    [
        ("SUPPORTS", "exact-scope"),
        ("REFUTES", "exact-scope"),
        ("CONFLICTING", "exact-scope"),
        ("PARTIAL", "Partial paper"),
    ],
)
def test_context_only_cannot_supply_literature_judgments(nonpaper, category, match):
    legacy.category(nonpaper[1], "literature", category)
    with pytest.raises(ReviewError, match=match):
        validate(nonpaper)


def test_completed_unassessed_and_wrong_outcome_still_refuse(nonpaper):
    legacy.category(nonpaper[1], "literature", "UNASSESSED")
    with pytest.raises(ReviewError, match="Completed review contains unassessed"):
        validate(nonpaper)
    legacy.category(nonpaper[1], "literature", "UNAVAILABLE")
    v2case.assessment(nonpaper, "literature")["outcome"] = "supported"
    with pytest.raises(ReviewError, match="Category/outcome mismatch"):
        validate(nonpaper)


@pytest.mark.parametrize(
    "field,value",
    [
        ("kind", "jats"),
        ("scope", "exact"),
        ("eligibility", "proof"),
        ("proof_verified", True),
        ("proof_verified", 0),
        ("proof_verified", None),
    ],
)
def test_replayed_context_boundary_requires_exact_typed_nonproof(nonpaper, field, value):
    context = normalized_context()
    context[field] = value
    with pytest.raises(ReviewError, match="only replayed nonpaper context"):
        reducer(nonpaper, {"annotation": context})


def test_context_cannot_overlap_proofs_or_be_missing_from_replayed_contexts(nonpaper):
    context = normalized_context()
    paper = {**context, "kind": "jats"}
    for contexts in ({"annotation": context}, {}):
        with pytest.raises(ReviewError, match="only replayed nonpaper context"):
            reducer(nonpaper, contexts, {"annotation": paper})


@pytest.mark.parametrize("damage", ["missing", "overlap", "classification", "eligibility"])
def test_full_replay_requires_closed_disjoint_typed_context_catalog(nonpaper, damage):
    value = current_catalog(nonpaper)
    if damage == "missing":
        value["entries"] = []
    elif damage == "overlap":
        nonpaper[2]["proofs"].append({**nonpaper[2]["proofs"][0], "evidence_id": "annotation"})
    elif damage == "classification":
        value["entries"][0]["source_kind"] = "paper"
    else:
        value["entries"][0]["eligibility"] = "proof"
    inspection.store_catalog(nonpaper, value)
    match = {
        "missing": "disjoint and complete",
        "overlap": "disjoint and complete",
        "classification": "unsupported source kinds",
        "eligibility": "grants no capability",
    }[damage]
    with pytest.raises(ReviewError, match=match):
        validate(nonpaper)


@pytest.mark.parametrize("field", ["axes", "dimensions", "finding_ids"])
def test_applicability_cannot_disappear_from_catalog(nonpaper, field):
    value = current_catalog(nonpaper)
    value["entries"][0][field] = (
        ["invented"] if field == "finding_ids" else ([] if field == "axes" else {})
    )
    inspection.store_catalog(nonpaper, value)
    with pytest.raises(ReviewError, match="canonical applicability links"):
        validate(nonpaper)


def test_assessment_cannot_omit_an_applicable_replayed_context(nonpaper):
    a = v2case.assessment(nonpaper, "literature")
    for item in [a, *a["dimensions"]]:
        item["evidence_ids"] = []
    with pytest.raises(ReviewError, match="omits applicable evidence or inspection context"):
        reducer(nonpaper, {"annotation": normalized_context()})


def test_u12_rewritten_links_do_not_replace_frozen_inspection_provenance(nonpaper):
    frozen = unioncase.union_anchors(nonpaper)
    original_inspection_sha = frozen["anchors"]["inspection"]["sources"]["annotation"][
        "inspection_sha256"
    ]
    value = current_catalog(nonpaper)
    a = v2case.assessment(nonpaper, "literature")
    for item in [a, *a["dimensions"]]:
        item["evidence_ids"] = []
    entry = value["entries"][0]
    entry["axes"] = ["claim"]
    del entry["dimensions"]["literature"]
    entry["inspection"]["observations"] = [
        "Changed inspection account omits literature applicability"
    ]
    inspection.store_catalog(nonpaper, value)
    revised = unioncase.union_anchors(nonpaper)
    assert (
        revised["anchors"]["inspection"]["sources"]["annotation"]["inspection_sha256"]
        != original_inspection_sha
    )
    # Rebind enclosing authored bytes solely to isolate the retained provenance
    # gate: this must fail specifically at that gate, not a stale review hash.
    revised["anchors"]["inspection"]["sources"]["annotation"]["inspection_sha256"] = (
        original_inspection_sha
    )
    revised["expected_anchors_sha256"] = sha(encode(revised["anchors"]))
    with pytest.raises(ReviewError, match="Inspection provenance differs from caller"):
        validate(nonpaper, revised)


@pytest.mark.parametrize(
    "identity",
    ["doi:10.1234/synthetic", "PMID:12345", "PMC12345", "https://pubmed.ncbi.nlm.nih.gov/12345/"],
)
def test_paper_aliases_cannot_be_relabelled_as_nonpaper_context(nonpaper, identity):
    value = current_catalog(nonpaper)
    value["entries"][0]["inspection"]["identifiers"].append(identity)
    inspection.store_catalog(nonpaper, value)
    with pytest.raises(ReviewError, match="paper representation or identifier"):
        validate(nonpaper)


@pytest.mark.parametrize("exclusion", ["sha256s", "references"])
def test_registered_paper_representations_cannot_bypass_literal_replay(nonpaper, exclusion):
    frozen = unioncase.union_anchors(nonpaper)
    entry = current_catalog(nonpaper)["entries"][0]
    item = (
        entry["input"]["sha256"]
        if exclusion == "sha256s"
        else entry["canonical_evidence"]["reference"]
    )
    frozen["anchors"]["inspection"]["paper_exclusions"][exclusion].append(item)
    frozen["expected_anchors_sha256"] = sha(encode(frozen["anchors"]))
    with pytest.raises(ReviewError, match="paper representation or identifier"):
        validate(nonpaper, frozen)


def test_unknown_inspection_time_preserved_and_future_time_refused(nonpaper):
    value = current_catalog(nonpaper)
    details = value["entries"][0]["inspection"]
    details.update(
        inspected_at=None,
        inspection_time_basis="Exact inspection time unknown; no substituted retrieval time",
    )
    inspection.store_catalog(nonpaper, value)
    assert validate(nonpaper)["inspected_context_entries"] == 1
    assert current_catalog(nonpaper)["entries"][0]["inspection"]["inspected_at"] is None
    details["inspected_at"] = "2000-01-02T00:00:00Z"
    inspection.store_catalog(nonpaper, value)
    with pytest.raises(ReviewError, match="dated within the retained review"):
        validate(nonpaper)


def test_stale_adapter_runtime_is_not_adopted(nonpaper):
    frozen = unioncase.union_anchors(nonpaper)
    frozen["anchors"]["adapter_runtime"]["components"]["inspection_adapter"] = "0" * 64
    frozen["anchors"]["adapter_runtime_sha256"] = sha(encode(frozen["anchors"]["adapter_runtime"]))
    frozen["expected_anchors_sha256"] = sha(encode(frozen["anchors"]))
    with pytest.raises(ReviewError, match="Actual inspection adapter runtime differs"):
        validate(nonpaper, frozen)


@pytest.mark.parametrize("kind", ["jats", "europepmc_abstract"])
@pytest.mark.parametrize(
    "support,scope", [("supports", "exact"), ("context_only", "context"), ("unknown", "context")]
)
def test_actual_literal_paper_cannot_be_concealed_by_unavailable(nonpaper, kind, support, scope):
    add_paper(nonpaper, kind)
    proof = next(p for p in nonpaper[2]["proofs"] if p["evidence_id"] == "paper")
    proof.update(support=support, scope=scope)
    next(e for e in nonpaper[1]["evidence"] if e["evidence_id"] == "paper")["support"] = support
    with pytest.raises(ReviewError, match="only replayed nonpaper context"):
        validate(nonpaper)


@pytest.mark.parametrize("support", ["context_only", "unknown"])
def test_existing_no_match_literal_context_route_unchanged(nonpaper, support):
    add_paper(nonpaper)
    proof = next(p for p in nonpaper[2]["proofs"] if p["evidence_id"] == "paper")
    proof.update(support=support, scope="context")
    next(e for e in nonpaper[1]["evidence"] if e["evidence_id"] == "paper")["support"] = support
    legacy.category(nonpaper[1], "literature", "NO_MATCH")
    assert validate(nonpaper)["verified_quotes"] == 1


@pytest.mark.parametrize("damage", ["identity", "offset", "dual_axis"])
def test_literal_proof_requirements_precede_availability(nonpaper, damage):
    add_paper(nonpaper)
    proof = next(p for p in nonpaper[2]["proofs"] if p["evidence_id"] == "paper")
    if damage == "identity":
        proof["pmid"] = "999999"
    elif damage == "offset":
        proof["start"] += 1
    else:
        proof["axes"] = ["claim"]
    match = {
        "identity": "PMID",
        "offset": "Quote proof mismatch: start",
        "dual_axis": "must bind both axes",
    }[damage]
    with pytest.raises(ReviewError, match=match) as error:
        validate(nonpaper)
    assert "only replayed nonpaper context" not in str(error.value)


def test_directional_nonpaper_contexts_cannot_supply_conflicting_paper_roles(nonpaper):
    value = current_catalog(nonpaper)
    for eid, support in (("supporting-context", "supports"), ("refuting-context", "refutes")):
        value["entries"].append(inspection.context(nonpaper, eid=eid, support=support))
    inspection.store_catalog(nonpaper, value)
    legacy.category(nonpaper[1], "literature", "CONFLICTING")
    frozen = unioncase.union_anchors(nonpaper)
    before = deepcopy(nonpaper[1])
    assert all(p["kind"] not in legacy.module.PAPER_KINDS for p in nonpaper[2]["proofs"])
    assert {
        e["support"] for e in nonpaper[1]["evidence"]
        if e["evidence_id"] in {"supporting-context", "refuting-context"}
    } == {"supports", "refutes"}
    assert set(v2case.assessment(nonpaper, "literature")["evidence_ids"]) == {
        "annotation", "supporting-context", "refuting-context"
    }
    with pytest.raises(ReviewError, match="Literature lacks exact-scope evidence"):
        validate(nonpaper, frozen)
    assert nonpaper[1] == before


def test_missing_proof_verified_cannot_default_to_false(nonpaper):
    context = normalized_context()
    del context["proof_verified"]
    assert "proof_verified" not in context
    with pytest.raises(ReviewError, match="only replayed nonpaper context"):
        reducer(nonpaper, {"annotation": context})

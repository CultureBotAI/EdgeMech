"""Synthetic context/proof separation; no retained scientific source or SAVE."""

from __future__ import annotations

import json
from copy import deepcopy

import pytest
import test_occurrence_review as legacy
import test_occurrence_review_v2 as v2case
import test_occurrence_review_v3 as v3case
from kg_microbe_reviews import ReviewError

from edgemech import occurrence_review_v3 as v3
from edgemech import occurrence_review_v4 as module

case, mixed, categorical = v3case.case, v3case.mixed, v3case.categorical
encode, sha, put, pin, bind_input = (
    v2case.encode,
    v2case.sha,
    v2case.put,
    v2case.pin,
    v2case.bind_input,
)


def context(
    case,
    eid="annotation",
    kind="genome_annotation",
    support="context_only",
    axes=("claim", "literature"),
):
    root, review, _ = case
    raw = put(
        root,
        "context/" + eid + ".txt",
        b"Synthetic nonpaper observation; not physiological proof.\n",
    )
    origin = put(root, "context/" + eid + ".inspection.json", {"exposed_fixture_inspection": eid})
    for item in (raw, origin):
        bind_input(review, item)
    evidence = {
        "evidence_id": eid,
        "kind": module.SOURCE_KINDS[kind],
        "reference": "https://example.org/database/" + eid,
        "locator": "Synthetic selected annotation",
        "accessed_at": "2000-01-01T00:00:00Z",
        "support": support,
        "summary": "Inspected nonpaper context with explicit limitations",
        "snapshot_sha256": raw["sha256"],
    }
    review["evidence"].append(evidence)
    dimensions = {}
    for axis in axes:
        a = v2case.assessment(case, axis)
        # Historical fixture lists can share objects; use fresh applicability lists.
        a["evidence_ids"] = [*a["evidence_ids"], eid]
        for dimension in a["dimensions"]:
            dimension["evidence_ids"] = [*dimension["evidence_ids"], eid]
        dimensions[axis] = sorted(d["name"] for d in a["dimensions"])
    return {
        "evidence_id": eid,
        "input": raw,
        "source_kind": kind,
        "canonical_evidence": deepcopy(evidence),
        "axes": sorted(axes),
        "dimensions": dimensions,
        "finding_ids": [],
        "eligibility": "none",
        "inspection": {
            "origin": "Synthetic exposed database inspection",
            "identifiers": ["annotation:" + eid],
            "representation_sha256s": [raw["sha256"]],
            "source_review": origin,
            "inspected_extent": "Whole synthetic text",
            "observations": ["Annotation was inspected"],
            "inferences": ["No physiological conclusion follows"],
            "limitations": ["Not an assay or paper"],
            "exposure": "Synthetic exposed author, not a blind scientific vote",
            "inspected_at": "2000-01-01T00:00:00Z",
            "inspection_time_basis": "Synthetic fixture inspection time explicitly recorded",
        },
    }


def catalog(case, entries):
    root, review, sidecar = case
    review["skill"] = sidecar["profile"] = module.PROFILE
    v2case.dimensions(case, "claim")["assertion_scope"]["value"] = v2case.SCOPE
    value = {
        "profile": module.CATALOG_PROFILE,
        "occurrence_id": sidecar["occurrence_id"],
        "assertion_scope": v2case.SCOPE,
        "entries": entries,
    }
    item = put(root, "inspection-catalog.json", value)
    bind_input(review, item)
    sidecar["inspection_catalog"] = item
    return value


def store_catalog(case, value):
    item = put(case[0], "inspection-catalog.json", value)
    bind_input(case[1], item)
    case[2]["inspection_catalog"] = item


def freeze(case):
    anchors = v3case.freeze(case)["anchors"]
    value = json.loads((case[0] / "inspection-catalog.json").read_bytes())
    sources = {
        e["evidence_id"]: {
            "input": deepcopy(e["input"]),
            "source_kind": e["source_kind"],
            "inspection_sha256": sha(encode(e["inspection"])),
        }
        for e in value["entries"]
    }
    papers = [p for p in case[2]["proofs"] if p["kind"] in v3.literal.PAPER_KINDS]
    excluded = {
        "sha256s": sorted({p["input"]["sha256"] for p in papers}),
        "identifiers": sorted({p[k] for p in papers for k in ("doi", "pmid", "pmcid") if p.get(k)}),
        "references": sorted({p["reference"] for p in papers}),
    }
    extension = module.runtime_manifest()
    anchors.update(
        profile=module.ANCHOR_PROFILE,
        inspection={
            "catalog": pin(case[0], "inspection-catalog.json"),
            "sources": sources,
            "paper_exclusions": excluded,
        },
        adapter_runtime=extension,
        adapter_runtime_sha256=sha(encode(extension)),
    )
    return {"anchors": anchors, "expected_anchors_sha256": sha(encode(anchors))}


def validate(case, frozen=None):
    return module.validate_occurrence_review(
        case[0],
        case[1],
        "packet.json",
        "proofs.json",
        **(freeze(case) if frozen is None else frozen),
    )


@pytest.fixture
def inspected(categorical):
    catalog(categorical, [context(categorical)])
    return categorical


def paper_context(case, support="context_only", scope="context"):
    proof = next(p for p in case[2]["proofs"] if p["evidence_id"] == "paper")
    proof.update(support=support, scope=scope)
    next(e for e in case[1]["evidence"] if e["evidence_id"] == "paper")["support"] = support
    legacy.category(case[1], "literature", "NO_MATCH")


def test_full_review_context_and_actual_proofs_keep_distinct_counts(inspected):
    before = deepcopy(inspected[1])
    result = validate(inspected)
    assert result["verified_evidence"] == 8 and result["inspected_context_entries"] == 1
    assert result["verified_quotes"] == 2
    assert result["verified_category_definition_replays"] == 1
    assert result["verified_structural_facts"] == 4
    assert result["inspection_context"]["annotation"]["eligibility"] == "none"
    assert not result["inspection_context"]["annotation"]["proof_verified"]
    # Only freeze adds fixture source-policy pins; content and judgments stay intact.
    assert inspected[1]["assessments"] == before["assessments"]
    assert inspected[1]["evidence"] == before["evidence"]
    for key in (
        "scientific_approval",
        "native_profile_admitted",
        "native_capability_enabled",
        "protocol_admitted",
        "context_scientifically_verified",
    ):
        assert result[key] is False
    for key in ("kg_admissions", "calibration_credit", "production_credit"):
        assert result[key] == 0


@pytest.mark.parametrize("kind", sorted(module.SOURCE_KINDS))
@pytest.mark.parametrize("support", ["supports", "refutes", "context_only", "unknown"])
def test_original_nonpaper_labels_are_preserved_without_capability(categorical, kind, support):
    catalog(categorical, [context(categorical, kind=kind, support=support)])
    result = validate(categorical)
    assert result["inspection_context"]["annotation"]["support"] == support
    assert result["assessments"]["claim"] == "INSUFFICIENT_EVIDENCE"


@pytest.mark.parametrize("support", ["context_only", "unknown"])
def test_no_match_retains_verified_literal_context_paper(inspected, support):
    paper_context(inspected, support)
    result = validate(inspected)
    assert result["assessments"]["literature"] == "NO_MATCH" and result["verified_quotes"] == 2


@pytest.mark.parametrize(
    "scope,support",
    [(s, p) for s in ("exact", "partial", "context") for p in ("supports", "refutes", "partial")]
    + [("exact", "context_only"), ("partial", "unknown")],
)
def test_no_match_rejects_directional_partial_or_noncontext_papers(inspected, scope, support):
    paper_context(inspected, support, scope)
    with pytest.raises(ReviewError, match="NO_MATCH permits only"):
        validate(inspected)


@pytest.mark.parametrize(
    "field",
    [
        "origin",
        "inspected_extent",
        "observations",
        "inferences",
        "limitations",
        "exposure",
        "source_review",
        "inspected_at",
        "inspection_time_basis",
    ],
)
def test_inspection_provenance_is_required_not_opaque_hash(inspected, field):
    value = json.loads((inspected[0] / "inspection-catalog.json").read_bytes())
    del value["entries"][0]["inspection"][field]
    store_catalog(inspected, value)
    with pytest.raises(ReviewError, match="inspection provenance"):
        validate(inspected)


@pytest.mark.parametrize("time", ["2001-01-01T00:00:00Z", "2000-01-01T00:00:00", "invalid"])
def test_inspection_time_cannot_be_future_or_undated(inspected, time):
    value = json.loads((inspected[0] / "inspection-catalog.json").read_bytes())
    value["entries"][0]["inspection"]["inspected_at"] = time
    store_catalog(inspected, value)
    with pytest.raises(ReviewError, match="Inspection timestamp"):
        validate(inspected)


def test_supported_precision_equal_finish_is_valid(inspected):
    inspected[1]["finished_at"] = "2000-01-01T00:00:00.000001Z"
    value = json.loads((inspected[0] / "inspection-catalog.json").read_bytes())
    value["entries"][0]["inspection"]["inspected_at"] = "2000-01-01T00:00:00.000001Z"
    store_catalog(inspected, value)
    assert validate(inspected)["inspected_context_entries"] == 1


def test_extra_precision_after_finish_refuses(inspected):
    inspected[1]["finished_at"] = "2000-01-01T00:00:00.000001Z"
    value = json.loads((inspected[0] / "inspection-catalog.json").read_bytes())
    value["entries"][0]["inspection"]["inspected_at"] = "2000-01-01T00:00:00.0000011Z"
    store_catalog(inspected, value)
    with pytest.raises(ReviewError, match="Inspection timestamp"):
        validate(inspected)


def test_even_equal_extra_precision_is_explicitly_unsupported(inspected):
    value = json.loads((inspected[0] / "inspection-catalog.json").read_bytes())
    value["entries"][0]["inspection"]["inspected_at"] = "2000-01-01T00:00:00.0000000Z"
    store_catalog(inspected, value)
    with pytest.raises(ReviewError, match="Inspection timestamp"):
        validate(inspected)


def test_unknown_historical_inspection_time_is_not_invented(inspected):
    value = json.loads((inspected[0] / "inspection-catalog.json").read_bytes())
    details = value["entries"][0]["inspection"]
    details["inspected_at"] = None
    details["inspection_time_basis"] = (
        "Exact historical inspection time unknown; retrieval time is not substituted"
    )
    store_catalog(inspected, value)
    assert validate(inspected)["inspected_context_entries"] == 1
    assert (
        json.loads((inspected[0] / "inspection-catalog.json").read_bytes())["entries"][0][
            "inspection"
        ]["inspected_at"]
        is None
    )


def test_unknown_inspection_time_requires_explicit_basis(inspected):
    value = json.loads((inspected[0] / "inspection-catalog.json").read_bytes())
    value["entries"][0]["inspection"].update(inspected_at=None, inspection_time_basis="")
    store_catalog(inspected, value)
    with pytest.raises(ReviewError, match="inspection_time_basis"):
        validate(inspected)


@pytest.mark.parametrize(
    "identity",
    [
        "doi:10.1234/fixture",
        "https://doi.org/10.1234/fixture",
        "PMID:12345",
        "PMC123",
        "https://europepmc.org/article/MED/12345",
    ],
)
def test_paper_identifier_aliases_cannot_enter_context(inspected, identity):
    value = json.loads((inspected[0] / "inspection-catalog.json").read_bytes())
    value["entries"][0]["inspection"]["identifiers"].append(identity)
    store_catalog(inspected, value)
    with pytest.raises(ReviewError, match="paper representation or identifier"):
        validate(inspected)


def test_paper_raw_alias_relabelled_database_still_refuses(inspected):
    root, review, _ = inspected
    value = json.loads((root / "inspection-catalog.json").read_bytes())
    entry = value["entries"][0]
    paper = pin(root, "paper.xml")
    entry["input"] = paper
    entry["inspection"]["representation_sha256s"] = [paper["sha256"]]
    entry["canonical_evidence"]["snapshot_sha256"] = paper["sha256"]
    next(e for e in review["evidence"] if e["evidence_id"] == "annotation")["snapshot_sha256"] = (
        paper["sha256"]
    )
    store_catalog(inspected, value)
    with pytest.raises(ReviewError, match="paper representation or identifier"):
        validate(inspected)


def test_known_alternate_paper_representation_hash_refuses(inspected):
    frozen = freeze(inspected)
    rawpin = next(
        e for e in inspected[1]["source"]["inputs"] if e["path"] == "context/annotation.txt"
    )
    frozen["anchors"]["inspection"]["paper_exclusions"]["sha256s"].append(rawpin["sha256"])
    frozen["expected_anchors_sha256"] = sha(encode(frozen["anchors"]))
    with pytest.raises(ReviewError, match="paper representation or identifier"):
        validate(inspected, frozen)


@pytest.mark.parametrize("damage", ["missing", "duplicate", "overlap", "extra_classification"])
def test_proof_context_union_is_complete_and_disjoint(inspected, damage):
    value = json.loads((inspected[0] / "inspection-catalog.json").read_bytes())
    if damage == "missing":
        value["entries"] = []
    elif damage == "duplicate":
        value["entries"].append(deepcopy(value["entries"][0]))
    elif damage == "overlap":
        value["entries"][0]["evidence_id"] = "paper"
    store_catalog(inspected, value)
    frozen = freeze(inspected)
    if damage == "extra_classification":
        frozen["anchors"]["inspection"]["sources"]["invented"] = deepcopy(
            frozen["anchors"]["inspection"]["sources"]["annotation"]
        )
        frozen["expected_anchors_sha256"] = sha(encode(frozen["anchors"]))
    with pytest.raises(ReviewError, match="ID sets must be disjoint and complete"):
        validate(inspected, frozen)


@pytest.mark.parametrize("field", ["support", "summary", "reference", "snapshot_sha256"])
def test_context_preserves_exact_original_canonical_fields(inspected, field):
    value = json.loads((inspected[0] / "inspection-catalog.json").read_bytes())
    value["entries"][0]["canonical_evidence"][field] = "changed"
    store_catalog(inspected, value)
    with pytest.raises(ReviewError, match="preserve exact canonical"):
        validate(inspected)


@pytest.mark.parametrize("field", ["axes", "dimensions", "finding_ids"])
def test_context_cannot_hide_axis_dimension_or_finding_links(inspected, field):
    value = json.loads((inspected[0] / "inspection-catalog.json").read_bytes())
    value["entries"][0][field] = (
        ["invented"] if field == "finding_ids" else ({} if field == "dimensions" else [])
    )
    store_catalog(inspected, value)
    with pytest.raises(ReviewError, match="canonical applicability links"):
        validate(inspected)


def test_structured_finding_links_remain_visible(inspected):
    review = inspected[1]
    review["findings"].append(
        {
            "finding_id": "context-inspected",
            "issue_key": "fixture-context",
            "category": "evidence",
            "severity": "informational",
            "status": "open",
            "certainty": "confirmed",
            "title": "Fixture inspection recorded",
            "description": "Inspection is retained without physiological inference",
            "target_ids": [review["targets"][0]["target_id"]],
            "evidence_ids": ["annotation"],
            "ownership_note": "Synthetic fixture; no maintained scientific owner",
        }
    )
    value = json.loads((inspected[0] / "inspection-catalog.json").read_bytes())
    value["entries"][0]["finding_ids"] = ["context-inspected"]
    store_catalog(inspected, value)
    assert validate(inspected)["inspected_context_entries"] == 1


@pytest.mark.parametrize("kind", ["paper", "primary_source", "unknown_html"])
def test_unknown_or_paper_classification_refuses(inspected, kind):
    value = json.loads((inspected[0] / "inspection-catalog.json").read_bytes())
    value["entries"][0]["source_kind"] = kind
    store_catalog(inspected, value)
    with pytest.raises(ReviewError, match="Papers or unsupported"):
        validate(inspected)


@pytest.mark.parametrize(
    "damage",
    ["raw", "catalog", "review", "classification", "provenance", "adapter", "base_runtime"],
)
def test_independently_frozen_full_bindings_detect_drift(inspected, damage):
    frozen = freeze(inspected)
    if damage == "raw":
        (inspected[0] / "context/annotation.txt").write_bytes(b"changed")
    elif damage == "catalog":
        (inspected[0] / "inspection-catalog.json").write_bytes(b"{}")
    elif damage == "review":
        inspected[1]["summary"] = "changed full review"
    elif damage in {"classification", "provenance"}:
        source = frozen["anchors"]["inspection"]["sources"]["annotation"]
        source["source_kind" if damage == "classification" else "inspection_sha256"] = (
            "ontology" if damage == "classification" else "0" * 64
        )
        frozen["expected_anchors_sha256"] = sha(encode(frozen["anchors"]))
    else:
        key = "adapter_runtime" if damage == "adapter" else "runtime"
        frozen["anchors"][key]["components"][next(iter(frozen["anchors"][key]["components"]))] = (
            "0" * 64
        )
        frozen["anchors"][key + "_sha256"] = sha(encode(frozen["anchors"][key]))
        frozen["expected_anchors_sha256"] = sha(encode(frozen["anchors"]))
    with pytest.raises(ReviewError):
        validate(inspected, frozen)


@pytest.mark.parametrize(
    "axis,category",
    [
        ("claim", "SUPPORTED_AS_STATED"),
        ("claim", "CONTRADICTED_AS_STATED"),
        ("literature", "SUPPORTS"),
        ("literature", "REFUTES"),
        ("literature", "PARTIAL"),
        ("source_fidelity", "CONTRADICTED"),
    ],
)
def test_nonpaper_labels_cannot_supply_missing_resolved_roles(inspected, axis, category):
    paper_context(inspected)
    legacy.category(inspected[1], axis, category)
    with pytest.raises(ReviewError):
        validate(inspected)


def test_context_cannot_replace_exact_object_capability(mixed):
    v3case.remove_old_dimension(mixed, "identity")
    v3case.add_category(mixed)
    catalog(
        mixed,
        [
            context(
                mixed,
                eid="object-inspection",
                kind="ontology",
                support="supports",
                axes=("object_node",),
            )
        ],
    )
    legacy.category(mixed[1], "object_node", "CORRECT")
    with pytest.raises(ReviewError, match="lacks exact supporting"):
        validate(mixed)


@pytest.mark.parametrize("category", ["UNAVAILABLE", "UNASSESSED", "NOT_APPLICABLE"])
def test_other_absence_categories_cannot_hide_inspected_papers(inspected, category):
    legacy.category(inspected[1], "literature", category)
    with pytest.raises(ReviewError, match="cannot conceal inspected"):
        validate(inspected)


def test_literal_dual_axis_rule_stays_unchanged(inspected):
    paper_context(inspected)
    next(p for p in inspected[2]["proofs"] if p["evidence_id"] == "paper")["axes"] = ["literature"]
    claim = v2case.assessment(inspected, "claim")
    claim["evidence_ids"] = [e for e in claim["evidence_ids"] if e != "paper"]
    for d in claim["dimensions"]:
        d["evidence_ids"] = [e for e in d["evidence_ids"] if e != "paper"]
    with pytest.raises(ReviewError, match="must bind both axes"):
        validate(inspected)


@pytest.mark.parametrize(
    "field,value", [("doi", "10.9999/wrong"), ("start", 99999), ("text_sha256", "0" * 64)]
)
def test_literal_identity_and_offsets_cannot_be_bypassed(inspected, field, value):
    next(p for p in inspected[2]["proofs"] if p["evidence_id"] == "paper")[field] = value
    with pytest.raises(ReviewError):
        validate(inspected)


def test_original_v3_refusal_and_runtime_are_unchanged(categorical):
    original_runtime = v3.runtime_manifest()
    paper_context(categorical)
    with pytest.raises(ReviewError, match="cannot conceal inspected"):
        v3case.validate(categorical)
    assert original_runtime == v3.runtime_manifest()


@pytest.mark.parametrize("alias", ["doi", "pmid", "pmcid", "pmcid_omitted", "distinct"])
def test_context_never_resets_source_wide_literal_alias_budget(inspected, alias):
    root, review, sidecar = inspected
    full, item = deepcopy(sidecar["proofs"][0]), deepcopy(review["evidence"][0])
    raw = (
        (root / "paper.xml")
        .read_text()
        .replace("<title-group>", '<article-id pub-id-type="pmid">456</article-id><title-group>')
    )
    paper = put(root, "paper.xml", raw.encode())
    bind_input(review, paper)
    full["input"] = paper
    item["snapshot_sha256"] = paper["sha256"]
    legacy.install_abstract(
        inspected,
        pmid="456" if alias == "pmid" else "789",
        doi="10.1234/fixture" if alias == "doi" else "",
        pmcid="PMC123" if alias.startswith("pmcid") else None,
        quote=" ".join("word" + str(i) for i in range(20)),
    )
    if alias == "pmcid_omitted":
        del sidecar["proofs"][0]["pmcid"]
    full["evidence_id"] = item["evidence_id"] = "full-paper"
    legacy.link_proof(inspected, full, item)
    if alias == "distinct":
        assert validate(inspected)["verified_quotes"] == 3
    else:
        with pytest.raises(ReviewError, match="25-word excerpt per source"):
            validate(inspected)


def test_no_save_entrypoint_is_added():
    assert not hasattr(module, "save_occurrence_review")

"""Offline category-profile integration in synthetic roots; issues220/228/267.

Paper literals and all original fields remain required. Synthetic SAVE exercises
the unchanged shared append-only writer, never a live case or admitted profile.
"""
from __future__ import annotations

import json
import subprocess
from copy import deepcopy

import pytest
import test_authority_category_witness_composition as factory
import test_occurrence_review as legacy
import test_occurrence_review_v2 as prior
from kg_microbe_reviews import ReviewError, read_review

from edgemech import authority_category_witness_composition as category
from edgemech import authority_witness_composition as composition
from edgemech import occurrence_review as literal
from edgemech import occurrence_review_v2 as v2
from edgemech import occurrence_review_v3 as module

case, mixed = prior.case, prior.mixed
encode, sha, put, pin, bind_input = prior.encode, prior.sha, prior.put, prior.pin, prior.bind_input


def add_category(case, *, disposition="QUALIFIED_EXACT", support="supports", suffix=""):
    root, review, sidecar = case
    eid = "category" + suffix
    scope = {"QUALIFIED_EXACT": "exact", "CONTEXT_ONLY": "context", "PARTIAL": "partial"}[disposition]
    args = factory.category_inputs(prior.original(case), scope=scope, support=support, evidence_id=eid)
    prepared = category.prepare_biolink_category_witness(**args)
    endpoint_args = factory.endpoint_inputs(prior.original(case)) if disposition == "QUALIFIED_EXACT" else None
    prefix = "category/" + eid
    def save(name, value):
        item = put(root, prefix + "." + name, value)
        bind_input(review, item)
        return item
    endpoint_proof = None
    if endpoint_args:
        endpoint_proof = {
            "input": save("endpoint.obo", endpoint_args["authority_raw"]),
            "binding": save("endpoint.binding.json", endpoint_args["binding_registration_raw"]),
            "definition": save("endpoint.definition.json", endpoint_args["definition_registration_raw"]),
            "qualification": save("endpoint.qualification.json", endpoint_args["qualification_registration_raw"]),
            "candidate": endpoint_args["binding_sidecar"]}
        fact_policy = json.loads((root / "policy.json").read_bytes())
        record = json.loads(endpoint_args["qualification_registration_raw"])
        entry = {"registration_id": record["registration_id"], "sha256": endpoint_proof["qualification"]["sha256"]}
        if entry not in fact_policy["registrations"]:
            fact_policy["registrations"].append(entry)
        bind_input(review, put(root, "policy.json", fact_policy))
        # The qualification result binds the actual combined caller policy,
        # including its other synthetic endpoint registrations.
        endpoint_args.update(policy_raw=encode(fact_policy), expected_policy_sha256=sha(encode(fact_policy)))
    endpoint = composition.compose_authority_witness(**endpoint_args) if endpoint_args else None
    registration, policy = factory.records(prepared, endpoint, disposition=disposition, support=support)
    registration["registration_id"] = "qualified-" + eid
    manifest = json.loads(args["prefix_context_raw"])
    proof = {"evidence_id": eid, "kind": module.CATEGORY_STRUCTURED,
             "input": save("model.json", args["authority_raw"]),
             "prefix_context": save("prefix-context.json", args["prefix_context_raw"]),
             "prefix_maps": [{"name": entry["name"], "input": save(entry["name"] + ".jsonld", raw)}
                             for entry, raw in zip(manifest["maps"], args["prefix_map_bytes"], strict=True)],
             "binding": save("binding.json", args["binding_registration_raw"]),
             "use": save("use.json", args["evidence_use_raw"]),
             "qualification": save("qualification.json", registration),
             "fact_descriptor": args["fact_descriptor"], "definition_descriptor": args["definition_descriptor"],
             "explanation": args["explanation"], "endpoint": endpoint_proof}
    sidecar["proofs"].append(proof)
    use = prepared["evidence_use"]
    review["evidence"].append({"evidence_id": eid, "kind": "authority", "reference": use["reference"],
                               "locator": use["locator"], "accessed_at": "2000-01-01T00:00:00Z",
                               "support": support, "summary": args["explanation"]["text"],
                               "snapshot_sha256": sha(args["authority_raw"])})
    assessment = prior.assessment(case, "object_node")
    assessment["evidence_ids"].append(eid)
    for dimension in assessment["dimensions"]:
        dimension["evidence_ids"].append(eid)
    policy_path = root / "category-policy.json"
    if policy_path.exists():
        policy = json.loads(policy_path.read_bytes())
    policy["registrations"].append({"registration_id": registration["registration_id"],
                                     "sha256": proof["qualification"]["sha256"]})
    bind_input(review, put(root, "category-policy.json", policy))
    review["skill"] = sidecar["profile"] = module.PROFILE
    return proof


def freeze(case):
    anchors = prior.freeze(case)["anchors"]
    root = case[0]
    runtime, category_runtime = module.runtime_manifest(), category.runtime_manifest()
    anchors.update(profile=module.ANCHOR_PROFILE, runtime=runtime, runtime_sha256=sha(encode(runtime)),
                   category_qualification_policy=pin(root, "category-policy.json"),
                   category_composition_runtime=category_runtime,
                   category_composition_runtime_sha256=sha(encode(category_runtime)))
    for proof in case[2]["proofs"]:
        if proof["kind"] == module.CATEGORY_STRUCTURED:
            keys = ("kind", "input", "prefix_context", "prefix_maps", "binding", "use", "qualification", "endpoint")
            anchors["evidence"][proof["evidence_id"]] = {key: deepcopy(proof[key]) for key in keys}
    return {"anchors": anchors, "expected_anchors_sha256": sha(encode(anchors))}


def validate(case, frozen=None):
    return module.validate_occurrence_review(case[0], case[1], "packet.json", "proofs.json",
                                             **(freeze(case) if frozen is None else frozen))


def remove_old_dimension(case, dimension):
    root, review, sidecar = case
    proof = next(p for p in sidecar["proofs"] if p["evidence_id"] == "authority-object")
    registration = json.loads((root / proof["qualification"]["path"]).read_bytes())
    registration["coverage"] = [x for x in registration["coverage"] if x["dimension"] != dimension]
    proof["qualification"] = put(root, proof["qualification"]["path"], registration)
    bind_input(review, proof["qualification"])
    prior.policy_for(case)


@pytest.fixture
def categorical(mixed):
    remove_old_dimension(mixed, "category_fit")
    add_category(mixed)
    return mixed


def test_category_and_paper_actual_replays_keep_distinct_counts(categorical):
    result = validate(categorical)
    assert len(result["assessments"]) == 6 and result["verified_quotes"] == 2
    assert result["verified_category_fact_replays"] == result["verified_category_definition_replays"] == 1
    assert result["verified_structural_facts"] == result["verified_definition_replays"] == 4
    assert result["authority_candidates"]["category"]["binding"]["entity"] != "biolink:BiologicalProcess"
    assert not result["native_profile_admitted"] and not result["scientific_approval"]
    assert result["kg_admissions"] == result["calibration_credit"] == result["production_credit"] == 0


def test_actual_category_fit_can_complete_only_its_object_modeling_dimension(categorical):
    legacy.category(categorical[1], "object_node", "CORRECT")
    assert validate(categorical)["assessments"]["object_node"] == "CORRECT"


@pytest.mark.parametrize("missing", ["identity", "label", "rank_or_type", "authority_version"])
def test_category_cannot_replace_other_object_capabilities(mixed, missing):
    remove_old_dimension(mixed, missing)
    add_category(mixed)
    legacy.category(mixed[1], "object_node", "CORRECT")
    with pytest.raises(ReviewError, match="lacks exact supporting"):
        validate(mixed)


@pytest.mark.parametrize("scope,support", [("CONTEXT_ONLY", "context_only"), ("PARTIAL", "partial")])
def test_nonexact_category_keeps_modeling_unresolved(mixed, scope, support):
    remove_old_dimension(mixed, "category_fit")
    add_category(mixed, disposition=scope, support=support)
    assert validate(mixed)["assessments"]["object_node"] == "UNRESOLVED"
    legacy.category(mixed[1], "object_node", "CORRECT")
    with pytest.raises(ReviewError, match="lacks exact supporting"):
        validate(mixed)


def test_opposing_exact_category_cells_require_unresolved(categorical):
    add_category(categorical, support="refutes", suffix="-adverse")
    assert validate(categorical)["assessments"]["object_node"] == "UNRESOLVED"
    for judgment in ("CORRECT", "INCORRECT"):
        legacy.category(categorical[1], "object_node", judgment)
        with pytest.raises(ReviewError, match="Opposing exact"):
            validate(categorical)


def test_category_cannot_resolve_relation_predicate_or_claim(categorical):
    assessment = prior.assessment(categorical, "relation")
    assessment["evidence_ids"].append("category")
    with pytest.raises(ReviewError, match="another axis"):
        validate(categorical)


def test_applicable_category_context_cannot_be_omitted_from_dimension(categorical):
    prior.dimensions(categorical, "object_node")["category_fit"]["evidence_ids"].remove("category")
    with pytest.raises(ReviewError, match="omits applicable"):
        validate(categorical)


@pytest.mark.parametrize("key", ["category_qualification_policy", "category_composition_runtime",
                                "category_composition_runtime_sha256", "protocol", "review_sha256"])
def test_closed_independent_anchors_cannot_be_missing(categorical, key):
    frozen = freeze(categorical)
    del frozen["anchors"][key]
    frozen["expected_anchors_sha256"] = sha(encode(frozen["anchors"]))
    with pytest.raises(ReviewError, match="closed caller anchors"):
        validate(categorical, frozen)


@pytest.mark.parametrize("part", ["model.json", "obo_context.jsonld", "endpoint.obo", "binding.json", "use.json"])
def test_actual_input_drift_refuses_even_when_stored_outside_packet(categorical, part):
    frozen = freeze(categorical)
    path = categorical[0] / ("category/category." + part)
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ReviewError):
        validate(categorical, frozen)


@pytest.mark.parametrize("adapter", ["jats", "abstract"])
def test_literal_paths_still_validate_exact_offsets(categorical, adapter):
    if adapter == "abstract":
        legacy.install_abstract(categorical)
    assert validate(categorical)["verified_quotes"] == 2
    categorical[2]["proofs"][0]["start"] = 9999
    with pytest.raises(ReviewError):
        validate(categorical)


def test_structural_category_cannot_claim_a_quote(categorical):
    next(e for e in categorical[1]["evidence"] if e["evidence_id"] == "category")["quote"] = "Invented literal"
    with pytest.raises(ReviewError, match="literal quote"):
        validate(categorical)


def test_v1_and_v2_reject_separate_category_profile(categorical):
    with pytest.raises(ReviewError):
        literal.validate_occurrence_review(categorical[0], categorical[1], "packet.json", "proofs.json")
    with pytest.raises(ReviewError):
        v2.validate_occurrence_review(categorical[0], categorical[1], "packet.json", "proofs.json", **freeze(categorical))


@pytest.mark.parametrize("alias", ["doi", "pmid", "pmcid", "pmcid_omitted", "distinct"])
def test_category_never_resets_source_wide_literal_alias_budget(categorical, alias):
    root, review, sidecar = categorical
    full, item = deepcopy(sidecar["proofs"][0]), deepcopy(review["evidence"][0])
    raw = (root / "paper.xml").read_text().replace(
        "<title-group>", '<article-id pub-id-type="pmid">456</article-id><title-group>')
    paper = put(root, "paper.xml", raw.encode())
    bind_input(review, paper)
    full["input"] = paper
    item["snapshot_sha256"] = paper["sha256"]
    legacy.install_abstract(categorical, pmid="456" if alias == "pmid" else "789",
                            doi="10.1234/fixture" if alias == "doi" else "",
                            pmcid="PMC123" if alias.startswith("pmcid") else None,
                            quote=" ".join("word" + str(i) for i in range(20)))
    if alias == "pmcid_omitted":
        del sidecar["proofs"][0]["pmcid"]
    full["evidence_id"] = item["evidence_id"] = "full-paper"
    legacy.link_proof(categorical, full, item)
    if alias == "distinct":
        assert validate(categorical)["verified_quotes"] == 3
    else:
        with pytest.raises(ReviewError, match="25-word excerpt per source"):
            validate(categorical)


def test_shared_synthetic_save_check_distinct_pair_and_no_overwrite(categorical):
    root, review, _ = categorical
    subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "remote", "add", "origin", "https://github.com/CultureBotAI/EdgeMech.git"],
                   check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "-c", "user.name=Synthetic", "-c", "user.email=synthetic@example.invalid",
                    "commit", "--allow-empty", "-qm", "Synthetic baseline"], check=True, capture_output=True)
    review["source"]["git_revision"] = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    frozen = freeze(categorical)
    first = module.save_occurrence_review(root, review, "packet.json", "proofs.json", **frozen)
    path = root / first["review"]
    before = (path.read_bytes(), path.with_name("review.md").read_bytes())
    assert all(before) and read_review(root, first["review"]) == review
    with pytest.raises(ReviewError, match="already exists"):
        module.save_occurrence_review(root, review, "packet.json", "proofs.json", **frozen)
    second = deepcopy(review)
    second.update(review_id="20000101T000001Z-category-second", finished_at="2000-01-01T00:00:01Z")
    new_anchors = deepcopy(frozen["anchors"])
    new_anchors["review_sha256"] = sha(encode(second))
    new_frozen = {"anchors": new_anchors, "expected_anchors_sha256": sha(encode(new_anchors))}
    saved = module.save_occurrence_review(root, second, "packet.json", "proofs.json", **new_frozen)
    assert saved["review"] != first["review"] and read_review(root, saved["review"]) == second
    assert module.check_occurrence_review(root, saved["review"], "packet.json", "proofs.json", **new_frozen)["verified_quotes"] == 2
    assert module.check_occurrence_review(root, first["review"], "packet.json", "proofs.json", **frozen)["verified_quotes"] == 2
    assert (path.read_bytes(), path.with_name("review.md").read_bytes()) == before

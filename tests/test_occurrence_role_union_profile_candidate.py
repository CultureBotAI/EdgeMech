"""Private synthetic profile threading and refusal controls; no retained case or source."""

import importlib.util
import json
import sys
from copy import deepcopy
from pathlib import Path

import pytest
import test_authority_role_definition_candidate as rolecase
import test_authority_role_union_contract_candidate as unioncase
import test_m5_review_authoring_v4 as authorcase
import test_occurrence_profile as localcase
import test_occurrence_review_v2 as v2case
import test_occurrence_review_v4 as v4case
import test_scientific_review_binding_20261201 as packagecase
from kg_microbe_reviews import ReviewError

from edgemech import authority_role_union_witness_composition as union
from edgemech import occurrence_profile as local
from edgemech import occurrence_review_v3 as v3
from edgemech import occurrence_review_v4 as v4

ROOT = Path(__file__).resolve().parents[1]
case, mixed, categorical = localcase.case, v4case.mixed, v4case.categorical
encode, sha, put, pin, bind_input = (
    v2case.encode,
    v2case.sha,
    v2case.put,
    v2case.pin,
    v2case.bind_input,
)


def add_union(case):
    root, review, sidecar = case
    value = unioncase.case.__wrapped__()
    value["original"] = v2case.original(case)
    value["binding"]["packet_binding"] = v3.closure.derive_source_binding(**value["original"])
    value["binding"]["evidence_id"] = "union-relation"
    rolecase.repin(value)
    args = unioncase.preparation(value, scope="context", support="context_only")
    prepared = union.prepare_role_witness(**args)
    reg, policy = unioncase.records(prepared, disposition="CONTEXT_ONLY")
    for coverage in reg["coverage"]:
        coverage["assertion_scope"] = v2case.SCOPE
    policy["protocol_id"] = "synthetic-198-unregistered"

    def save(name, raw):
        p = put(root, "union/" + name, raw)
        bind_input(review, p)
        return p

    paths = {
        key: save(name, args[arg])
        for key, name, arg in (
            ("input", "definition.xml", "definition_source_raw"),
            ("bridge", "bridge.json", "bridge_raw"),
            ("binding", "binding.json", "role_binding_raw"),
            ("role_policy", "role-policy.json", "role_policy_raw"),
            ("use", "use.json", "evidence_use_raw"),
        )
    }
    paths["qualification"] = save("qualification.json", reg)
    policy["registrations"] = [
        {"registration_id": reg["registration_id"], "sha256": paths["qualification"]["sha256"]}
    ]
    save("qualification-policy.json", policy)
    proof = {
        "kind": v3.UNION_ROLE_STRUCTURED,
        "evidence_id": "union-relation",
        **paths,
        "explanation": deepcopy(value["explanation"]),
    }
    sidecar["proofs"].append(proof)
    use = prepared["evidence_use"]
    review["evidence"].append(
        {
            "evidence_id": "union-relation",
            "kind": "authority",
            "reference": use["reference"],
            "locator": use["locator"],
            "accessed_at": "2000-01-01T00:00:00Z",
            "support": use["support"],
            "summary": value["explanation"]["text"],
            "snapshot_sha256": paths["input"]["sha256"],
        }
    )
    for assessment in review["assessments"]:
        dims = {x["name"]: x for x in assessment["dimensions"]}
        if dims["axis"]["value"] in use["axes"]:
            assessment["evidence_ids"] = [*assessment["evidence_ids"], "union-relation"]
            for dim in dims.values():
                dim["evidence_ids"] = [*dim["evidence_ids"], "union-relation"]


@pytest.fixture
def inspected(categorical):
    v4case.catalog(categorical, [v4case.context(categorical)])
    add_union(categorical)
    return categorical


def union_anchors(case):
    root, review, sidecar = case
    review["skill"] = sidecar["profile"] = v4.UNION_PROFILE
    anchors = v4case.freeze(case)["anchors"]
    runtime = v3.runtime_manifest(review_profile=v3.UNION_PROFILE)
    extension = v4.runtime_manifest(review_profile=v4.UNION_PROFILE)
    role = union.runtime_manifest()
    anchors.update(
        profile=v4.UNION_ANCHOR_PROFILE,
        runtime=runtime,
        runtime_sha256=sha(encode(runtime)),
        adapter_runtime=extension,
        adapter_runtime_sha256=sha(encode(extension)),
        role_union_qualification_policy=pin(root, "union/qualification-policy.json"),
        role_union_composition_runtime=role,
        role_union_composition_runtime_sha256=sha(encode(role)),
    )
    for proof in sidecar["proofs"]:
        if proof["kind"] == v3.UNION_ROLE_STRUCTURED:
            anchors["evidence"][proof["evidence_id"]] = {
                k: deepcopy(proof[k])
                for k in (
                    "kind",
                    "input",
                    "bridge",
                    "binding",
                    "role_policy",
                    "use",
                    "qualification",
                )
            }
    return {"anchors": anchors, "expected_anchors_sha256": sha(encode(anchors))}


def validate(case, frozen=None):
    return v4.validate_occurrence_review(
        case[0],
        case[1],
        "packet.json",
        "proofs.json",
        **(union_anchors(case) if frozen is None else frozen),
        review_profile=v4.UNION_PROFILE,
    )


def test_union_route_full_replay_context_not_capability(inspected):
    before = deepcopy(inspected[1]["assessments"])
    result = validate(inspected)
    assert len(result["assessments"]) == 6
    assert result["verified_role_definition_replays"] == 1
    witness = result["authority_candidates"]["union-relation"]
    assert witness["qualification"]["eligible_coverage"] == []
    assert witness["qualification"]["context_coverage"]
    assert (
        witness["candidate_replay"]["definition_replay"]["profile"]
        == union.role.legacy.UNION_CONTEXT_PROFILE
    )
    assert inspected[1]["assessments"] == before
    assert result["profile"] == v4.UNION_PROFILE
    assert all(result[k] is False for k in local.FALSE_FIELDS)
    assert all(result[k] == 0 for k in local.ZERO_FIELDS)


def test_local_explicit_validate_no_save(inspected):
    frozen = union_anchors(inspected)
    root, review, _ = inspected
    runtime = sha(encode(local.runtime_manifest(review_profile=v4.UNION_PROFILE)))
    reg = {
        "profile": local.UNION_REGISTRATION_PROFILE,
        "registration_id": "synthetic-union-validate",
        "review_profile": v4.UNION_PROFILE,
        "root": str(root),
        "git_head": None,
        "repository": review["repository"],
        "review_sha256": sha(encode(review)),
        "anchors_sha256": frozen["expected_anchors_sha256"],
        "runtime_sha256": runtime,
        "protocol": frozen["anchors"]["protocol"],
        "protocol_id": frozen["anchors"]["protocol_id"],
        "actions": ["validate"],
        "storage_authorization": None,
    }
    kwargs = {
        **frozen,
        "registration": reg,
        "expected_registration_sha256": sha(encode(reg)),
        "expected_runtime_sha256": runtime,
        "review_profile": v4.UNION_PROFILE,
    }
    result = local.execute(
        "validate",
        root,
        review,
        "packet.json",
        "proofs.json",
        attempt_dir=root.parent / "one-validate",
        **kwargs,
    )
    assert (
        result["v4_validation_calls_attempted"] == 1 and result["shared_save_calls_attempted"] == 0
    )
    assert result["profile"] == local.UNION_PROFILE
    assert not (root / "reviews").exists()
    with pytest.raises(ReviewError, match="not explicitly permitted"):
        local.execute(
            "save",
            root,
            review,
            "packet.json",
            "proofs.json",
            attempt_dir=root.parent / "refused-save",
            **kwargs,
        )


@pytest.mark.parametrize(
    "damage",
    [
        "legacy_profile",
        "missing_anchor",
        "wrong_policy",
        "legacy_kind",
        "bad_runtime",
        "flattened_inner",
        "context_credit",
    ],
)
def test_exact_family_and_whole_replay_refusals(inspected, damage):
    frozen = union_anchors(inspected)
    anchors = frozen["anchors"]
    proof = inspected[2]["proofs"][-1]
    if damage == "legacy_profile":
        with pytest.raises(ReviewError, match="closed"):
            v4.validate_occurrence_review(
                inspected[0], inspected[1], "packet.json", "proofs.json", **frozen
            )
        return
    if damage == "missing_anchor":
        del anchors["role_union_qualification_policy"]
    elif damage == "wrong_policy":
        anchors["role_union_qualification_policy"] = anchors["role_qualification_policy"]
    elif damage == "bad_runtime":
        anchors["runtime"]["components"]["role_union/role_composition"] = "0" * 64
        anchors["runtime_sha256"] = sha(encode(anchors["runtime"]))
    elif damage == "context_credit":
        catalog = json.loads((inspected[0] / "inspection-catalog.json").read_bytes())
        catalog["entries"][0]["eligibility"] = "proof"
        v4case.store_catalog(inspected, catalog)
        frozen = union_anchors(inspected)
        anchors = frozen["anchors"]
    else:
        if damage == "legacy_kind":
            proof["kind"] = v3.ROLE_STRUCTURED
        else:
            binding = json.loads((inspected[0] / proof["binding"]["path"]).read_bytes())
            binding["definition_replay"]["direct_restrictive_expressions"]["domain"] = []
            proof["binding"] = put(inspected[0], proof["binding"]["path"], binding)
            bind_input(inspected[1], proof["binding"])
        frozen = union_anchors(inspected)
        anchors = frozen["anchors"]
    frozen["expected_anchors_sha256"] = sha(encode(anchors))
    with pytest.raises((ReviewError, ValueError)):
        validate(inspected, frozen)


def test_runtime_namespace_and_environment_guard(monkeypatch):
    old = v3.runtime_manifest()
    new = v3.runtime_manifest(review_profile=v3.UNION_PROFILE)
    assert {k: v for k, v in new["components"].items() if not k.startswith("role_union/")} == old[
        "components"
    ]
    for key in (
        "role_composition",
        "role_definition_replay",
        "shared_role_qualification",
        "shared_role_qualification_schema",
    ):
        assert key in new["components"] and "role_union/" + key in new["components"]
    actual = union.runtime_manifest()
    actual["dependencies"]["injected"] = "different"
    monkeypatch.setattr(union, "runtime_manifest", lambda: actual)
    with pytest.raises(ReviewError, match="environment"):
        v3.runtime_manifest(review_profile=v3.UNION_PROFILE)


@pytest.mark.parametrize("profile", ["automatic", "v4-union-pending", ""])
def test_unknown_runtime_profile_refused(profile):
    with pytest.raises(ReviewError):
        local.runtime_manifest(review_profile=profile)


@pytest.fixture
def binding_module():
    sys.path.insert(0, str(ROOT / "scripts/adhoc"))
    import scientific_review_binding_20261201 as binding

    return binding


@pytest.fixture
def author():
    source = ROOT / "scripts/adhoc/author_m5_review_data_20261116.py"
    spec = importlib.util.spec_from_file_location("private_union_author", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


package = packagecase.package
authored = authorcase.authored


def upgrade_package(data):
    module, root = data["module"], data["root"]
    selected = v4.UNION_PROFILE
    runtime = module.runtime_manifest(review_profile=selected)
    static_runtime = v3.runtime_manifest(review_profile=v3.UNION_PROFILE)
    adapter_runtime = v4.runtime_manifest(review_profile=selected)
    union_runtime = union.runtime_manifest()
    extra = {
        "role_union_qualification_policy": pin(root, "union/qualification-policy.json"),
        "role_union_composition_runtime": union_runtime,
        "role_union_composition_runtime_sha256": sha(encode(union_runtime)),
    }
    for case in data["selector"]["cases"]:
        case["static_anchors"].update(
            **extra,
            runtime=static_runtime,
            runtime_sha256=sha(encode(static_runtime)),
            adapter_runtime=adapter_runtime,
            adapter_runtime_sha256=sha(encode(adapter_runtime)),
        )
        p = extra["role_union_qualification_policy"]
        case["primary_inputs"][p["path"]] = p["sha256"]
    data["selector"].update(
        schema=module.UNION_SCHEMA,
        review_profile=selected,
        runtime=runtime,
        runtime_sha256=module.digest(runtime),
    )
    data["binding"]["schema"] = module.UNION_CASE_SCHEMA
    data["anchors"].update(
        **data["selector"]["cases"][0]["static_anchors"], profile=v4.UNION_ANCHOR_PROFILE
    )
    for proof in data["sidecar"]["proofs"]:
        if proof["kind"] == v3.UNION_ROLE_STRUCTURED:
            data["anchors"]["evidence"][proof["evidence_id"]] = {
                k: deepcopy(proof[k])
                for k in (
                    "kind",
                    "input",
                    "bridge",
                    "binding",
                    "role_policy",
                    "use",
                    "qualification",
                )
            }
    data["registration"].update(
        profile=local.UNION_REGISTRATION_PROFILE,
        review_profile=selected,
        runtime_sha256=module.digest(runtime["local_actions"]),
    )
    packagecase.repin_selector(data)
    data["spec"]["review_profile"] = selected
    authorcase.repin_spec(data)


def test_actual_pending_author_then_external_binding_on_ten_selector(authored):
    upgrade_package(authored)
    receipt = authorcase.run(authored, review_profile=v4.UNION_PROFILE)
    data, module, root = authored, authored["module"], authored["root"]
    assert (
        receipt["whole_native_validation_calls"] == 0
        and receipt["review_profile"] == v4.UNION_PROFILE
    )
    data["review"] = json.loads((root / receipt["review"]["path"]).read_bytes())
    data["sidecar"] = json.loads((root / receipt["proofs"]["path"]).read_bytes())
    data["binding"]["proofs"] = receipt["proofs"]
    data["binding"]["authored_inputs"] = receipt["authored_inputs"]
    data["anchors"].update(
        proofs=receipt["proofs"],
        source_inputs=receipt["source_inputs"],
        review_sha256=module.digest(data["review"]),
    )
    data["anchors"]["inspection"]["catalog"] = receipt["inspection_catalog"]
    data["registration"].update(
        review_sha256=module.digest(data["review"]), anchors_sha256=module.digest(data["anchors"])
    )
    packagecase.controls(data)
    result = packagecase.run(data, review_profile=v4.UNION_PROFILE)
    assert result["validation"]["verified_role_definition_replays"] == 2
    assert result["evidence_mapping"]["union-relation"]["proof_verified"]
    assert result["evidence_mapping"]["annotation"]["eligibility"] == "none"
    assert result["canonical_persistence"] == "not_attempted"
    assert len(data["selector"]["cases"]) == 10
    assert data["review"]["assessments"] == data["spec"]["assessments"]


def test_author_and_selector_need_explicit_profile(authored):
    upgrade_package(authored)
    with pytest.raises(ValueError, match="profile"):
        authorcase.run(authored)


@pytest.mark.parametrize("missing", ["bridge", "role_policy", "input"])
def test_union_late_primary_insertion_refused(inspected, binding_module, missing):
    primary = {p["path"]: p["sha256"] for p in inspected[1]["source"]["inputs"]}
    proof = inspected[2]["proofs"][-1]
    del primary[proof[missing]["path"]]
    packet = json.loads((inspected[0] / "packet.json").read_bytes())
    with pytest.raises(ValueError, match="outside frozen primary"):
        binding_module._primary_sources(
            packet, inspected[2], primary, review_profile=v4.UNION_PROFILE
        )


def test_closed_counts_and_mapping_stay_exact(binding_module):
    assert len(v3.ANCHOR_FIELDS) == 19 and len(v3.ANCHOR_FIELDS | v3.UNION_ANCHORS) == 22
    assert len(v3.ANCHOR_FIELDS | v3.UNION_ANCHORS | v4.EXTRA_ANCHORS) == 25
    _, _, static, policies = binding_module.profile_fields(v4.UNION_PROFILE)
    assert len(static) == 18 and len(policies) == 5
    assert len(local.REGISTRATION_FIELDS) == 13 and len(binding_module.BINDING_FIELDS) == 14
    proof = {
        "evidence_id": "new-union",
        "kind": v3.UNION_ROLE_STRUCTURED,
        "input": {"path": "synthetic.xml", "sha256": "1" * 64},
    }
    review = {"evidence": [{"evidence_id": "new-union"}]}
    case = {"case_id": "case", "primary_inputs": {"synthetic.xml": "1" * 64}}
    manifest = {
        "files": [{"path": "synthetic.xml", "sha256": "1" * 64, "evidence_ids": []}],
        "cases": [{"case_id": "case", "evidence_ids": []}],
    }
    with pytest.raises(ValueError, match="absent original source ID"):
        binding_module._mapping(
            review, {"proofs": [proof]}, {"inspection_context": {}}, manifest, case
        )

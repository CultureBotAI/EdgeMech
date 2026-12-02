#!/usr/bin/env python3
"""Validate an independently bound v4 draft against a frozen scientific package.

Purpose/date: issue220 lifecycle preparation, 2026-12-01; provenance issue228.
Inputs: separately expected raw pins for the frozen execution selector, manifest,
and subsequently reviewed case binding. No expected trust is inferred from a
reviewer's submitted anchors. Outputs: an in-memory validation result and typed
source mappings. No writer, launcher, SAVE, seal, admission or legacy dispatch.
"""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import calibration_round_20261116 as rounds

from edgemech import occurrence_profile as local

SCHEMA = "edgemech-scientific-review-execution/v1"
CASE_SCHEMA = "edgemech-scientific-review-case-binding/v1"
UNION_SCHEMA = "edgemech-scientific-review-execution/role-union-v1-candidate"
UNION_CASE_SCHEMA = "edgemech-scientific-review-case-binding/role-union-v1-candidate"
HELPER = "scripts/adhoc/scientific_review_binding_20261201.py"
STATIC_FIELDS = {
    "protocol", "protocol_id", "policy", "role_qualification_policy",
    "category_qualification_policy", "runtime", "runtime_sha256",
    "composition_runtime", "composition_runtime_sha256", "role_composition_runtime",
    "role_composition_runtime_sha256", "category_composition_runtime",
    "category_composition_runtime_sha256", "adapter_runtime", "adapter_runtime_sha256",
}
POLICY_FIELDS = {"protocol", "policy", "role_qualification_policy", "category_qualification_policy"}
SELECTOR_FIELDS = {"schema", "review_profile", "runtime", "runtime_sha256", "reviewers", "cases"}
CASE_FIELDS = {
    "case_id", "occurrence_id", "packet", "static_anchors", "primary_inputs",
    "context_classifications", "paper_exclusions",
}
BINDING_FIELDS = {
    "schema", "selector", "manifest", "case_id", "packet", "reviewer", "review",
    "proofs", "anchors", "registration", "authored_inputs", "review_sha256",
    "anchors_sha256", "registration_sha256",
}


def closed(value, fields, label):
    rounds.require(type(value) is dict and set(value) == fields, "Invalid closed " + label)
    return value


def digest(value):
    return local._digest(local._canonical(value))


def relative(value):
    rounds.text(value, "relative path")
    path = Path(value)
    rounds.require(not path.is_absolute() and ".." not in path.parts
                   and str(path) == value and value != ".", "Noncanonical relative path")
    return value


def pin(value):
    closed(value, {"path", "sha256"}, "raw pin")
    relative(value["path"])
    local._hash(value["sha256"])
    return value


def input_map(value):
    rounds.require(type(value) is dict, "Input map must be an object")
    for path, sha in value.items():
        relative(path)
        local._hash(sha)
    return value


def profile_fields(review_profile):
    local.adapter.base_profile(review_profile)
    union = review_profile == local.adapter.UNION_PROFILE
    return (
        UNION_SCHEMA if union else SCHEMA,
        UNION_CASE_SCHEMA if union else CASE_SCHEMA,
        STATIC_FIELDS | (local.adapter.prior.UNION_ANCHORS if union else set()),
        POLICY_FIELDS | ({"role_union_qualification_policy"} if union else set()),
    )


def runtime_manifest(*, review_profile=local.adapter.PROFILE):
    return {
        "helper_sha256": local._digest(local.adapter.prior.composition._implementation_bytes(
            Path(__file__))),
        "local_actions": local.runtime_manifest(review_profile=review_profile),
    }


class Reader:
    """Bounded regular-file reads; all consumed pins are rechecked after replay."""

    def __init__(self, root):
        self.root = Path(root)
        rounds.require(self.root.is_absolute() and ".." not in self.root.parts,
                       "Exact absolute input root required")
        self.pins = {}

    def raw(self, value):
        pin(value)
        raw = rounds.input_bytes(self.root, value["path"])
        rounds.require(rounds.digest(raw) == value["sha256"], "Raw input pin differs")
        prior = self.pins.setdefault(value["path"], value["sha256"])
        rounds.require(prior == value["sha256"], "Input path rebound during validation")
        return raw

    def json(self, value):
        def invalid_constant(_value):
            raise ValueError("Nonfinite JSON constant")
        return json.loads(self.raw(value), object_pairs_hook=rounds.unique_object,
                          parse_constant=invalid_constant)

    def recheck(self):
        for path, sha in list(self.pins.items()):
            self.raw({"path": path, "sha256": sha})


def _selector(reader, selector_pin, manifest_pin, *, review_profile=local.adapter.PROFILE):
    schema, _, static_fields, policy_fields = profile_fields(review_profile)
    selector = closed(reader.json(selector_pin), SELECTOR_FIELDS, "execution selector")
    manifest = reader.json(manifest_pin)
    rounds.verify(reader.root, manifest_pin["path"])
    rounds.require(manifest.get("package_purpose") == "scientific_calibration_candidate",
                   "A scientific-purpose frozen package is required")
    rounds.require(selector["schema"] == schema
                   and selector["review_profile"] == review_profile,
                   "Unknown fixed scientific profile")
    files = {}
    for item in manifest["files"]:
        rounds.require(item["path"] not in files, "Duplicate frozen path")
        files[item["path"]] = item
    for item in (selector_pin, {"path": HELPER, "sha256": runtime_manifest(review_profile=review_profile)["helper_sha256"]}):
        rounds.require(item["path"] in files and files[item["path"]]["sha256"] == item["sha256"],
                       "Selector/consumer is not in the frozen runtime")
    local._hash(selector["runtime_sha256"])
    rounds.require(digest(selector["runtime"]) == selector["runtime_sha256"]
                   and selector["runtime"] == runtime_manifest(review_profile=review_profile), "Execution runtime differs")
    reviewers = closed(selector["reviewers"], {"reviewer-a", "reviewer-b"}, "reviewer namespaces")
    for value in reviewers.values():
        closed(value, {"workdir", "namespace"}, "reviewer declaration")
        relative(value["namespace"])
        workdir = Path(rounds.text(value["workdir"], "reviewer workdir"))
        rounds.require(workdir.is_absolute() and str(workdir) == value["workdir"]
                       and ".." not in workdir.parts, "Exact reviewer root required")
        rounds.require(Path(value["namespace"]).parts[0] == ".temp"
                       and len(Path(value["namespace"]).parts) > 1,
                       "Private reviewer namespace required")
    for key in ("namespace", "workdir"):
        left, right = (Path(value[key]) for value in reviewers.values())
        rounds.require(not left.is_relative_to(right) and not right.is_relative_to(left),
                       "Reviewer namespaces/roots overlap")
    original = {c["case_id"]: c for c in manifest["cases"]}
    cases = selector["cases"]
    rounds.require(type(cases) is list and len(cases) == len(original) == 10,
                   "Exactly ten original execution cases required")
    seen = set()
    for case in cases:
        closed(case, CASE_FIELDS, "execution case")
        cid = case["case_id"]
        rounds.require(type(cid) is str and cid in original and cid not in seen,
                       "Execution cases differ from original cohort")
        seen.add(cid)
        pin(case["packet"])
        rounds.require(case["packet"]["path"] == original[cid]["packet_path"]
                       and case["occurrence_id"] == original[cid]["occurrence_id"],
                       "Execution packet/case identity differs")
        primary = input_map(case["primary_inputs"])
        rounds.require(primary, "Empty frozen primary inputs")
        for path, sha in primary.items():
            rounds.require(path in files and files[path]["sha256"] == sha,
                           "Primary input is not frozen")
            source_ids = set(files[path].get("evidence_ids", []))
            rounds.require(not source_ids or source_ids & set(original[cid]["evidence_ids"]),
                           "Primary evidence belongs to another original case")
            rounds.require(path == case["packet"]["path"]
                           or path not in {c["packet_path"] for c in original.values()},
                           "Primary input contains another case packet")
            reader.raw({"path": path, "sha256": sha})
        static = closed(case["static_anchors"], static_fields, "static anchors")
        rounds.text(static["protocol_id"], "validation protocol ID")
        for item in [case["packet"], *(static[key] for key in policy_fields)]:
            pin(item)
            rounds.require(primary.get(item["path"]) == item["sha256"],
                           "Packet/policy is outside frozen primary inputs")
        classes = case["context_classifications"]
        rounds.require(type(classes) is list, "Context classifications must be a list")
        paths = set()
        for item in classes:
            closed(item, {"input", "source_kind", "source_review"}, "context classification")
            pin(item["input"])
            pin(item["source_review"])
            path = item["input"]["path"]
            rounds.require(path not in paths and primary.get(path) == item["input"]["sha256"]
                           and primary.get(item["source_review"]["path"])
                           == item["source_review"]["sha256"]
                           and item["source_kind"] in local.adapter.SOURCE_KINDS,
                           "Context classification lacks unique frozen nonpaper source")
            paths.add(path)
        exclusions = closed(case["paper_exclusions"], {"sha256s", "identifiers", "references"},
                            "paper exclusions")
        for key, values in exclusions.items():
            rounds.require(type(values) is list and all(type(v) is str and v for v in values)
                           and len(values) == len(set(values)), "Invalid paper exclusion list")
            if key == "sha256s":
                for sha in values:
                    local._hash(sha)
    return selector, manifest, files


def _mapping(review, sidecar, result, manifest, case):
    """Resolve all authored links without turning inspection context into proof."""
    by_input = {}
    for item in manifest["files"]:
        by_input[(item["path"], item["sha256"])] = set(item.get("evidence_ids", []))
    cases = {c["case_id"]: c for c in manifest["cases"]}
    allowed = set(cases[case["case_id"]]["evidence_ids"])
    evidence, contexts = {}, result["inspection_context"]
    for proof in sidecar["proofs"]:
        eid = proof["evidence_id"]
        rounds.require(eid not in evidence and eid not in contexts, "Proof/context IDs overlap")
        evidence[eid] = (proof, "proof")
    for eid, context in contexts.items():
        rounds.require(context["eligibility"] == "none" and context["proof_verified"] is False,
                       "Context gained proof capability")
        evidence[eid] = (context, "inspection_context")
    canonical_ids = [e["evidence_id"] for e in review["evidence"]]
    rounds.require(len(set(canonical_ids)) == len(canonical_ids)
                   and set(evidence) == set(canonical_ids), "Incomplete evidence mapping")
    output = {}
    for eid, (item, kind) in evidence.items():
        raw = item["input"]
        rounds.require(case["primary_inputs"].get(raw["path"]) == raw["sha256"],
                       "Evidence source is outside case primary inputs")
        choices = by_input.get((raw["path"], raw["sha256"]), set()) & allowed
        explicit = item.get("manifest_evidence_id")
        if explicit is not None:
            rounds.require(explicit in choices, "Explicit manifest evidence ID is unbound")
            selected = explicit
        elif eid in choices:
            selected = eid
        else:
            rounds.require(len(choices) == 1, "Ambiguous or absent original source ID")
            selected = next(iter(choices))
        output[eid] = {"manifest_evidence_id": selected, "input": deepcopy(raw),
                       "representation": kind, "proof_verified": kind == "proof"}
        if kind == "inspection_context":
            output[eid]["eligibility"] = "none"
    return output


def _primary_sources(packet, sidecar, primary, *, review_profile=local.adapter.PROFILE):
    """Raw evidence and interpretation sources cannot arrive through late artifacts."""
    required = list(packet["inputs"].values())
    for proof in sidecar["proofs"]:
        required.append(proof["input"])
        if proof["kind"] == local.adapter.prior.UNION_ROLE_STRUCTURED:
            rounds.require(review_profile == local.adapter.UNION_PROFILE,
                           "Union role requires explicit selector profile")
        if proof["kind"] in local.adapter.prior.role_kinds(local.adapter.base_profile(review_profile)):
            required.extend([proof["bridge"], proof["role_policy"]])
        elif proof["kind"] == local.adapter.prior.CATEGORY_STRUCTURED:
            required.append(proof["prefix_context"])
            required.extend(item["input"] for item in proof["prefix_maps"])
            if proof["endpoint"] is not None:
                required.append(proof["endpoint"]["input"])
    for item in required:
        pin(item)
        rounds.require(primary.get(item["path"]) == item["sha256"],
                       "Raw or interpretation source is outside frozen primary inputs")


def validate(root, *, selector_pin, manifest_pin, case_binding_pin, review_profile=local.adapter.PROFILE):
    """Require independently supplied expected pins; never create or approve them.

    The late binding must have been reviewed outside the author. This function
    proves equality and replays source checks; a supplied digest is not evidence
    that its issuer is independent. Existing lifecycle consumers are unchanged.
    """
    reader = Reader(root)
    selector, manifest, _ = _selector(reader, selector_pin, manifest_pin, review_profile=review_profile)
    binding = closed(reader.json(case_binding_pin), BINDING_FIELDS, "late case binding")
    rounds.require(binding["schema"] == profile_fields(review_profile)[1] and binding["selector"] == selector_pin
                   and binding["manifest"] == manifest_pin, "Late binding selects another package")
    selected = [c for c in selector["cases"] if c["case_id"] == binding["case_id"]]
    rounds.require(len(selected) == 1, "Late binding case is not in original cohort")
    case = selected[0]
    rounds.require(binding["packet"] == case["packet"], "Late packet differs")
    reviewer = closed(binding["reviewer"], {"slot", "id", "model", "session_id", "namespace",
                                           "historical_exposure"},
                      "actual reviewer identity")
    for value in reviewer.values():
        rounds.text(value, "reviewer identity field")
    rounds.require(reviewer["slot"] in selector["reviewers"]
                   and reviewer["namespace"] == selector["reviewers"][reviewer["slot"]]["namespace"]
                   and str(reader.root) == selector["reviewers"][reviewer["slot"]]["workdir"]
                   and reviewer["model"] not in {"unknown", "configured_default"},
                   "Reviewer namespace/model differs")
    return _replay_case(reader, selector["runtime"], selector_pin, manifest_pin,
                        case_binding_pin, binding, case, manifest, review_profile=review_profile)


def _replay_case(reader, expected_runtime, selector_pin, manifest_pin,
                 case_binding_pin, binding, case, manifest, *, review_profile=local.adapter.PROFILE):
    """Shared replay after a fixed stage has checked its own closed identity.

    The initial entrypoint above still admits exactly A/B. The separate
    adjudication entrypoint checks its own frozen stage and original context.
    This internal function neither chooses a role nor issues trusted inputs.
    """
    reviewer = binding["reviewer"]
    for key in ("review", "proofs", "anchors", "registration"):
        pin(binding[key])
        path = Path(binding[key]["path"])
        rounds.require(path.is_relative_to(reviewer["namespace"])
                       and path != Path(reviewer["namespace"]), "Case artifact escapes reviewer namespace")
    review, sidecar, anchors, registration = (
        reader.json(binding[key]) for key in ("review", "proofs", "anchors", "registration")
    )
    for key, value in (("review", review), ("anchors", anchors), ("registration", registration)):
        local._hash(binding[key + "_sha256"])
        rounds.require(digest(value) == binding[key + "_sha256"], "Late object digest differs")
    rounds.require(review["reviewer"].get("identity") == reviewer["id"]
                   and review["reviewer"].get("model") == reviewer["model"]
                   and review["reviewer"].get("kind") == "agent", "Canonical reviewer differs")
    for key, value in case["static_anchors"].items():
        rounds.require(anchors.get(key) == value, "Late static anchor differs: " + key)
    rounds.require(anchors.get("packet") == case["packet"] and anchors.get("proofs") == binding["proofs"],
                   "Late packet/proofs anchor differs")
    authored = input_map(binding["authored_inputs"])
    primary = case["primary_inputs"]
    rounds.require(not primary.keys() & authored.keys(), "Authored inputs replace frozen primary input")
    controls = {case_binding_pin["path"], binding["review"]["path"], binding["anchors"]["path"],
                binding["registration"]["path"]}
    rounds.require(not controls & (primary.keys() | authored.keys()),
                   "Review/trust controls cannot be cyclic source inputs")
    closure = primary | authored
    rounds.require(anchors.get("source_inputs") == closure, "Whole source closure differs")
    source_rows = review["source"]["inputs"]
    rounds.require(len(source_rows) == len({row["path"] for row in source_rows})
                   and {row["path"]: row["sha256"] for row in source_rows} == closure,
                   "Canonical source inputs are not the unique complete closure")
    rounds.require(closure.get(binding["proofs"]["path"]) == binding["proofs"]["sha256"],
                   "Authored proof sidecar is not in the closure")
    for path, sha in authored.items():
        rounds.require({"path": path, "sha256": sha} == manifest_pin
                       or (Path(path).is_relative_to(reviewer["namespace"])
                           and Path(path) != Path(reviewer["namespace"])),
                       "Authored input escapes reviewer namespace")
        reader.raw({"path": path, "sha256": sha})
    inspection = anchors["inspection"]
    rounds.require(inspection["paper_exclusions"] == case["paper_exclusions"],
                   "Late paper exclusions differ")
    classes = {c["input"]["path"]: c for c in case["context_classifications"]}
    for item in inspection["sources"].values():
        expected = classes.get(item["input"]["path"])
        rounds.require(expected is not None and item["input"] == expected["input"]
                       and item["source_kind"] == expected["source_kind"],
                       "Late context classification differs")
    catalog = reader.json(inspection["catalog"])
    for item in catalog["entries"]:
        expected = classes.get(item["input"]["path"])
        rounds.require(expected is not None
                       and item["inspection"]["source_review"] == expected["source_review"],
                       "Late context provenance differs")
    _primary_sources(reader.json(case["packet"]), sidecar, primary, review_profile=review_profile)
    rounds.require(registration["actions"] == ["validate"]
                   and registration["storage_authorization"] is None
                   and registration["git_head"] is not None,
                   "Foundation permits validation only")
    runtime_sha = digest(expected_runtime["local_actions"])
    local._authorize("validate", reader.root, review, anchors, registration,
                     binding["registration_sha256"], binding["anchors_sha256"], runtime_sha, review_profile=review_profile)
    result = local.adapter.validate_occurrence_review(
        reader.root, review, case["packet"]["path"], binding["proofs"]["path"],
        anchors=anchors, expected_anchors_sha256=binding["anchors_sha256"], review_profile=review_profile)
    local._result_limits(result, review_profile=review_profile)
    mapping = _mapping(review, sidecar, result, manifest, case)
    rounds.verify(reader.root, manifest_pin["path"])
    reader.recheck()
    rounds.require(expected_runtime == runtime_manifest(review_profile=review_profile), "Runtime changed during validation")
    local._authorize("validate", reader.root, review, anchors, registration,
                     binding["registration_sha256"], binding["anchors_sha256"], runtime_sha, review_profile=review_profile)
    return {"status": "TRUSTED_BINDING_REPLAYED_NOT_ADMITTED", "case_id": case["case_id"],
            "selector": deepcopy(selector_pin), "manifest": deepcopy(manifest_pin),
            "case_binding": deepcopy(case_binding_pin), "validation": result,
            "evidence_mapping": mapping, "scientific_approval": False,
            "calibration_credit": 0, "production_credit": 0,
            "canonical_persistence": "not_attempted"}

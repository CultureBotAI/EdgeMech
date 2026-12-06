"""Prospective nonpaper inspection context; not a registered native profile.

Issues220/228/267. Existing v3 replay and shared schemas stay unchanged. Catalog
classification is an independent caller input, not a biological capability.
There is deliberately no SAVE entrypoint in this candidate.
"""

from __future__ import annotations

import re
from copy import deepcopy
from pathlib import Path

from kg_microbe_reviews import ReviewError, read_review

from . import occurrence_review_v3 as prior

PROFILE = "edgemech-occurrence-review/v4-inspection-candidate"
ANCHOR_PROFILE = "edgemech-occurrence-v4-inspection-caller-anchors/v0"
CATALOG_PROFILE = "edgemech-inspection-context/v0-candidate"
RUNTIME_PROFILE = "edgemech-occurrence-v4-inspection-extension/v0"
UNION_PROFILE = "edgemech-occurrence-review/v4-inspection-role-union-candidate/v1"
UNION_ANCHOR_PROFILE = "edgemech-occurrence-v4-inspection-role-union-caller-anchors/v1-candidate"
UNION_RUNTIME_PROFILE = "edgemech-occurrence-v4-inspection-role-union-extension/v1-candidate"
NONPAPER_PROFILE = "edgemech-occurrence-review/v4-inspection-role-union-nonpaper-applicability-candidate/v1"
NONPAPER_ANCHOR_PROFILE = "edgemech-occurrence-v4-inspection-role-union-nonpaper-applicability-caller-anchors/v1-candidate"
NONPAPER_RUNTIME_PROFILE = "edgemech-occurrence-v4-inspection-role-union-nonpaper-applicability-extension/v1-candidate"
PROFILES = (PROFILE, UNION_PROFILE, NONPAPER_PROFILE)
UNION_PROFILES = (UNION_PROFILE, NONPAPER_PROFILE)
CONTEXT = "nonpaper_inspection_context"
EXTRA_ANCHORS = {"inspection", "adapter_runtime", "adapter_runtime_sha256"}
SOURCE_KINDS = {
    "source_record": "record_content",
    "prediction_database": "database",
    "genome_annotation": "database",
    "taxon_authority": "authority",
    "ontology": "authority",
}
ENTRY_FIELDS = {
    "evidence_id",
    "input",
    "source_kind",
    "canonical_evidence",
    "axes",
    "dimensions",
    "finding_ids",
    "inspection",
    "eligibility",
}
INSPECTION_FIELDS = {
    "origin",
    "identifiers",
    "representation_sha256s",
    "source_review",
    "inspected_extent",
    "observations",
    "inferences",
    "limitations",
    "exposure",
    "inspected_at",
    "inspection_time_basis",
}
_require, _closed, _canonical = prior._require, prior._closed, prior._canonical
_digest, _hash, _pin = prior._digest, prior._hash, prior._pin


def base_profile(review_profile):
    _require(review_profile in PROFILES, "Unknown fixed v4 review profile")
    return prior.UNION_PROFILE if review_profile in UNION_PROFILES else prior.PROFILE


def runtime_manifest(*, review_profile=PROFILE):
    """Adapter disk observation tied to the actual v3 observation, not attestation."""
    return {
        "profile": (NONPAPER_RUNTIME_PROFILE if review_profile == NONPAPER_PROFILE else
                    UNION_RUNTIME_PROFILE if base_profile(review_profile) == prior.UNION_PROFILE else RUNTIME_PROFILE),
        "base_runtime_sha256": _digest(_canonical(prior.runtime_manifest(review_profile=base_profile(review_profile)))),
        "components": {
            "inspection_adapter": _digest(prior.composition._implementation_bytes(Path(__file__)))
        },
    }


def _anchors(review, packet_path, proofs_path, anchors, expected_sha256, *, review_profile=PROFILE):
    union = base_profile(review_profile) == prior.UNION_PROFILE
    _hash(expected_sha256)
    _require(_digest(_canonical(anchors)) == expected_sha256, "Caller anchor digest differs")
    anchors = deepcopy(_closed(anchors, prior.ANCHOR_FIELDS | EXTRA_ANCHORS | (prior.UNION_ANCHORS if union else set()), "v4 anchors"))
    expected_profile = (NONPAPER_ANCHOR_PROFILE if review_profile == NONPAPER_PROFILE else
                        UNION_ANCHOR_PROFILE if union else ANCHOR_PROFILE)
    _require(anchors["profile"] == expected_profile, "Wrong inspection caller profile")
    # Full original review/source/runtime bindings are checked before constructing
    # any proof-only replay view. The derived v3 anchor digest is not a new trust
    # source: all its fields are contained in the externally pinned v4 anchors.
    base = {key: value for key, value in anchors.items() if key not in EXTRA_ANCHORS}
    base["profile"] = prior.UNION_ANCHOR_PROFILE if union else prior.ANCHOR_PROFILE
    prior._anchors(review, packet_path, proofs_path, base, _digest(_canonical(base)), review_profile=base_profile(review_profile))
    _hash(anchors["adapter_runtime_sha256"])
    _require(
        _digest(_canonical(anchors["adapter_runtime"])) == anchors["adapter_runtime_sha256"],
        "Adapter runtime digest differs",
    )
    _require(
        _canonical(runtime_manifest(review_profile=review_profile)) == _canonical(anchors["adapter_runtime"]),
        "Actual inspection adapter runtime differs",
    )
    _require(
        anchors["adapter_runtime"]["base_runtime_sha256"] == anchors["runtime_sha256"],
        "Adapter extension differs from anchored v3 runtime",
    )
    inspection = _closed(
        anchors["inspection"], {"catalog", "sources", "paper_exclusions"}, "inspection anchor"
    )
    _pin(inspection["catalog"])
    _require(
        type(inspection["sources"]) is dict, "Expected explicit context source classifications"
    )
    excluded = _closed(
        inspection["paper_exclusions"], {"sha256s", "identifiers", "references"}, "paper exclusions"
    )
    for key in excluded:
        _strings(excluded[key], "paper exclusion " + key, nonempty=False)
    for digest in excluded["sha256s"]:
        _hash(digest)
    return anchors


def _strings(value, label, *, nonempty=True):
    _require(type(value) is list and (value or not nonempty), "Expected explicit " + label)
    _require(
        all(type(x) is str and x.strip() for x in value) and len(value) == len(set(value)),
        "Invalid or duplicate " + label,
    )
    return value


def _paper_identity(value):
    # Recognize paper identifier forms, not arbitrary URL equivalences. URI bytes
    # remain part of the exact canonical/catalog and caller comparisons.
    folded = value.casefold().strip()
    return (
        re.search(r"(?:^|[/ :])10\.\d{4,9}/\S+", folded) is not None
        or re.search(r"(?:^|[/ :])(?:pmc\d+|pmid\s*:?\s*\d+)(?:$|[/ ?#])", folded) is not None
        or "pubmed.ncbi.nlm.nih.gov/" in folded
        or "europepmc.org/article/" in folded
        or "ncbi.nlm.nih.gov/pmc/articles/" in folded
    )


def _links(review, eid):
    axes, dimensions = [], {}
    for assessment in review["assessments"]:
        dims = {d["name"]: d for d in assessment.get("dimensions", [])}
        _require("axis" in dims, "Missing context assessment axis")
        axis = dims["axis"]["value"]
        if eid in assessment["evidence_ids"]:
            axes.append(axis)
            dimensions[axis] = sorted(name for name, d in dims.items() if eid in d["evidence_ids"])
    findings = sorted(f["finding_id"] for f in review["findings"] if eid in f["evidence_ids"])
    return sorted(axes), dimensions, findings


def _inspection_context(root, review, sidecar, inputs, trusted, oid, *, review_profile=PROFILE):
    base_profile(review_profile)
    _closed(
        sidecar, {"profile", "occurrence_id", "proofs", "inspection_catalog"}, "v4 proof envelope"
    )
    _require(
        sidecar["profile"] == review_profile and sidecar["occurrence_id"] == oid,
        "Wrong v4 profile or occurrence",
    )
    _require(type(sidecar["proofs"]) is list, "Proofs must be an explicit list")
    inspection = trusted["inspection"]
    _require(
        sidecar["inspection_catalog"] == inspection["catalog"], "Catalog differs from caller pin"
    )
    catalog = prior._load(prior._read(root, inspection["catalog"], inputs))
    _closed(
        catalog, {"profile", "occurrence_id", "assertion_scope", "entries"}, "inspection catalog"
    )
    _require(
        catalog["profile"] == CATALOG_PROFILE and catalog["occurrence_id"] == oid,
        "Wrong catalog profile or occurrence",
    )
    prior.literal._text(catalog["assertion_scope"], "catalog assertion scope")
    for assessment in review["assessments"]:
        dims = {d["name"]: d for d in assessment.get("dimensions", [])}
        _require(
            dims.get("scope", {}).get("value") == catalog["assertion_scope"],
            "Catalog narrows original assessment scope",
        )
        if dims.get("axis", {}).get("value") == "claim":
            _require(
                dims.get("assertion_scope", {}).get("value") == catalog["assertion_scope"],
                "Catalog changes original assertion",
            )
    _require(type(catalog["entries"]) is list, "Context entries must be explicit")
    evidence = {e["evidence_id"]: e for e in review["evidence"]}
    proof_ids = [p.get("evidence_id") for p in sidecar["proofs"] if type(p) is dict]
    context_ids = [e.get("evidence_id") for e in catalog["entries"] if type(e) is dict]
    _require(
        all(type(eid) is str for eid in proof_ids + context_ids)
        and len(proof_ids) == len(sidecar["proofs"]) == len(set(proof_ids))
        and len(context_ids) == len(catalog["entries"]) == len(set(context_ids))
        and not set(proof_ids) & set(context_ids)
        and set(proof_ids) | set(context_ids) == set(evidence)
        and set(proof_ids) == set(trusted["evidence"])
        and set(context_ids) == set(inspection["sources"]),
        "Proof/context/canonical/caller ID sets must be disjoint and complete",
    )
    excluded = inspection["paper_exclusions"]
    hashes, identifiers, references = (
        set(excluded["sha256s"]),
        set(excluded["identifiers"]),
        set(excluded["references"]),
    )
    for proof in sidecar["proofs"]:
        if proof.get("kind") in prior.literal.PAPER_KINDS:
            hashes.add(_pin(proof["input"])["sha256"])
            references.add(proof["reference"])
            identifiers.update(proof[k] for k in ("doi", "pmid", "pmcid") if k in proof)
    result = {}
    for entry in catalog["entries"]:
        _closed(entry, ENTRY_FIELDS, "nonpaper context entry")
        eid, item = entry["evidence_id"], evidence[entry["evidence_id"]]
        declared = _closed(
            inspection["sources"][eid],
            {"input", "source_kind", "inspection_sha256"},
            "caller context classification",
        )
        _require(
            entry["input"] == declared["input"] and entry["source_kind"] == declared["source_kind"],
            "Context source classification differs from caller",
        )
        _require(
            entry["source_kind"] in SOURCE_KINDS
            and item["kind"] == SOURCE_KINDS[entry["source_kind"]],
            "Papers or unsupported source kinds cannot enter nonpaper context",
        )
        _require(
            entry["canonical_evidence"] == item and "quote" not in item,
            "Context must preserve exact canonical evidence without a quote",
        )
        _require(entry["eligibility"] == "none", "Inspection context grants no capability")
        raw = prior._read(root, entry["input"], inputs)
        _require(item.get("snapshot_sha256") == _digest(raw), "Context raw snapshot differs")
        details = _closed(entry["inspection"], INSPECTION_FIELDS, "inspection provenance")
        _hash(declared["inspection_sha256"])
        _require(
            _digest(_canonical(details)) == declared["inspection_sha256"],
            "Inspection provenance differs from caller",
        )
        for key in ("origin", "inspected_extent", "exposure", "inspection_time_basis"):
            prior.literal._text(details[key], "inspection " + key)
        for key in ("observations", "inferences", "limitations"):
            _strings(details[key], "inspection " + key)
        _strings(details["identifiers"], "context identities", nonempty=False)
        _strings(details["representation_sha256s"], "context representation hashes")
        for digest in details["representation_sha256s"]:
            _hash(digest)
        _require(
            entry["input"]["sha256"] in details["representation_sha256s"],
            "Context representation omits actual input",
        )
        prior._read(root, _pin(details["source_review"]), inputs)
        # Unknown historical inspection time stays null, with a caller-pinned
        # basis. Retrieval/authoring time must never be substituted. Known times
        # reuse the shared UTC-Z, 1–6-digit contract; extra precision refuses
        # instead of being silently rounded by datetime.fromisoformat.
        if details["inspected_at"] is not None:
            try:
                observed = prior.record_review.timestamp(details["inspected_at"])
                finished = prior.record_review.timestamp(review["finished_at"])
            except ReviewError as error:
                raise ReviewError("Inspection timestamp: " + str(error)) from error
            _require(
                observed <= finished,
                "Inspection timestamp must be dated within the retained review",
            )
        identities = details["identifiers"]
        _require(
            not set(details["representation_sha256s"]) & hashes
            and not set(identities) & identifiers
            and item["reference"] not in references
            and not any(_paper_identity(x) for x in [item["reference"], *identities]),
            "Known paper representation or identifier cannot bypass literal proof",
        )
        axes, dimensions, findings = _links(review, eid)
        _require(
            entry["axes"] == axes
            and entry["dimensions"] == dimensions
            and entry["finding_ids"] == findings,
            "Inspection context omits or changes canonical applicability links",
        )
        _require(
            axes and set(axes) <= prior.literal.CATEGORIES.keys(),
            "Inspection context needs explicit valid axes",
        )
        result[eid] = {
            "kind": CONTEXT,
            "source_kind": entry["source_kind"],
            "axes": axes,
            "support": item["support"],
            "scope": "context",
            "input": deepcopy(entry["input"]),
            "eligibility": "none",
            "proof_verified": False,
        }
    return result


def _categorical(review, proofs, contexts, witnesses, oid, *, review_profile=PROFILE):
    """Small v3 reducer successor: context applicability is not proof eligibility."""
    records, axes = {**proofs, **contexts}, {}
    for assessment in review["assessments"]:
        dims = {item["name"]: item for item in assessment.get("dimensions", [])}
        _require({"axis", "category", "scope"} <= dims.keys(), "Missing categorical dimensions")
        axis, category = dims["axis"]["value"], dims["category"]["value"]
        _require(
            axis in prior.literal.CATEGORIES and axis not in axes,
            "Unknown or duplicate assessment axis",
        )
        _require(
            category in prior.literal.CATEGORIES[axis]
            and assessment["outcome"] == prior.literal.CATEGORIES[axis][category],
            "Category/outcome mismatch",
        )
        _require(
            assessment["target_ids"] == [oid] and prior.literal.DETAILS[axis] <= dims.keys(),
            "Missing original occurrence or modeling/scope dimensions",
        )
        _require(
            axis == "claim" or not {"assertion_basis", "report_witnesses"} & assessment.keys(),
            "Report assertion fields belong only to claim",
        )
        for dimension in dims.values():
            prior.literal._text(dimension["value"], "dimension explanation")
            _require(
                set(dimension["evidence_ids"]) <= set(assessment["evidence_ids"]),
                "Dimension evidence must belong to its assessment",
            )
        if category == "UNASSESSED":
            _require(
                review["completion"] != "completed", "Completed review contains unassessed axis"
            )
        linked = [records[eid] for eid in assessment["evidence_ids"]]
        eligible = [proofs[eid] for eid in assessment["evidence_ids"] if eid in proofs]
        _require(all(axis in p["axes"] for p in linked), "Evidence is bound to another axis")
        _require(
            set(assessment["evidence_ids"])
            == {eid for eid, p in records.items() if axis in p["axes"]},
            "Assessment omits applicable evidence or inspection context",
        )
        if axis == "claim":
            if assessment.get("assertion_basis", "independent") == "source_report":
                ids = {
                    eid
                    for key in (
                        "source_instance_evidence_ids",
                        "identity_evidence_ids",
                        "definition_evidence_ids",
                    )
                    for eid in assessment["report_witnesses"][key]
                }
                _require(
                    not ids & contexts.keys(),
                    "Inspection context cannot supply source-report roles",
                )
                roles = prior._report_roles(assessment, dims, records, witnesses, review_profile=base_profile(review_profile))
            else:
                _require(
                    all(p["kind"] != "packet" for p in eligible),
                    "Original packet is not independent claim evidence",
                )
                roles = {
                    p["support"]
                    for p in eligible
                    if p["kind"] in prior.literal.PAPER_KINDS and p["scope"] == "exact"
                }
            required = {
                "SUPPORTED_AS_STATED": {"supports"},
                "CONTRADICTED_AS_STATED": {"refutes"},
                "CONFLICTING_EVIDENCE": {"supports", "refutes"},
            }.get(category, set())
            _require(required <= roles, "Claim lacks exact eligible support/refutation")
            if category in {"SUPPORTED_AS_STATED", "CONTRADICTED_AS_STATED"}:
                _require(
                    not {"supports", "refutes"} <= roles,
                    "Opposing exact claim evidence requires conflict",
                )
        elif axis == "literature":
            _require(
                all(p["kind"] in prior.literal.PAPER_KINDS for p in eligible),
                "Literature requires literal paper proof",
            )
            roles = {p["support"] for p in eligible if p["scope"] == "exact"}
            required = {
                "SUPPORTS": {"supports"},
                "REFUTES": {"refutes"},
                "CONFLICTING": {"supports", "refutes"},
            }.get(category, set())
            _require(required <= roles, "Literature lacks exact-scope evidence")
            if category in {"SUPPORTS", "REFUTES"}:
                _require(
                    not {"supports", "refutes"} <= roles,
                    "Opposing exact literature requires conflict",
                )
            if category == "PARTIAL":
                _require(
                    any(p["support"] == "partial" for p in eligible),
                    "Partial paper evidence absent",
                )
            if category == "NO_MATCH":
                _require(
                    all(
                        p["scope"] == "context" and p["support"] in {"context_only", "unknown"}
                        for p in eligible
                    ),
                    "NO_MATCH permits only nondirectional context-scope literal papers",
                )
            if (
                category == "UNAVAILABLE" and review_profile in UNION_PROFILES
            ) or (
                category == "NOT_APPLICABLE" and review_profile == NONPAPER_PROFILE
            ):
                # Only the already replayed nonpaper partition can explain an
                # assessed publication-text coverage limit or, for the separately
                # versioned profile, applicability. An inspected paper, even
                # nondirectional or context-scope, cannot be concealed here.
                _require(
                    all(
                        eid in contexts
                        and eid not in proofs
                        and contexts[eid].get("kind") == CONTEXT
                        and contexts[eid].get("scope") == "context"
                        and contexts[eid].get("eligibility") == "none"
                        and contexts[eid].get("proof_verified") is False
                        for eid in assessment["evidence_ids"]
                    ),
                    ("Unavailable literature permits only replayed nonpaper context"
                     if category == "UNAVAILABLE" else
                     "Inapplicable literature permits only replayed nonpaper context"),
                )
            elif category in {"UNAVAILABLE", "NOT_APPLICABLE", "UNASSESSED"}:
                _require(
                    not linked, "Paper absence/inapplicability cannot conceal inspected evidence"
                )
        elif axis in prior.FIELDS:
            prior._model(assessment, dims, axis, category, records, witnesses)
        elif category in {"SUPPORTED", "CONTRADICTED"}:
            roles = {
                p["support"] for p in eligible if p["kind"] == "packet" and p["scope"] == "exact"
            }
            _require(
                not {"supports", "refutes"} <= roles,
                "Opposing source evidence requires NOT_ASSESSABLE",
            )
            _require(
                ("supports" if category == "SUPPORTED" else "refutes") in roles,
                "Source fidelity needs exact original-packet evidence",
            )
        axes[axis] = category
    _require(
        axes.keys() == prior.literal.CATEGORIES.keys(), "Every occurrence requires all six axes"
    )
    if review["verdict"] == "pass":
        _require(
            axes["claim"] == "SUPPORTED_AS_STATED"
            and all(axes[a] == "CORRECT" for a in prior.FIELDS),
            "Unqualified pass requires resolved claim and modeling judgments",
        )
    return axes


def validate_occurrence_review(
    root, review, packet_path, proofs_path, *, anchors, expected_anchors_sha256, review_profile=PROFILE
):
    """Offline candidate only; context classification comes from trusted caller pins."""
    try:
        trusted = _anchors(review, packet_path, proofs_path, anchors, expected_anchors_sha256, review_profile=review_profile)
        prior.pins.check_contracts()
        prior.validate_review(review)
        _require(
            review["skill"] == review_profile and review["repository"] == "CultureBotAI/EdgeMech",
            "Wrong inspection profile/repository",
        )
        inputs = {i["path"]: i["sha256"] for i in review["source"]["inputs"]}
        _require(
            inputs == trusted["source_inputs"], "Review source inputs differ from caller anchors"
        )
        for path, digest in inputs.items():
            prior._read(root, {"path": path, "sha256": digest}, inputs)
        prior._read(root, trusted["protocol"], inputs)
        packet_raw = prior._read(root, trusted["packet"], inputs)
        packet = prior._load(packet_raw)
        sidecar = prior._load(prior._read(root, trusted["proofs"], inputs))
        oid = packet["occurrence_id"]
        _require(
            review["kind"] == "record" and len(review["targets"]) == 1,
            "Inspection profile accepts one original occurrence",
        )
        target = review["targets"][0]
        _require(
            target["target_id"] == oid
            and target["path"] == packet_path
            and target.get("selector") == "occurrence_id=" + oid,
            "Target differs from original occurrence",
        )
        contexts = _inspection_context(root, review, sidecar, inputs, trusted, oid, review_profile=review_profile)
        proof_review = {
            **review,
            "evidence": [e for e in review["evidence"] if e["evidence_id"] not in contexts],
        }
        proof_sidecar = {
            "profile": base_profile(review_profile),
            "occurrence_id": oid,
            "proofs": sidecar["proofs"],
        }
        proofs, witnesses, binding = prior._replay(
            root, proof_review, packet_path, packet_raw, packet, proof_sidecar, inputs, trusted,
            review_profile=base_profile(review_profile)
        )
        axes = _categorical(review, proofs, contexts, witnesses, oid, review_profile=review_profile)
        for path, digest in inputs.items():
            prior._read(root, {"path": path, "sha256": digest}, inputs)
        _anchors(review, packet_path, proofs_path, trusted, expected_anchors_sha256, review_profile=review_profile)
        return {
            "profile": review_profile,
            "status": "OFFLINE_V4_INSPECTION_CANDIDATE_VALIDATED_NOT_ADMITTED",
            "occurrence_id": oid,
            "assessments": axes,
            "packet_binding": binding,
            "verified_evidence": len(proofs),
            "inspected_context_entries": len(contexts),
            "inspection_context": contexts,
            "context_scientifically_verified": False,
            "verified_quotes": sum(
                p["kind"] in prior.literal.PAPER_KINDS | {"authority"} for p in proofs.values()
            ),
            "verified_structural_facts": sum(
                len(w["candidate_replay"]["facts"])
                for eid, w in witnesses.items()
                if proofs[eid]["kind"] == prior.STRUCTURED
            ),
            "verified_definition_replays": sum(
                "definition_replay" in w["candidate_replay"] for w in witnesses.values()
            ),
            "verified_role_definition_replays": sum(
                proofs[eid]["kind"] in prior.role_kinds(base_profile(review_profile)) for eid in witnesses
            ),
            "verified_identifier_bridges": sum(
                proofs[eid]["kind"] in prior.role_kinds(base_profile(review_profile)) for eid in witnesses
            ),
            "verified_category_definition_replays": sum(
                proofs[eid]["kind"] == prior.CATEGORY_STRUCTURED for eid in witnesses
            ),
            "verified_category_fact_replays": sum(
                proofs[eid]["kind"] == prior.CATEGORY_STRUCTURED for eid in witnesses
            ),
            "authority_candidates": witnesses,
            "trusted_anchors_sha256": expected_anchors_sha256,
            "protocol_document": deepcopy(trusted["protocol"]),
            "protocol_id": trusted["protocol_id"],
            "protocol_admitted": False,
            "native_capability_enabled": False,
            "native_profile_admitted": False,
            "scientific_approval": False,
            "kg_admissions": 0,
            "calibration_credit": 0,
            "production_credit": 0,
        }
    except (
        prior.composition.CompositionError,
        prior.composition.qualification.QualificationError,
        prior.role_composition.qualification.QualificationError,
        prior.category_composition.CategoryCompositionError,
        prior.category_composition.qualification.QualificationError,
        prior.closure.CurationError,
    ) as error:
        raise ReviewError(str(error)) from error


def check_occurrence_review(
    root, relative, packet_path, proofs_path, *, anchors, expected_anchors_sha256, review_profile=PROFILE
):
    return validate_occurrence_review(
        root,
        read_review(root, relative),
        packet_path,
        proofs_path,
        anchors=anchors,
        expected_anchors_sha256=expected_anchors_sha256,
        review_profile=review_profile,
    )

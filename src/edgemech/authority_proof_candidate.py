"""Bind an offline structured-authority proof candidate to a pinned registration.

Purpose/date: issues220/228/267, 2026-11-30. Inputs are retained source bytes,
registration bytes plus an independently supplied expected registration digest,
explicit packet-role/source-instance bindings, and an authored candidate sidecar.
Output is mechanical candidate evidence only. No native integration, filesystem
access, registration, source acquisition, quote allocation or scientific approval.
"""
from __future__ import annotations

import hashlib
import json
import re

from .authority_fact_candidate import MAX_BYTES, FactReplayError, replay_candidate

PROFILE = "edgemech-authority-proof-candidate/v0"
REGISTRATION_PROFILE = "edgemech-authority-witness-registration-candidate/v0"
MAX_REGISTRATION_BYTES = 128 * 1024
ROLES = {"subject", "predicate", "object"}
FIELD_ROLES = {"subject": "subject", "predicate": "predicate",
               "relation": "predicate", "object": "object"}
AXES = {"claim", "relation", "subject_node", "object_node"}
SUPPORT = {"supports", "refutes", "partial", "context_only", "unknown"}
SCOPES = {"exact", "partial", "context"}
VERSION_ROLES = {"inspected_retained_release", "inspected_content_snapshot"}
WITNESS_ROLES = {"entity_statement", "relation_statement"}
SHA = re.compile(r"[0-9a-f]{64}")


class AuthorityBindingError(ValueError):
    """The candidate does not match its separately pinned mechanical boundary."""


def _require(condition, message):
    if not condition:
        raise AuthorityBindingError(message)


def _fields(value, names, label):
    _require(type(value) is dict and set(value) == set(names),
             f"Invalid {label} fields")
    return value


def _text(value, label, limit=8192):
    _require(type(value) is str and 0 < len(value) <= limit and bool(value.strip()),
             f"Invalid {label}")
    return value


def _hash(value, label):
    _require(type(value) is str and SHA.fullmatch(value) is not None,
             f"Invalid {label} digest")
    return value


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, "Duplicate registration key")
        result[key] = value
    return result


def _nonfinite(value):
    raise AuthorityBindingError("Nonfinite registration value: " + value)


def _json_equal(left, right):
    try:
        return json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps(
            right, sort_keys=True, allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise AuthorityBindingError("Expected finite JSON candidate data") from exc


def _packet_binding(value):
    _fields(value, {"occurrence_id", "original_fields", "source_instances"},
            "packet binding")
    _text(value["occurrence_id"], "occurrence ID", 2048)
    _fields(value["original_fields"], FIELD_ROLES, "original assertion field")
    for entity in value["original_fields"].values():
        _text(entity, "original entity identifier", 2048)
    instances = value["source_instances"]
    _require(type(instances) is list and 3 <= len(instances) <= 256,
             "Expected packet, input and embedded-text source-instance closure")
    roles, locators = [], set()
    for item in instances:
        _fields(item, {"role", "locator", "sha256"}, "source-instance")
        _require(type(item["role"]) is str and item["role"] in {
            "packet", "packet_input", "embedded_source_text",
        }, "Invalid source-instance role")
        _text(item["locator"], "source-instance locator", 2048)
        _hash(item["sha256"], "source-instance")
        key = (item["role"], item["locator"])
        _require(key not in locators, "Duplicate source-instance locator")
        locators.add(key)
        roles.append(item["role"])
    _require(roles.count("packet") == 1 and {"packet_input", "embedded_source_text"} <= set(roles),
             "Incomplete packet/input/embedded-text source-instance closure")
    return value


def _registration(raw, expected):
    _hash(expected, "registration")
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_REGISTRATION_BYTES,
             "Expected bounded registration bytes")
    _require(_digest(raw) == expected, "Registration bytes changed")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                           parse_constant=_nonfinite)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise AuthorityBindingError("Malformed registration JSON") from exc
    _fields(value, {
        "profile", "registration_id", "status", "packet_binding", "source",
        "entity", "original_field", "original_role", "witness_role", "allowed_facts",
        "version_role", "original_generating_version", "definition_coverage",
        "independence", "explanation",
    }, "registration")
    _require(value["profile"] == REGISTRATION_PROFILE
             and value["status"] == "PROPOSED_UNREGISTERED",
             "Expected unregistered candidate boundary")
    _text(value["registration_id"], "registration ID", 2048)
    _packet_binding(value["packet_binding"])
    source = _fields(value["source"], {
        "identity", "reference", "sha256", "format", "version",
    }, "registered source")
    _text(source["identity"], "source identity", 2048)
    _text(source["reference"], "source reference", 2048)
    _hash(source["sha256"], "source")
    _text(source["format"], "source format", 128)
    _fields(source["version"], {"kind", "value"}, "source version")
    _text(source["version"]["kind"], "version kind", 128)
    _text(source["version"]["value"], "version value", 2048)
    _require(type(value["version_role"]) is str and value["version_role"] in VERSION_ROLES,
             "Only an inspected authority version can be registered")
    _require(value["original_generating_version"] == "NOT_ESTABLISHED",
             "Authority inspection cannot establish original generating version")
    _require(value["definition_coverage"] == "UNSUPPORTED",
             "Definition coverage is unsupported by this candidate")
    _require(type(value["original_role"]) is str and value["original_role"] in ROLES,
             "Invalid original role")
    _require(type(value["original_field"]) is str and value["original_field"] in FIELD_ROLES,
             "Unsupported original assertion field")
    _require(FIELD_ROLES[value["original_field"]] == value["original_role"],
             "Original assertion field does not match its semantic role")
    _require(type(value["witness_role"]) is str and value["witness_role"] in WITNESS_ROLES,
             "Unsupported witness role")
    if value["witness_role"] == "relation_statement":
        _require(value["original_role"] == "predicate",
                 "Relation statement must bind the original predicate")
    _text(value["entity"], "registered entity", 2048)
    independence = _fields(value["independence"], {
        "role", "basis", "origin_witness_locator",
    }, "independence")
    _require(independence["role"] == "independent_authority_declared",
             "Source-instance content is not independent authority")
    _text(independence["basis"], "independence basis")
    _text(independence["origin_witness_locator"], "origin witness locator")
    explanation = _fields(value["explanation"], {
        "author_id", "authorship", "text_sha256",
    }, "registered explanation")
    _text(explanation["author_id"], "explanation author", 2048)
    _require(explanation["authorship"] == "independently_authored_declared",
             "Independent explanation authorship must remain explicit")
    _hash(explanation["text_sha256"], "explanation")
    return value


def bind_authority_proof_candidate(
    raw: bytes, registration_raw: bytes, registration_sha256: str,
    packet_binding: dict, sidecar: dict,
) -> dict:
    """Replay role-bound facts without certifying semantic independence or admission.

    The caller must obtain the expected registration pin independently of the
    candidate sidecar and derive packet_binding from its validated/pinned packet:
    the packet, every original input, and every embedded source_records text body
    (UTF-8 bytes, no normalization). Copies and locators remain separately listed.
    This pure function cannot authenticate a registry, source origin, authorship,
    complete identity, definitions, publication rights or quotation allocations.
    """
    registration = _registration(registration_raw, registration_sha256)
    _packet_binding(packet_binding)
    _require(_json_equal(packet_binding, registration["packet_binding"]),
             "Packet role/source-instance binding differs from registration")
    _fields(sidecar, {
        "profile", "kind", "evidence_kind", "evidence_id", "occurrence_id",
        "registration_id", "registration_sha256", "source_identity", "reference",
        "original_field", "original_role", "witness_role", "version_role", "definition_coverage",
        "scope", "scope_rationale", "support", "axes", "locator", "inspected_extent",
        "explanation", "descriptor",
    }, "candidate sidecar")
    _require(sidecar["profile"] == PROFILE and sidecar["kind"] == "authority_facts"
             and sidecar["evidence_kind"] == "authority",
             "Not a structured-authority candidate; no paper or v1 conversion")
    _text(sidecar["evidence_id"], "evidence ID", 2048)
    _require(sidecar["occurrence_id"] == packet_binding["occurrence_id"],
             "Occurrence binding mismatch")
    _require(sidecar["registration_id"] == registration["registration_id"]
             and sidecar["registration_sha256"] == registration_sha256,
             "Sidecar registration binding mismatch")
    for field in ("original_field", "original_role", "witness_role", "version_role", "definition_coverage"):
        _require(sidecar[field] == registration[field], f"Registered {field} mismatch")
    source = registration["source"]
    _require(sidecar["source_identity"] == source["identity"]
             and sidecar["reference"] == source["reference"],
             "Registered source identity/reference mismatch")
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES
             and _digest(raw) == source["sha256"],
             "Registered source bytes changed")
    _require(source["sha256"] not in {item["sha256"] for item in packet_binding["source_instances"]},
             "Copied source-instance bytes are not independent authority")
    role = registration["original_role"]
    original_field = registration["original_field"]
    _require(registration["entity"] == packet_binding["original_fields"][original_field],
             "Registered entity is not the exact original role identifier")
    _require(type(sidecar["scope"]) is str and sidecar["scope"] in SCOPES
             and type(sidecar["support"]) is str and sidecar["support"] in SUPPORT,
             "Invalid evidence scope/support")
    for name in ("scope_rationale", "locator", "inspected_extent"):
        _text(sidecar[name], name)
    axes = sidecar["axes"]
    _require(type(axes) is list and bool(axes)
             and all(type(axis) is str and axis in AXES for axis in axes)
             and len(axes) == len(set(axes)),
             "Authority facts cannot establish literature or source fidelity")
    explanation = _fields(sidecar["explanation"], {
        "author_id", "authorship", "text",
    }, "authored explanation")
    text = _text(explanation["text"], "authored explanation")
    for field in ("author_id", "authorship"):
        _require(explanation[field] == registration["explanation"][field],
                 "Registered explanation author/authorship mismatch")
    _require(_digest(text.encode("utf-8")) == registration["explanation"]["text_sha256"],
             "Registered explanation text changed")
    descriptor = sidecar["descriptor"]
    _require(type(descriptor) is dict, "Invalid fact descriptor")
    _require(descriptor.get("entity") == registration["entity"]
             and descriptor.get("format") == source["format"]
             and descriptor.get("input_sha256") == source["sha256"]
             and _json_equal(descriptor.get("version"), source["version"])
             and _json_equal(descriptor.get("facts"), registration["allowed_facts"])
             and descriptor.get("explanation") == text,
             "Fact descriptor differs from source/witness registration")
    expected_kind = ("content_snapshot" if registration["version_role"] ==
                     "inspected_content_snapshot" else "embedded")
    _require(source["version"]["kind"] == expected_kind,
             "Inspected version role does not match the source representation")
    try:
        replay = replay_candidate(raw, descriptor)
    except FactReplayError as exc:
        raise AuthorityBindingError("Registered fact replay refused: " + str(exc)) from exc
    return {
        "profile": PROFILE, "status": "CANDIDATE_BINDING_REPLAY_ONLY",
        "evidence_kind": "authority", "evidence_id": sidecar["evidence_id"],
        "occurrence_id": sidecar["occurrence_id"], "registration_id": registration["registration_id"],
        "registration_sha256": registration_sha256, "source_identity": source["identity"],
        "reference": source["reference"], "source_sha256": source["sha256"],
        "entity": registration["entity"], "original_field": original_field,
        "original_role": role, "original_fields": dict(packet_binding["original_fields"]),
        "witness_role": registration["witness_role"], "version": replay["version"],
        "version_role": registration["version_role"],
        "scope": sidecar["scope"], "scope_rationale": sidecar["scope_rationale"],
        "support": sidecar["support"], "axes": list(axes), "locator": sidecar["locator"],
        "inspected_extent": sidecar["inspected_extent"], "facts": replay["facts"],
        "explanation": dict(explanation), "independence": dict(registration["independence"]),
        "original_generating_version": "NOT_ESTABLISHED",
        "complete_identity_coverage": False, "complete_definition_coverage": False,
        "source_origin_authenticated": False, "independent_authorship_verified": False,
        "registration_authority_authenticated": False, "verified_quotes": 0,
        "verified_structural_facts": len(replay["facts"]), "native_profile_admitted": False,
        "scientific_approval": False, "calibration_credit": 0, "production_credit": 0,
        "quotation_or_license_disposition": "UNCHANGED_REQUIRES_REGISTERED_PROTOCOL_REVIEW",
    }

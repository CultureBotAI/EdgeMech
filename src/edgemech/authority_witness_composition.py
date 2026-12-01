"""Compose retained authority replay with scoped shared qualification.

Issues220/228/267; 2026-12-01. Inputs are exact original/source/registration bytes
and independently supplied expected implementation, registration and policy pins.
Outputs are offline candidate replay and qualification, never native admission.
Fixed imported implementation files are read to verify their pins; no input path,
dynamic import, acquisition, canonical/ledger write or protocol installation.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import stat
import sys
from copy import deepcopy
from importlib import metadata
from importlib.resources import files
from pathlib import Path

from kg_microbe_curation import identity
from kg_microbe_governance.artifacts.scripts import authority_witness_qualification as qualification

from . import authority_definition_candidate as definition
from . import authority_fact_candidate as fact
from . import authority_proof_candidate as predecessor
from . import authority_source_binding as source_binding
from . import occurrence_packet

PROFILE = "edgemech-authority-witness-composition/v0"
RUNTIME_PROFILE = "edgemech-authority-composition-implementation/v0"
CONTEXT_PROFILE = "edgemech-authority-composition-context/v0"
SHA = re.compile(r"[0-9a-f]{64}")
MAX_IMPLEMENTATION_BYTES = 2 * 1024 * 1024
DEPENDENCIES = ("PyYAML", "jsonschema", "referencing", "jsonschema-specifications", "attrs", "rpds-py")
SCHEMA_RESOURCE = "artifacts/schema/authority_witness_qualification.yaml"


class CompositionError(ValueError):
    """A caller-derived replay or separately pinned qualification differs."""


def _require(condition, message):
    if not condition:
        raise CompositionError(message)


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _canonical(value):
    def strict(item):
        if type(item) is dict:
            _require(all(type(key) is str for key in item), "JSON object keys must be strings")
            for child in item.values():
                strict(child)
        elif type(item) is list:
            for child in item:
                strict(child)
        else:
            _require(type(item) in {str, int, float, bool, type(None)},
                     "Expected plain JSON composition values")
    try:
        strict(value)
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                          allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as error:
        raise CompositionError("Expected finite JSON composition binding") from error


def _hash(value, label):
    _require(type(value) is str and SHA.fullmatch(value) is not None,
             "Expected independently supplied " + label + " SHA256")
    return value


def _implementation_bytes(path):
    # Fixed imported sources only. A FIFO/symlink replacement must not block here.
    path = Path(path)
    try:
        before = path.lstat()
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            opened = os.fstat(descriptor)
            _require(stat.S_ISREG(opened.st_mode)
                     and (before.st_dev, before.st_ino) == (opened.st_dev, opened.st_ino),
                     "Implementation source must be an unchanged regular file")
            with os.fdopen(descriptor, "rb", closefd=False) as handle:
                raw = handle.read(MAX_IMPLEMENTATION_BYTES + 1)
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
        def key(value):
            return (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns)
        _require(key(before) == key(after) == key(path.lstat()),
                 "Implementation source changed while reading")
        _require(0 < len(raw) <= MAX_IMPLEMENTATION_BYTES, "Implementation source exceeds bound")
        return raw
    except OSError as error:
        raise CompositionError("Implementation source could not be read safely") from error


def runtime_manifest() -> dict:
    """Observe the fixed implementation set; this does not approve its own pins.

    The trusted caller retains/reviews this manifest separately, then supplies its
    exact bytes' canonical digest and mapping to prepare/compose. Dependency
    versions and disk-source hashes are observations, not loaded-code or binary/
    environment attestation. A fresh process, package/runtime canary and
    independently approved invocation remain separate.
    """
    modules = {
        "composition": Path(__file__),
        "fact_replay": Path(fact.__file__),
        "predecessor_binding": Path(predecessor.__file__),
        "definition_replay": Path(definition.__file__),
        "original_source_binding": Path(source_binding.__file__),
        "native_packet_rules": Path(occurrence_packet.__file__),
        "curation_identity": Path(identity.__file__),
        "shared_qualification": Path(qualification.__file__),
    }
    schema = files("kg_microbe_governance").joinpath(SCHEMA_RESOURCE)
    _require(isinstance(schema, Path),
             "A zipped implementation needs a separately qualified runtime reader")
    components = {name: _digest(_implementation_bytes(path)) for name, path in modules.items()}
    components["shared_qualification_schema"] = _digest(_implementation_bytes(schema))
    try:
        versions = {name: metadata.version(name) for name in DEPENDENCIES}
    except metadata.PackageNotFoundError as error:
        raise CompositionError("Required replay dependency metadata absent") from error
    return {
        "profile": RUNTIME_PROFILE, "components": components, "dependencies": versions,
        "interpreter": {"implementation": platform.python_implementation(),
                        "version": platform.python_version(), "cache_tag": sys.implementation.cache_tag},
    }


def check_runtime_binding(expected_runtime: dict, expected_runtime_sha256: str) -> dict:
    """Compare to independent expected pins, never adopt current bytes implicitly."""
    _hash(expected_runtime_sha256, "implementation manifest")
    _require(type(expected_runtime) is dict, "Expected an implementation manifest object")
    expected_raw = _canonical(expected_runtime)
    _require(_digest(expected_raw) == expected_runtime_sha256,
             "Expected implementation manifest digest mismatch")
    actual = runtime_manifest()
    _require(_canonical(actual) == expected_raw, "Replay implementation differs from expected pins")
    return actual


def prepare_authority_witness(
    *, packet_raw: bytes, packet_path: str, packet_sha256: str, input_bytes: dict[str, bytes],
    authority_raw: bytes, binding_registration_raw: bytes, binding_registration_sha256: str,
    binding_sidecar: dict, expected_runtime: dict, expected_runtime_sha256: str,
    definition_registration_raw: bytes | None = None,
    definition_registration_sha256: str | None = None,
) -> dict:
    """Derive the complete shared binding from real bytes and unchanged replayers.

    This preparatory result is useful when authoring a separate qualification
    registration. compose_authority_witness repeats the derivation; it never trusts
    a submitted preparation result, caller-supplied closure or replay fingerprint.
    """
    runtime = check_runtime_binding(expected_runtime, expected_runtime_sha256)
    _require((definition_registration_raw is None) == (definition_registration_sha256 is None),
             "Definition registration bytes and expected pin must be supplied together")
    _require(type(binding_sidecar) is dict and type(input_bytes) is dict,
             "Expected source inputs and predecessor sidecar objects")
    sidecar = json.loads(_canonical(binding_sidecar))
    original_inputs = dict(input_bytes)
    try:
        exclusion = source_binding.reject_original_source_copy(
            authority_raw, packet_raw=packet_raw, packet_path=packet_path,
            packet_sha256=packet_sha256, input_bytes=original_inputs)
        packet_binding = exclusion["packet_binding"]
        if definition_registration_raw is None:
            replay = predecessor.bind_authority_proof_candidate(
                authority_raw, binding_registration_raw, binding_registration_sha256,
                packet_binding, sidecar)
        else:
            replay = definition.bind_definition_candidate(
                authority_raw, binding_registration_raw, binding_registration_sha256,
                packet_binding, sidecar, definition_registration_raw, definition_registration_sha256)
    except (identity.CurationError, predecessor.AuthorityBindingError,
            definition.DefinitionReplayError) as error:
        raise CompositionError("Actual authority replay refused: " + str(error)) from error
    definition_replay = replay.get("definition_replay")
    # Include the entire predecessor result: scope/support/axes, selected facts,
    # authored explanation and every definition/context/external-reference limit.
    context = {
        "profile": CONTEXT_PROFILE,
        "extent": "COMPLETE_PREDECESSOR_REPLAY" if definition_replay is not None
                  else "SELECTED_FACT_REPLAY_ONLY_NO_DEFINITION",
        "binding_registration_sha256": binding_registration_sha256,
        "binding_sidecar_sha256": _digest(_canonical(sidecar)),
        "definition_registration_sha256": definition_registration_sha256,
        "candidate_replay": replay,
    }
    explanation = replay["explanation"]
    binding = {
        "packet_binding": packet_binding, "original_field": replay["original_field"],
        "entity": replay["entity"],
        "source": {"identity": replay["source_identity"], "reference": replay["reference"],
                   "sha256": _digest(authority_raw), "format": sidecar["descriptor"]["format"],
                   "version": deepcopy(replay["version"]), "version_role": replay["version_role"],
                   "original_generating_version": "NOT_ESTABLISHED"},
        "replay": {"implementation_sha256": expected_runtime_sha256,
                   "facts_sha256": _digest(_canonical(replay["facts"])),
                   "definition_sha256": (_digest(_canonical(definition_replay))
                                         if definition_replay is not None else None),
                   "context_sha256": _digest(_canonical(context))},
        "explanation": {"author_id": explanation["author_id"], "authorship": explanation["authorship"],
                        "text_sha256": _digest(explanation["text"].encode("utf-8"))},
    }
    check_runtime_binding(runtime, expected_runtime_sha256)
    return {
        "profile": PROFILE, "status": "QUALIFICATION_BINDING_PREPARED_UNREGISTERED",
        "binding": binding, "candidate_replay": replay, "context": context, "runtime": runtime,
        "runtime_sha256": expected_runtime_sha256, "verified_quotes": 0,
        "native_profile_admitted": False, "scientific_approval": False,
        "calibration_credit": 0, "production_credit": 0,
    }


def _check_coverage_boundaries(replay, checked):
    rank = {"context": 0, "partial": 1, "exact": 2}
    for item in checked["eligible_coverage"] + checked["context_coverage"]:
        _require(item["axis"] in replay["axes"], "Qualification adds an undeclared evidence axis")
        _require(rank[item["scope"]] <= rank[replay["scope"]],
                 "Qualification broadens the predecessor evidence scope")


def compose_authority_witness(
    *, qualification_registration_raw: bytes, qualification_registration_sha256: str,
    policy_raw: bytes, expected_policy_sha256: str, **preparation_inputs,
) -> dict:
    """Replay first, then check a separately trusted scoped qualification record.

    A future native caller still needs its reviewed registered protocol/runtime and
    semantic aggregation. No full source report, six-axis judgment or quotation
    permission follows from this component's mechanical eligibility.
    """
    prepared = prepare_authority_witness(**preparation_inputs)
    try:
        checked = qualification.validate_authority_qualification(
            qualification_registration_raw, policy_raw,
            expected_registration_sha256=qualification_registration_sha256,
            expected_policy_sha256=expected_policy_sha256, binding=prepared["binding"])
    except qualification.QualificationError as error:
        raise CompositionError("Scoped qualification refused: " + str(error)) from error
    _check_coverage_boundaries(prepared["candidate_replay"], checked)
    check_runtime_binding(prepared["runtime"], prepared["runtime_sha256"])
    return {
        **prepared, "status": "COMPOSED_CANDIDATE_REPLAY_AND_QUALIFICATION_ONLY",
        "qualification": checked, "complete_source_report": False,
        "quotation_or_license_disposition": "UNCHANGED_EXTERNAL_OBLIGATIONS",
        "native_profile_admitted": False, "scientific_approval": False,
        "calibration_credit": 0, "production_credit": 0,
    }

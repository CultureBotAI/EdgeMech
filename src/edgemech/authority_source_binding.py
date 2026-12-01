"""Derive original-source exclusions from exact replayed occurrence packet bytes.

Issues220/228/267; 2026-11-30. Inputs are caller-retained packet and input bytes.
Output is a mechanical four-field/source-copy binding, not witness qualification,
native admission, source-origin authentication, scientific approval or a quotation.
No filesystem access, normalization, acquisition, canonical writes or v1 changes.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import PurePosixPath

from kg_microbe_curation.identity import CurationError

from .occurrence_packet import _assemble, _occurrence_from, _source_from

FIELDS = ("subject", "predicate", "relation", "object")
SHA = re.compile(r"[0-9a-f]{64}")
MAX_BYTES = 32 * 1024 * 1024


def _require(condition, message):
    if not condition:
        raise CurationError(message)


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _bytes(raw):
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES,
             "Expected bounded original bytes")
    return raw


def _hash(value):
    _require(type(value) is str and SHA.fullmatch(value) is not None,
             "Exact SHA256 is required")
    return value


def _path(value):
    _require(type(value) is str and bool(value) and "\\" not in value and "\x00" not in value,
             "Expected an exact relative POSIX locator")
    path = PurePosixPath(value)
    _require(not path.is_absolute() and ".." not in path.parts
             and str(path) == value and value != ".",
             "Expected an exact relative POSIX locator")
    return value


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, "Duplicate original JSON key")
        result[key] = value
    return result


def _constant(value):
    raise CurationError("Nonfinite original JSON value: " + value)


def _float(value):
    parsed = float(value)
    _require(math.isfinite(parsed), "Nonfinite original JSON number")
    return parsed


def _json(raw):
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                          parse_constant=_constant, parse_float=_float)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise CurationError("Malformed original JSON bytes") from error


def _input_json(raw):
    # Same JSON/JSONL envelope choices as the maintained packet reader, with
    # duplicate and nonfinite values rejected before native packet reconstruction.
    try:
        return _json(raw)
    except CurationError as error:
        if not isinstance(error.__cause__, json.JSONDecodeError):
            raise
        lines = [line for line in raw.splitlines() if line.strip()]
        _require(bool(lines), "Empty original JSONL")
        return [_json(line) for line in lines]


def derive_source_binding(
    packet_raw: bytes, *, packet_path: str, packet_sha256: str,
    input_bytes: dict[str, bytes],
) -> dict:
    """Replay the actual packet and derive every source-instance exclusion.

    input_bytes is a caller snapshot, keyed by the packet's exact input paths;
    it is never a reviewer projection or a submitted source-exclusion list.
    Duplicate-content paths and repeated embedded records remain separate entries.
    This function neither authenticates independent origins nor resolves semantics.
    """
    _bytes(packet_raw)
    _path(packet_path)
    _require(_digest(packet_raw) == _hash(packet_sha256), "Packet bytes differ from pin")
    packet = _json(packet_raw)
    _require(type(packet) is dict and type(input_bytes) is dict,
             "Packet and caller input mapping must be objects")
    try:
        descriptors = packet["inputs"]
        _require(type(descriptors) is dict and set(descriptors) == {"occurrence", "source"},
                 "Packet input roles differ")
        expected_paths, parsed, instances = set(), {}, [
            {"role": "packet", "locator": packet_path, "sha256": packet_sha256},
        ]
        for role in ("occurrence", "source"):
            descriptor = descriptors[role]
            _require(type(descriptor) is dict and set(descriptor) == {"path", "sha256"},
                     "Exact packet input descriptor required")
            path = _path(descriptor["path"])
            expected_paths.add(path)
            raw = _bytes(input_bytes[path])
            _require(_digest(raw) == _hash(descriptor["sha256"]),
                     "Original input bytes differ from pin")
            parsed[role] = _input_json(raw)
            instances.append({"role": "packet_input", "locator": role + ":" + path,
                              "sha256": descriptor["sha256"]})
        _require(set(input_bytes) == expected_paths, "Caller input membership differs")
        occurrence_id = packet["occurrence_id"]
        _require(type(occurrence_id) is str and 0 < len(occurrence_id) <= 2048
                 and bool(occurrence_id.strip()), "Invalid original occurrence identifier")
        occurrence = _occurrence_from(parsed["occurrence"], occurrence_id)
        source = _source_from(parsed["source"], occurrence_id)
        expected = _assemble(occurrence, source, descriptors["occurrence"], descriptors["source"])
        _require(json.dumps(packet, sort_keys=True, allow_nan=False)
                 == json.dumps(expected, sort_keys=True, allow_nan=False),
                 "Packet differs from replayed original inputs")
        fields = {field: packet["original_assertion"][field] for field in FIELDS}
        _require(all(type(value) is str and bool(value.strip()) for value in fields.values()),
                 "All four original assertion fields must be explicit identifiers")
        records = packet["source_records"]
        _require(type(records) is list and bool(records), "Original source records are required")
        for index, record in enumerate(records):
            # Strictly parse the exact embedded bytes as well as its outer wrapper.
            text = record["text"].encode("utf-8")
            _bytes(text)
            _json(text)
            actual = _digest(text)
            _require(actual == _hash(record["text_sha256"]), "Embedded source hash differs")
            instances.append({"role": "embedded_source_text",
                              "locator": packet_path + "#/source_records/" + str(index) + "/text",
                              "sha256": actual})
    except (KeyError, TypeError, AttributeError, UnicodeError, RecursionError) as error:
        raise CurationError("Malformed original source binding") from error
    return {"occurrence_id": occurrence_id, "original_fields": fields,
            "source_instances": instances}


def reject_original_source_copy(
    authority_raw: bytes, *, packet_raw: bytes, packet_path: str,
    packet_sha256: str, input_bytes: dict[str, bytes],
) -> dict:
    """Exclude byte-identical source instances; difference alone proves no independence."""
    _bytes(authority_raw)
    binding = derive_source_binding(packet_raw, packet_path=packet_path,
                                    packet_sha256=packet_sha256, input_bytes=input_bytes)
    source_sha = _digest(authority_raw)
    _require(source_sha not in {item["sha256"] for item in binding["source_instances"]},
             "Authority is a retained original-source copy")
    return {"packet_binding": binding, "authority_sha256": source_sha,
            "source_copy_excluded": True, "independent_origin": "NOT_ESTABLISHED",
            "native_admission": False, "scientific_approval": False}


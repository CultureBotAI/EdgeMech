"""Synthetic source-closure contrasts; issue220/228/267, 2026-11-30.

No retained campaign input is read, no acquisition/native admission/canonical save.
"""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy

import pytest
from kg_microbe_curation.identity import CurationError

from edgemech.authority_source_binding import derive_source_binding, reject_original_source_copy
from edgemech.occurrence_packet import _assemble


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(value):
    return (json.dumps(value, sort_keys=True) + "\n").encode()


@pytest.fixture
def case():
    edge = {
        "occurrence_id": "urn:kg-microbe:occurrence:v1:synthetic",
        "subject": "test:subject", "predicate": "biolink:capable_of",
        "relation": "RO:0002215", "object": "test:process",
        "origin_transform": "fixture/edges.tsv", "transform_row_number": 1,
        "subject_label": "Synthetic subject", "object_label": "Synthetic process",
        "subject_category": "biolink:OrganismTaxon", "object_category": "biolink:BiologicalProcess",
        "original_subject_node": {"id": "test:subject"},
        "original_object_node": {"id": "test:process"},
    }
    body = encode({"original": "source observation"})
    record = {"text": body.decode(), "text_sha256": digest(body),
              "source_relative_path": "original.json", "locator": "row 1"}
    source = {"edge": edge, "records": [record]}
    return persist(edge, source)


def persist(edge, source, *, same_path=False, occurrence_raw=None):
    occurrence_raw = occurrence_raw or encode(edge)
    source_raw = encode(source)
    if same_path:
        occurrence_raw = source_raw
    opath = "source.json" if same_path else "occurrence.json"
    inputs = {opath: occurrence_raw, "source.json": source_raw}
    od = {"path": opath, "sha256": digest(occurrence_raw)}
    sd = {"path": "source.json", "sha256": digest(source_raw)}
    packet = _assemble(edge, source, od, sd)
    raw = encode(packet)
    return {"packet_raw": raw, "packet_sha256": digest(raw), "packet_path": "packet.json",
            "input_bytes": inputs}


def test_valid_four_fields_and_actual_source_closure(case):
    binding = derive_source_binding(**case)
    assert binding["original_fields"] == {
        "subject": "test:subject", "predicate": "biolink:capable_of",
        "relation": "RO:0002215", "object": "test:process",
    }
    assert [x["role"] for x in binding["source_instances"]] == [
        "packet", "packet_input", "packet_input", "embedded_source_text",
    ]
    assert binding["source_instances"][-1]["sha256"] == digest(
        encode({"original": "source observation"}))
    assert binding["source_instances"][-1]["locator"] == "packet.json#/source_records/0/text"


def test_different_bytes_do_not_prove_independent_origin(case):
    result = reject_original_source_copy(b'{"independent": "unqualified"}', **case)
    assert result["source_copy_excluded"] is True
    assert result["independent_origin"] == "NOT_ESTABLISHED"
    assert result["native_admission"] is result["scientific_approval"] is False


@pytest.mark.parametrize("copy", ["packet", "occurrence", "wrapper", "embedded"])
def test_original_source_copy_is_rejected(case, copy):
    choices = {"packet": case["packet_raw"],
               "occurrence": case["input_bytes"]["occurrence.json"],
               "wrapper": case["input_bytes"]["source.json"],
               "embedded": encode({"original": "source observation"})}
    with pytest.raises(CurationError, match="original-source copy"):
        reject_original_source_copy(choices[copy], **case)


def test_changed_outer_wrapper_still_excludes_embedded_body(case):
    source = json.loads(case["input_bytes"]["source.json"])
    source["extra_transport_metadata"] = "different wrapper"
    changed = persist(source["edge"], source)
    assert digest(changed["input_bytes"]["source.json"]) != digest(case["input_bytes"]["source.json"])
    with pytest.raises(CurationError, match="original-source copy"):
        reject_original_source_copy(encode({"original": "source observation"}), **changed)


def test_duplicate_body_and_same_input_path_keep_role_and_record_multiplicity(case):
    source = json.loads(case["input_bytes"]["source.json"])
    source["records"].append(deepcopy(source["records"][0]))
    bound = derive_source_binding(**persist(source["edge"], source, same_path=True))
    entries = bound["source_instances"]
    assert len(entries) == 5 and len({x["locator"] for x in entries}) == 5
    assert entries[1]["sha256"] == entries[2]["sha256"]
    assert entries[3]["sha256"] == entries[4]["sha256"]
    assert entries[1]["locator"] == "occurrence:source.json"
    assert entries[2]["locator"] == "source:source.json"


@pytest.mark.parametrize("field", ["subject", "predicate", "relation", "object"])
def test_packet_projection_cannot_retarget_original_fields(case, field):
    packet = json.loads(case["packet_raw"])
    packet["original_assertion"][field] = "other:id"
    raw = encode(packet)
    case.update(packet_raw=raw, packet_sha256=digest(raw))
    with pytest.raises(CurationError, match="differs from replayed"):
        derive_source_binding(**case)


def test_packet_cannot_omit_embedded_record_from_closure(case):
    packet = json.loads(case["packet_raw"])
    packet["source_records"] = []
    raw = encode(packet)
    case.update(packet_raw=raw, packet_sha256=digest(raw))
    with pytest.raises(CurationError, match="differs from replayed"):
        derive_source_binding(**case)


@pytest.mark.parametrize("part", ["packet", "occurrence.json", "source.json"])
def test_original_byte_drift_fails(case, part):
    if part == "packet":
        case["packet_raw"] += b" "
    else:
        case["input_bytes"][part] += b" "
    with pytest.raises(CurationError, match="bytes differ"):
        derive_source_binding(**case)


@pytest.mark.parametrize("action", ["extra", "missing"])
def test_caller_input_membership_must_match_exact_packet(case, action):
    if action == "extra":
        case["input_bytes"]["unrelated.json"] = b"{}"
    else:
        del case["input_bytes"]["source.json"]
    with pytest.raises(CurationError):
        derive_source_binding(**case)


@pytest.mark.parametrize("path", ["/absolute", "../escape", "a/../b", "./packet.json",
                                  "a//packet.json", "a\\packet.json", ""])
def test_packet_locator_is_exact_and_relative(case, path):
    case["packet_path"] = path
    with pytest.raises(CurationError, match="relative POSIX locator"):
        derive_source_binding(**case)


def test_duplicate_packet_key_rejected_even_if_equal(case):
    raw = case["packet_raw"].replace(b'{"endpoints":', b'{"profile":"duplicate","endpoints":', 1)
    assert raw != case["packet_raw"]
    case.update(packet_raw=raw, packet_sha256=digest(raw))
    with pytest.raises(CurationError, match="Duplicate"):
        derive_source_binding(**case)


def test_duplicate_embedded_key_rejected(case):
    source = json.loads(case["input_bytes"]["source.json"])
    text = '{"value":1,"value":2}'
    source["records"][0].update(text=text, text_sha256=digest(text.encode()))
    with pytest.raises(CurationError, match="Duplicate"):
        derive_source_binding(**persist(source["edge"], source))


def test_nonfinite_embedded_value_rejected(case):
    source = json.loads(case["input_bytes"]["source.json"])
    text = '{"value":NaN}'
    source["records"][0].update(text=text, text_sha256=digest(text.encode()))
    with pytest.raises(CurationError, match="Nonfinite"):
        derive_source_binding(**persist(source["edge"], source))

@pytest.mark.parametrize("value", [True, None, 1, "", " ", {"id": "synthetic"}, ["synthetic"]])
def test_occurrence_id_requires_nonempty_scalar_string(case, value):
    source = json.loads(case["input_bytes"]["source.json"])
    source["edge"]["occurrence_id"] = value
    with pytest.raises(CurationError, match="occurrence identifier"):
        derive_source_binding(**persist(source["edge"], source))


@pytest.mark.parametrize("where", ["packet", "input"])
def test_nul_is_not_a_posix_source_locator(case, where):
    if where == "packet":
        case["packet_path"] = "bad" + chr(0) + ".json"
    else:
        packet = json.loads(case["packet_raw"])
        path = "bad" + chr(0) + ".json"
        packet["inputs"]["occurrence"]["path"] = path
        case["input_bytes"][path] = case["input_bytes"].pop("occurrence.json")
        raw = encode(packet)
        case.update(packet_raw=raw, packet_sha256=digest(raw))
    with pytest.raises(CurationError, match="relative POSIX locator"):
        derive_source_binding(**case)



def test_actual_jsonl_occurrence_input_replays(case):
    source = json.loads(case["input_bytes"]["source.json"])
    other = deepcopy(source["edge"])
    other["occurrence_id"] = "urn:kg-microbe:occurrence:v1:other"
    raw = encode(other) + encode(source["edge"])
    bound = derive_source_binding(**persist(source["edge"], source, occurrence_raw=raw))
    assert bound["occurrence_id"] == source["edge"]["occurrence_id"]


def test_wrong_relation_cannot_be_silently_replaced_by_predicate(case):
    packet = json.loads(case["packet_raw"])
    packet["original_assertion"]["relation"] = packet["original_assertion"]["predicate"]
    raw = encode(packet)
    case.update(packet_raw=raw, packet_sha256=digest(raw))
    with pytest.raises(CurationError, match="differs from replayed"):
        derive_source_binding(**case)


def test_packet_numeric_field_cannot_be_replaced_by_equal_boolean(case):
    packet = json.loads(case["packet_raw"])
    packet["original_assertion"]["transform_row_number"] = True
    raw = encode(packet)
    case.update(packet_raw=raw, packet_sha256=digest(raw))
    with pytest.raises(CurationError, match="differs from replayed"):
        derive_source_binding(**case)


def test_overflowing_json_number_is_not_finite_source_evidence(case):
    source = json.loads(case["input_bytes"]["source.json"])
    text = '{"value":1e999}'
    source["records"][0].update(text=text, text_sha256=digest(text.encode()))
    with pytest.raises(CurationError, match="Nonfinite"):
        derive_source_binding(**persist(source["edge"], source))


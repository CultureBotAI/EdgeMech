"""Offline scientific-content and privacy distinctions for #220 presentations."""

import copy
import importlib.util
import json
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "evidence_views", Path(__file__).parents[1]
    / "scripts/adhoc/science_evidence_views_20261128.py")
views = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(views)


def raw(value):
    return json.dumps(value, separators=(",", ":")).encode()


def catalogue():
    body = {"results": [{"url": "https://example.org/catalogue/7", "title": "Catalogue",
                         "raw_content": "Contrary organism; range 0–8%; original conditions.",
                         "images": []}], "failed_results": [], "response_time": 1.25,
            "request_id": "synthetic-request-id", "auth_mode": "synthetic-mode"}
    original = {"tool": "mcp__tavily__tavily_tavily_extract",
                "arguments": {"urls": [body["results"][0]["url"]], "format": "text"},
                "result": {"content": [{"type": "text", "text": raw(body).decode()}],
                           "structuredContent": body, "isError": False}}
    return original, {"results": copy.deepcopy(body["results"]), "failed_results": []}


def owner():
    original = {
        "artifact_pins": {"source.json": {"bytes": 7, "sha256": "1" * 64}},
        "helper_sha256": "2" * 64,
        "input_pins": {"data/source.json": {"bytes": 7, "sha256": "1" * 64}},
        "occurrence_id": "urn:synthetic:occurrence:one",
        "ontology_mapping": {"curie": "SYNTHETIC:1"},
        "packet_pins": {"packet.json": {"bytes": 11, "sha256": "3" * 64}},
        "producer_history": {"4" * 40: {"source.py": "5" * 64}},
        "source_receipt_sha256": "6" * 64,
        "transform_data_row": 2, "transform_physical_line": 3,
        "actual_method_output": {"value": 1.8, "unit": "%NaCl(w/v)", "name": "reported class"},
        "parsed_values": {"maximum": 1.8, "minimum": 0.0},
        "summaries": {"observations": 27, "databases": 1},
        "evidence_scope": "Historical lookup/parser/classifier only; no biological verdict.",
        "limits": ["Constructor and writer not run.", "Original dirty build not established."],
        "source_tax_name": "retained label", "raw_line": 1,
        "runtime": {"executable": "/private/synthetic/runtime/python", "python": "3.10.x"},
    }
    payload = copy.deepcopy(original)
    del payload["runtime"]["executable"]
    return original, payload


@pytest.mark.parametrize("fixture,mode", [(catalogue, views.CATALOGUE), (owner, views.OWNER_METHOD)])
def test_exact_content_and_only_private_omission_descriptors(fixture, mode):
    original, payload = fixture()
    before = copy.deepcopy(original)
    result = views.describe(raw(original), raw(payload), mode)
    assert original == before
    assert result["schema"] == views.SCHEMA and result["mode"] == mode
    assert result["source_sha256"] != result["presentation_sha256"]
    assert result["retained_source_pointers"]
    encoded = raw(result)
    for hidden in (b"/private/synthetic", b"synthetic-request-id", b"synthetic-mode",
                   "Contrary organism".encode()):
        assert hidden not in encoded
    assert all(len(item["value_sha256"]) == 64 for item in result["omitted_fields"])


@pytest.mark.parametrize("field", ["limits", "input_pins", "parsed_values", "evidence_scope",
                                   "source_tax_name", "summaries", "runtime"])
def test_owner_substantive_member_cannot_be_removed(field):
    original, payload = owner()
    del payload[field]
    with pytest.raises(ValueError, match="presentation content changed"):
        views.describe(raw(original), raw(payload), views.OWNER_METHOD)


@pytest.mark.parametrize("field,value", [("raw_line", True), ("raw_line", 1.0),
                                        ("limits", ["Everything is proved."]),
                                        ("actual_method_output", {"value": 2.0})])
def test_scientific_value_type_or_limit_substitution_refused(field, value):
    original, payload = owner()
    payload[field] = value
    with pytest.raises(ValueError, match="presentation content changed"):
        views.describe(raw(original), raw(payload), views.OWNER_METHOD)


@pytest.mark.parametrize("replacement", [b"1.8000000000000000001", b"1.80", b"-0.0"])
def test_decimal_precision_and_sign_are_not_float_truncated(replacement):
    original, payload = owner()
    baseline = b"0.0" if replacement == b"-0.0" else b"1.8"
    source = raw(original).replace(baseline, replacement)
    with pytest.raises(ValueError, match="presentation content changed"):
        views.describe(source, raw(payload), views.OWNER_METHOD)


@pytest.mark.parametrize("source_number,target_number", [
    (b"1e0", b"1.0"), (b"1e+1", b"1E+1"), (b"-0", b"0"),
])
def test_numeric_token_spelling_is_preserved(source_number, target_number):
    original, payload = owner()
    source = raw(original).replace(b'"raw_line":1', b'"raw_line":' + source_number)
    target = raw(payload).replace(b'"raw_line":1', b'"raw_line":' + target_number)
    with pytest.raises(ValueError, match="presentation content changed"):
        views.describe(source, target, views.OWNER_METHOD)


def test_retained_contrary_catalogue_body_cannot_be_excerpted():
    original, payload = catalogue()
    payload["results"][0]["raw_content"] = "Desired organism."
    with pytest.raises(ValueError, match="presentation content changed"):
        views.describe(raw(original), raw(payload), views.CATALOGUE)


def test_conflicting_duplicate_catalogue_representation_refused():
    original, payload = catalogue()
    original["result"]["structuredContent"]["results"][0]["raw_content"] = "different"
    with pytest.raises(ValueError, match="representations disagree"):
        views.describe(raw(original), raw(payload), views.CATALOGUE)


@pytest.mark.parametrize("error", [True, 0, None])
def test_catalogue_error_flag_requires_exact_false(error):
    original, payload = catalogue()
    original["result"]["isError"] = error
    with pytest.raises(ValueError, match="not successful"):
        views.describe(raw(original), raw(payload), views.CATALOGUE)


@pytest.mark.parametrize("member", ["source", "payload", "encoded_duplicate"])
def test_duplicate_keys_are_rejected_at_every_parse_boundary(member):
    original, payload = catalogue()
    if member == "encoded_duplicate":
        original["result"]["content"][0]["text"] = '{"results":[],"results":[]}'
    source, target = raw(original), raw(payload)
    if member == "source":
        source = source.replace(b'"tool":', b'"tool":"ignored","tool":', 1)
    if member == "payload":
        target = target.replace(b'"results":', b'"results":[],"results":', 1)
    with pytest.raises(ValueError, match="duplicate JSON key"):
        views.describe(source, target, views.CATALOGUE)


@pytest.mark.parametrize("number", [b"NaN", b"Infinity", b"-Infinity"])
def test_nonfinite_source_numbers_refused(number):
    original, payload = owner()
    with pytest.raises(ValueError, match="nonfinite JSON number"):
        views.describe(raw(original).replace(b"1.8", number), raw(payload), views.OWNER_METHOD)


def test_unknown_owner_extension_cannot_be_silently_dropped():
    original, payload = owner()
    original["additional_conditions"] = "must retain"
    with pytest.raises(ValueError, match="unsupported owner-method"):
        views.describe(raw(original), raw(payload), views.OWNER_METHOD)


def test_original_private_executable_cannot_leak_into_presentation():
    original, payload = owner()
    payload["runtime"]["executable"] = original["runtime"]["executable"]
    with pytest.raises(ValueError, match="presentation content changed"):
        views.describe(raw(original), raw(payload), views.OWNER_METHOD)


def test_no_arbitrary_projection_mode():
    original, payload = owner()
    with pytest.raises(ValueError, match="unsupported projection mode"):
        views.describe(raw(original), raw(payload), "drop-any-field")


def test_oversized_or_nonbyte_inputs_are_refused_before_parsing():
    for source in (b" " * (views.MAX_BYTES + 1), b"", "{}"):
        with pytest.raises(ValueError, match="bounded JSON bytes required"):
            views.describe(source, b"{}", views.OWNER_METHOD)

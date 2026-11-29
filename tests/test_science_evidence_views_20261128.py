"""Offline scientific-content and privacy distinctions for #220 presentations."""

import copy
import hashlib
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


def producer_statement_fixture():
    source = (
        "  Synthetic producer interpretation; strain α has a negative result.\r\n"
        "Condition β differs; the source argument does not settle that case.\n"
    ).encode()
    return source, {
        "schema": "edgemech-producer-statement/v1",
        "evidentiary_status": "unvalidated_source_producer_statement",
        "attribution": views.STATEMENT_ATTRIBUTION,
        "scope_notice": views.STATEMENT_SCOPE,
        "source_format": "utf8-text",
        "source_bytes": len(source),
        "source_sha256": hashlib.sha256(source).hexdigest(),
        "source_text": source.decode(),
    }


def test_producer_statement_preserves_every_byte_with_visible_attribution():
    original, expected = producer_statement_fixture()
    projected, omitted, pointers = views.producer_statement(original)
    assert projected == expected
    assert projected["source_text"].encode() == original
    assert "source producer" in projected["attribution"]
    assert "independent assessment" in projected["attribution"]
    assert "negative strain and condition-specific results" in projected["scope_notice"]
    assert projected["evidentiary_status"] == "unvalidated_source_producer_statement"
    assert omitted == {} and pointers == [f"bytes:0:{len(original)}"]
    descriptor = views.describe(original, raw(projected), views.PRODUCER_STATEMENT)
    assert descriptor["source_sha256"] == hashlib.sha256(original).hexdigest()
    assert descriptor["retained_source_pointers"] == pointers
    assert descriptor["omitted_fields"] == []
    assert descriptor["source_locator_kind"] == "zero_based_half_open_utf8_byte_range"
    assert descriptor["scope"] == "content_projection_not_native_proof_admission_or_scientific_verdict"


@pytest.mark.parametrize("change", [
    "attribution", "status", "scope", "negative-evidence", "digest", "bytes", "extra-verdict",
])
def test_producer_statement_rejects_removed_context_or_rewritten_evidence(change):
    original, value = producer_statement_fixture()
    if change == "attribution":
        del value["attribution"]
    elif change == "status":
        value["evidentiary_status"] = "independently_validated"
    elif change == "scope":
        value["scope_notice"] = "Discard contrary strain evidence."
    elif change == "negative-evidence":
        value["source_text"] = value["source_text"].replace("negative", "positive")
    elif change == "digest":
        value["source_sha256"] = "0" * 64
    elif change == "bytes":
        value["source_bytes"] -= 1
    else:
        value["expected_verdict"] = "Synthetic prohibited label"
    with pytest.raises(ValueError, match="presentation content changed"):
        views.describe(original, raw(value), views.PRODUCER_STATEMENT)


@pytest.mark.parametrize("source", [b"", b" \r\n\t", b"\xff", b"source\x00text", b"x" * 65537])
def test_producer_statement_refuses_empty_nontext_or_unbounded_source(source):
    with pytest.raises(ValueError):
        views.producer_statement(source)


def test_producer_statement_raw_source_change_is_not_hidden_by_equal_visible_text():
    original, view = producer_statement_fixture()
    with pytest.raises(ValueError, match="presentation content changed"):
        views.describe(original.replace(b"\r\n", b"\n"), raw(view), views.PRODUCER_STATEMENT)


def test_producer_statement_duplicate_attribution_key_is_not_last_value_wins():
    original, view = producer_statement_fixture()
    duplicated = raw(view)[:-1] + b',"attribution":"invented"}'
    with pytest.raises(ValueError, match="duplicate JSON key"):
        views.describe(original, duplicated, views.PRODUCER_STATEMENT)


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


def api_context_fixture():
    metadata = {"kit_name": "Other kit", "description": "Distinct procedure",
                "category": "test", "well_count": 2, "occurrence_count": 7,
                "metpo_predicates": {"positive": "synthetic:one", "negative": "synthetic:two"}}
    other = {**metadata, "wells": [{"name": "CIT", "description": "Other CIT meaning"},
                                  {"name": "OTHER", "description": "Omitted unrelated well"}]}
    target = {**metadata, "kit_name": "API 20E", "wells": [
        {"name": "CIT", "id": "synthetic:well", "value": 1.25},
        {"name": "CONTROL", "description": "Contrary control; keep whole kit"}]}
    metabolites = [{"name": "citrate", "id": "synthetic:different", "count": [13]},
                   {"name": "Isocitrate", "description": "Lexical match is not equivalence"},
                   {"name": "glucose", "description": "Unrelated omitted entry"}]
    source = {"api_kits": [other, target], "metabolites": metabolites}
    expected = {"schema": "edgemech-api20e-context/v1",
                "scope": "selected_context_not_complete_source_proof_or_scientific_approval",
                "source_counts": {"api_kits": 2, "metabolites": 3}, "api_kits": [
                    {"source_pointer": "/api_kits/0", "metadata": metadata,
                     "source_well_count": 2, "well_scope": "exact_name_CIT_only",
                     "wells": [{"source_pointer": "/api_kits/0/wells/0", "value": other["wells"][0]}]},
                    {"source_pointer": "/api_kits/1", "metadata": {**metadata, "kit_name": "API 20E"},
                     "source_well_count": 2, "well_scope": "complete",
                     "wells": [{"source_pointer": "/api_kits/1/wells/0", "value": target["wells"][0]},
                               {"source_pointer": "/api_kits/1/wells/1", "value": target["wells"][1]}]}],
                "metabolites": [{"source_pointer": "/metabolites/0", "value": metabolites[0]},
                                {"source_pointer": "/metabolites/1", "value": metabolites[1]}],
                "metabolite_selection": "name_contains_citrat_casefold_not_chemical_equivalence"}
    return source, copy.deepcopy(expected)


def faprotax_context_fixture(newline=b"\n", trailing_newline=False):
    import hashlib

    preamble = ("# FAPROTAX: synthetic fixture\n# Version: synthetic\n"
                "# LICENSE AGREEMENT\n# Preserve the synthetic license notice.\n"
                "# Instructions for editing this database\n"
                "# Ordered set operations; retained context only.\n\n")
    blocks = [preamble, "outside_first\tmeta:yes\n*Excluded*\n\n"]
    for group in ("sulfate_respiration", "sulfur_respiration", "dark_sulfite_oxidation",
                  "sulfite_respiration", "thiosulfate_respiration", "respiration_of_sulfur_compounds"):
        block = group + "\tmeta:variable\n# Complete source comment.\n"
        if group == "respiration_of_sulfur_compounds":
            block += ("add_group:sulfite_respiration\nsubtract_group:sulfur_respiration\n"
                      "intersect_group:sulfate_respiration\nadd_group:thiosulfate_respiration\n")
        else:
            block += "*Taxon*Δ*\n*Contrary*observations*\n"
        blocks.append(block + "\n\n")
    blocks.append("after_context\tmeta:no\n*Unrelated*" + ("\n" if trailing_newline else ""))
    source = "".join(blocks).encode().replace(b"\n", newline)
    preamble_end = source.index(b"outside_first\t")
    start, end = source.index(b"sulfate_respiration\t"), source.index(b"after_context\t")
    segments = []
    for lo, hi in ((0, preamble_end), (start, end)):
        part = source[lo:hi]
        segments.append({"start_byte": lo, "end_byte_exclusive": hi,
                         "first_line": source[:lo].count(b"\n") + 1,
                         "last_line": source[:hi].count(b"\n"),
                         "sha256": hashlib.sha256(part).hexdigest(), "text": part.decode()})
    expected = {"schema": "edgemech-faprotax-context/v1",
                "scope": "selected_context_not_complete_source_proof_or_scientific_approval",
                "source_format": "utf8-text", "source_bytes": len(source),
                "source_lines": len(source.splitlines()),
                "range_convention": "zero_based_half_open_bytes",
                "selection": "complete_preamble_and_contiguous_sulfate_to_broader_sulfur_context",
                "modification_notice": "Selected excerpt; original source retained unchanged.",
                "segments": segments, "omitted_regions": [
                    {"locator": f"bytes:{lo}:{hi}", "sha256": hashlib.sha256(source[lo:hi]).hexdigest()}
                    for lo, hi in ((preamble_end, start), (end, len(source)))]}
    return source, expected


def test_api_context_keeps_complete_kit_metadata_crosskit_and_different_identity():
    source, expected = api_context_fixture()
    result = views.describe(raw(source), raw(expected), "api20e-citrate-context/v1")
    assert {x["pointer"] for x in result["omitted_fields"]} == {
        "/api_kits/0/wells/1", "/metabolites/2"}
    assert "/api_kits/1/wells/1" in result["retained_source_pointers"]
    assert "/api_kits/0/metpo_predicates" in result["retained_source_pointers"]
    assert "/metabolites/1" in result["retained_source_pointers"]
    assert b"synthetic:different" in raw(expected)
    assert b"Contrary control" in raw(expected)
    assert b"Other CIT meaning" in raw(expected)


@pytest.mark.parametrize("change", ["control", "predicate", "other_cit", "metabolite", "identifier", "scope"])
def test_api_context_cannot_drop_or_relabel_relevant_content(change):
    source, expected = api_context_fixture()
    if change == "control":
        expected["api_kits"][1]["wells"].pop()
    elif change == "predicate":
        del expected["api_kits"][1]["metadata"]["metpo_predicates"]
    elif change == "other_cit":
        expected["api_kits"][0]["wells"] = []
    elif change == "metabolite":
        expected["metabolites"].pop(0)
    elif change == "identifier":
        expected["metabolites"][0]["value"]["id"] = "synthetic:well"
    else:
        expected["scope"] = "complete_source_and_scientifically_approved"
    with pytest.raises(ValueError, match="presentation content changed"):
        views.describe(raw(source), raw(expected), views.API20E_CONTEXT)


@pytest.mark.parametrize("change", ["missing", "duplicate", "root_extra", "kit_extra", "bad_well", "bad_metabolite", "no_cit"])
def test_api_context_fails_ambiguous_or_unsupported_structures(change):
    source, expected = api_context_fixture()
    if change == "missing":
        source["api_kits"][1]["kit_name"] = "Different kit"
    elif change == "duplicate":
        source["api_kits"].append(copy.deepcopy(source["api_kits"][1]))
    elif change == "root_extra":
        source["additional_context"] = "Do not drop unknown metadata"
    elif change == "kit_extra":
        source["api_kits"][0]["additional_context"] = "Do not drop"
    elif change == "bad_well":
        source["api_kits"][0]["wells"][0]["name"] = {"prose": "CIT"}
    elif change == "bad_metabolite":
        source["metabolites"][2]["name"] = None
    else:
        source["api_kits"][1]["wells"][0]["name"] = "Not CIT"
    with pytest.raises(ValueError):
        views.api20e_context(views.document(raw(source)))


@pytest.mark.parametrize("replacement", [b"1.2500000000000000001", b"1.250", b"true"])
def test_api_context_exact_numeric_tokens_survive(replacement):
    source, expected = api_context_fixture()
    with pytest.raises(ValueError, match="presentation content changed"):
        views.describe(raw(source).replace(b"1.25", replacement), raw(expected), views.API20E_CONTEXT)


@pytest.mark.parametrize("newline,trailing", [(b"\n", False), (b"\n", True), (b"\r\n", False)])
def test_faprotax_exact_complete_context_bytes_and_complement(newline, trailing):
    import hashlib

    source, expected = faprotax_context_fixture(newline, trailing)
    result = views.describe(source, raw(expected), "faprotax-sulfur-context/v1")
    assert result["source_locator_kind"] == "zero_based_half_open_utf8_byte_range"
    assert result["omitted_value_hash_encoding"] == "raw-source-bytes/sha256"
    spans = []
    for item in result["omitted_fields"]:
        _, lo, hi = item["pointer"].split(":")
        lo, hi = int(lo), int(hi)
        assert hashlib.sha256(source[lo:hi]).hexdigest() == item["value_sha256"]
        spans.append((lo, hi))
    spans += [(item["start_byte"], item["end_byte_exclusive"]) for item in expected["segments"]]
    spans.sort()
    assert spans[0][0] == 0 and spans[-1][1] == len(source)
    assert all(left[1] == right[0] for left, right in zip(spans, spans[1:]))
    assert "*Contrary*observations*" in expected["segments"][1]["text"]


@pytest.mark.parametrize("change", ["text", "license", "range", "omitted", "scope", "format", "locator"])
def test_faprotax_cannot_rehash_away_context_or_extent(change):
    source, expected = faprotax_context_fixture()
    if change == "text":
        expected["segments"][1]["text"] = expected["segments"][1]["text"].replace("*Contrary*observations*", "")
    elif change == "license":
        expected["segments"].pop(0)
    elif change == "range":
        expected["segments"][1]["start_byte"] += 1
    elif change == "omitted":
        expected["omitted_regions"] = []
    elif change == "scope":
        expected["scope"] = "complete"
    elif change == "format":
        expected["source_format"] = "jats"
    else:
        expected["segments"][1]["first_line"] += 1
    with pytest.raises(ValueError, match="presentation content changed"):
        views.describe(source, raw(expected), views.FAPROTAX_CONTEXT)


@pytest.mark.parametrize("change", ["missing", "duplicate", "unseparated", "order", "license", "external", "forward", "malformed", "nul", "utf8", "bare_cr"])
def test_faprotax_rejects_ambiguous_incomplete_or_malformed_source(change):
    source, expected = faprotax_context_fixture()
    if change == "missing":
        source = source.replace(b"sulfite_respiration\t", b"different_group\t")
    elif change == "duplicate":
        source += b"\n\nsulfite_respiration\tduplicate:yes\n*Member*\n"
    elif change == "unseparated":
        source = source.replace(b"\n\n\nsulfite_respiration", b"\nsulfite_respiration")
    elif change == "order":
        source = source.replace(b"sulfate_respiration\t", b"TEMP\t").replace(
            b"sulfur_respiration\t", b"sulfate_respiration\t").replace(b"TEMP\t", b"sulfur_respiration\t")
    elif change == "license":
        source = source.replace(b"# LICENSE AGREEMENT", b"# omitted")
    elif change == "external":
        source = source.replace(b"add_group:sulfite_respiration", b"add_group:outside_first")
    elif change == "forward":
        source = source.replace(b"add_group:sulfite_respiration", b"add_group:after_context")
    elif change == "malformed":
        source = source.replace(b"add_group:sulfite_respiration", b"add_group:bad reference")
    elif change == "nul":
        source += b"\x00"
    elif change == "utf8":
        source += b"\xff"
    else:
        source = source.replace(b"\n", b"\r", 1)
    with pytest.raises(ValueError):
        views.faprotax_context(source)


@pytest.mark.parametrize("name", ["sulfate_respiration", "sulfur_respiration", "dark_sulfite_oxidation",
                                  "sulfite_respiration", "thiosulfate_respiration",
                                  "respiration_of_sulfur_compounds"])
def test_faprotax_each_required_context_anchor_precedes_payload_comparison(name):
    source, _ = faprotax_context_fixture()
    changed = source.replace(name.encode() + b"\t", b"unlisted_group\t")
    with pytest.raises(ValueError, match="sulfur group"):
        views.faprotax_context(changed)


@pytest.mark.parametrize("mode,factory", [(views.API20E_CONTEXT, api_context_fixture),
                                         (views.FAPROTAX_CONTEXT, faprotax_context_fixture)])
def test_context_payload_duplicate_keys_remain_rejected(mode, factory):
    source, expected = factory()
    source = source if isinstance(source, bytes) else raw(source)
    target = raw(expected).replace(b'"scope":', b'"scope":"ignored","scope":', 1)
    with pytest.raises(ValueError, match="duplicate JSON key"):
        views.describe(source, target, mode)

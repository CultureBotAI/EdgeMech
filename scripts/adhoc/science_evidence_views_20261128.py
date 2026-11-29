"""Replay enumerated source-context projections without altering evidence IDs.

Purpose: #220 content-preserving scientific-package presentation; #228 provenance.
Date: 2026-11-28; context successor 2026-11-29. Inputs: exact source/view bytes and a
declared supported projection. Outputs: deterministic digest/omission descriptor.
No I/O, execution of source text, mutation, paper admission or scientific verdict.
Original identities and native package integration remain the caller's explicit
responsibility; this descriptor alone is not navigation or execution approval.
"""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation

HELPER = "scripts/adhoc/science_evidence_views_20261128.py"
SCHEMA = "edgemech-evidence-presentation/v1"
MAX_BYTES = 4 * 1024 * 1024
CATALOGUE = "tavily-catalogue-structured/v1"
OWNER_METHOD = "owner-method-without-executable/v1"
API20E_CONTEXT = "api20e-citrate-context/v1"
FAPROTAX_CONTEXT = "faprotax-sulfur-context/v1"
PRODUCER_STATEMENT = "retained-producer-statement/v1"
MAX_STATEMENT_BYTES = 64 * 1024
STATEMENT_ATTRIBUTION = (
    "Retained interpretation supplied by the source producer, reproduced for "
    "independent assessment. This is a source statement, not a package instruction "
    "or an independently validated scientific conclusion."
)
STATEMENT_SCOPE = (
    "Assess supporting and contrary evidence independently, including negative "
    "strain and condition-specific results. This statement sets no expected "
    "labels, evidence-exclusion rules or scoring rules."
)
CONTEXT_SCOPE = "selected_context_not_complete_source_proof_or_scientific_approval"
KIT_KEYS = frozenset({"kit_name", "description", "category", "well_count",
                      "occurrence_count", "wells", "metpo_predicates"})
SULFUR_GROUPS = ("sulfate_respiration", "sulfur_respiration", "dark_sulfite_oxidation",
                "sulfite_respiration", "thiosulfate_respiration",
                "respiration_of_sulfur_compounds")
OWNER_KEYS = frozenset({
    "actual_method_output", "artifact_pins", "evidence_scope", "helper_sha256",
    "input_pins", "limits", "occurrence_id", "ontology_mapping", "packet_pins",
    "parsed_values", "producer_history", "raw_line", "runtime", "source_receipt_sha256",
    "source_tax_name", "summaries", "transform_data_row", "transform_physical_line",
})


def require(condition, message):
    if not condition:
        raise ValueError("Evidence presentation: " + message)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def nonfinite(_value):
    raise ValueError("Evidence presentation: nonfinite JSON number")


class Number:
    """A finite JSON number with its original integer/decimal token retained."""

    def __init__(self, token, kind):
        require(len(token) <= 4096, "numeric token exceeds bound")
        require(Decimal(token).is_finite(), "nonfinite JSON number")
        self.token, self.kind = token, kind


def document(raw):
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, "bounded JSON bytes required")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                          parse_int=lambda token: Number(token, "integer"),
                          parse_float=lambda token: Number(token, "decimal"),
                          parse_constant=nonfinite)
    except (UnicodeError, json.JSONDecodeError, InvalidOperation, RecursionError):
        raise ValueError("Evidence presentation: malformed or excessive JSON") from None


def tagged(value):
    """Exact JSON values with bool/int and decimal precision/sign distinguished."""
    if isinstance(value, dict):
        return ["object", [[key, tagged(value[key])] for key in sorted(value)]]
    if isinstance(value, list):
        return ["array", [tagged(item) for item in value]]
    if isinstance(value, Number):
        return [value.kind, value.token]
    if value is None:
        return ["null"]
    if type(value) is bool:
        return ["boolean", value]
    if type(value) is int:
        return ["integer", str(value)]
    require(isinstance(value, str), "unsupported JSON value")
    return ["string", value]


def value_digest(value):
    encoded = json.dumps(tagged(value), ensure_ascii=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def text(value):
    return isinstance(value, str) and bool(value)


def catalogue(original):
    require(isinstance(original, dict) and set(original) == {"tool", "arguments", "result"},
            "unsupported catalogue envelope")
    require(original["tool"] == "mcp__tavily__tavily_tavily_extract", "wrong catalogue tool")
    args, result = original["arguments"], original["result"]
    require(isinstance(args, dict) and set(args) == {"urls", "format"}
            and args["format"] == "text" and isinstance(args["urls"], list)
            and len(args["urls"]) == 1 and text(args["urls"][0]), "unsupported catalogue request")
    require(isinstance(result, dict) and set(result) == {"content", "structuredContent", "isError"}
            and result["isError"] is False, "catalogue response is not successful")
    content, structured = result["content"], result["structuredContent"]
    require(isinstance(content, list) and len(content) == 1
            and isinstance(content[0], dict) and set(content[0]) == {"type", "text"}
            and content[0]["type"] == "text" and text(content[0]["text"]),
            "unsupported encoded catalogue response")
    require(isinstance(structured, dict) and set(structured) == {
        "results", "failed_results", "response_time", "request_id", "auth_mode"},
        "unsupported structured catalogue response")
    duplicate = document(content[0]["text"].encode("utf-8"))
    require(tagged(duplicate) == tagged(structured), "catalogue representations disagree")
    require(structured["failed_results"] == [] and isinstance(structured["results"], list)
            and len(structured["results"]) == 1, "catalogue result is failed or ambiguous")
    item = structured["results"][0]
    require(isinstance(item, dict) and set(item) == {"url", "title", "raw_content", "images"}
            and item["url"] == args["urls"][0] and text(item["title"])
            and text(item["raw_content"]) and isinstance(item["images"], list)
            and all(text(value) for value in item["images"]), "invalid catalogue content")
    elapsed = structured["response_time"]
    require(isinstance(elapsed, Number) and Decimal(elapsed.token) >= 0
            and text(structured["request_id"]) and text(structured["auth_mode"]),
            "invalid catalogue operational metadata")
    payload = {key: structured[key] for key in ("results", "failed_results")}
    omitted = {"/tool": original["tool"], "/arguments": args,
               "/result/content": content, "/result/isError": result["isError"]}
    omitted.update({"/result/structuredContent/" + key: structured[key]
                    for key in ("response_time", "request_id", "auth_mode")})
    return payload, omitted, ["/result/structuredContent/results",
                              "/result/structuredContent/failed_results"]


def owner_method(original):
    require(isinstance(original, dict) and set(original) == OWNER_KEYS,
            "unsupported owner-method result")
    runtime = original["runtime"]
    require(isinstance(runtime, dict) and set(runtime) == {"executable", "python"}
            and text(runtime["executable"]) and runtime["executable"].startswith("/")
            and text(runtime["python"]), "invalid historical runtime")
    require(text(original["evidence_scope"]) and isinstance(original["limits"], list)
            and original["limits"] and all(text(value) for value in original["limits"]),
            "missing historical evidence limits")
    payload = {**original, "runtime": {"python": runtime["python"]}}
    retained = ["/" + key for key in sorted(OWNER_KEYS - {"runtime"})] + ["/runtime/python"]
    return payload, {"/runtime/executable": runtime["executable"]}, retained


def api20e_context(original):
    """A fixed lexical context profile; no inferred chemical or assay equivalence."""
    require(isinstance(original, dict) and set(original) == {"api_kits", "metabolites"},
            "unsupported assay metadata root")
    kits, metabolites = original["api_kits"], original["metabolites"]
    require(isinstance(kits, list) and 0 < len(kits) <= 256
            and isinstance(metabolites, list) and len(metabolites) <= 10000,
            "unsupported assay metadata arrays")
    selected, omitted, retained, names = [], {}, [], set()
    for i, kit in enumerate(kits):
        require(isinstance(kit, dict) and set(kit) == KIT_KEYS and text(kit["kit_name"]),
                "unsupported kit structure")
        name = kit["kit_name"]
        require(name not in names, "ambiguous kit identity")
        names.add(name)
        wells = kit["wells"]
        require(isinstance(wells, list) and len(wells) <= 4096
                and isinstance(kit["metpo_predicates"], dict), "unsupported kit context")
        pointer = f"/api_kits/{i}"
        metadata = {key: kit[key] for key in sorted(KIT_KEYS - {"wells"})}
        retained.extend(pointer + "/" + key for key in metadata)
        visible = []
        for j, well in enumerate(wells):
            require(isinstance(well, dict) and text(well.get("name")), "invalid well identity")
            location = pointer + f"/wells/{j}"
            if name == "API 20E" or well["name"] == "CIT":
                visible.append({"source_pointer": location, "value": well})
                retained.append(location)
            else:
                omitted[location] = well
        selected.append({"source_pointer": pointer, "metadata": metadata,
                         "source_well_count": len(wells), "wells": visible,
                         "well_scope": "complete" if name == "API 20E" else "exact_name_CIT_only"})
    require("API 20E" in names, "missing API 20E kit")
    target = kits[next(i for i, kit in enumerate(kits) if kit["kit_name"] == "API 20E")]
    require(any(well["name"] == "CIT" for well in target["wells"]), "missing target CIT context")
    selected_metabolites = []
    for i, metabolite in enumerate(metabolites):
        require(isinstance(metabolite, dict) and text(metabolite.get("name")),
                "invalid metabolite identity")
        pointer = f"/metabolites/{i}"
        if "citrat" in metabolite["name"].casefold():
            selected_metabolites.append({"source_pointer": pointer, "value": metabolite})
            retained.append(pointer)
        else:
            omitted[pointer] = metabolite
    payload = {"schema": "edgemech-api20e-context/v1", "scope": CONTEXT_SCOPE,
               "source_counts": {"api_kits": len(kits), "metabolites": len(metabolites)},
               "api_kits": selected, "metabolites": selected_metabolites,
               "metabolite_selection": "name_contains_citrat_casefold_not_chemical_equivalence"}
    return payload, omitted, retained


def faprotax_context(raw):
    """Keep exact preamble and complete contiguous sulfur context, never evaluate it."""
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, "bounded text bytes required")
    try:
        decoded = raw.decode("utf-8")
    except UnicodeError:
        raise ValueError("Evidence presentation: invalid UTF-8 text") from None
    require("\x00" not in decoded, "NUL text is unsupported")
    lines = raw.splitlines(keepends=True)
    content, offsets = [], [0]
    for i, line in enumerate(lines):
        require(i == len(lines) - 1 or line.endswith(b"\n"), "unsupported text line ending")
        plain = line[:-2] if line.endswith(b"\r\n") else line.removesuffix(b"\n")
        require(b"\r" not in plain, "unsupported text line ending")
        content.append(plain)
        offsets.append(offsets[-1] + len(line))
    require(offsets[-1] == len(raw), "text split changed bytes")
    noncomments = [i for i, line in enumerate(content)
                   if line.strip() and not line.lstrip().startswith(b"#")]
    require(noncomments, "missing functional groups")
    first = noncomments[0]
    preamble = raw[:offsets[first]]
    require(preamble.startswith(b"# FAPROTAX:") and b"# Version:" in preamble
            and b"# LICENSE AGREEMENT" in preamble
            and b"# Instructions for editing this database" in preamble,
            "missing complete FAPROTAX preamble")
    headers = {}
    for i in noncomments:
        match = re.fullmatch(rb"([A-Za-z][A-Za-z0-9_]*)(?:[ \t]+[^\r\n]*)?", content[i])
        if match and (i == first or not content[i - 1].strip()):
            headers.setdefault(match[1].decode("ascii"), []).append(i)
    for name in SULFUR_GROUPS:
        # Even an unseparated duplicate anchor is ambiguous and must not be hidden.
        anchors = [i for i, line in enumerate(content)
                   if re.fullmatch(re.escape(name.encode()) + rb"(?:[ \t]+[^\r\n]*)?", line)]
        require(len(anchors) == 1 and headers.get(name) == anchors,
                "missing, duplicated or unseparated sulfur group")
    starts = [headers[name][0] for name in SULFUR_GROUPS]
    require(starts == sorted(starts) and starts[0] > first, "sulfur group order changed")
    beginning, last = starts[0], starts[-1]
    following = sorted(i for positions in headers.values() for i in positions if i > last)
    end = following[0] if following else len(lines)
    local = {name: positions for name, positions in headers.items()
             if any(beginning <= i < end for i in positions)}
    require(all(len(positions) == 1 for positions in local.values()), "ambiguous context group")
    for i in range(beginning, end):
        line = content[i].strip()
        if line.startswith((b"add_group:", b"subtract_group:", b"intersect_group:")):
            match = re.fullmatch(rb"(?:add_group|subtract_group|intersect_group):"
                                 rb"([A-Za-z][A-Za-z0-9_]*)[ \t]*(?:#.*)?", line)
            require(match is not None, "malformed set-operation reference")
            dependency = match[1].decode("ascii")
            require(dependency in local and local[dependency][0] < i,
                    "external or forward set-operation dependency")
    ranges = [(0, first), (beginning, end)]
    segments, retained = [], []
    for start, stop in ranges:
        low, high = offsets[start], offsets[stop]
        segment = raw[low:high]
        retained.append(f"bytes:{low}:{high}")
        segments.append({"start_byte": low, "end_byte_exclusive": high,
                         "first_line": start + 1, "last_line": stop,
                         "sha256": hashlib.sha256(segment).hexdigest(),
                         "text": segment.decode("utf-8")})
    omitted = {}
    for low, high in ((offsets[first], offsets[beginning]), (offsets[end], len(raw))):
        if low < high:
            omitted[f"bytes:{low}:{high}"] = raw[low:high]
    payload = {"schema": "edgemech-faprotax-context/v1", "scope": CONTEXT_SCOPE,
               "source_format": "utf8-text", "source_bytes": len(raw),
               "source_lines": len(lines), "range_convention": "zero_based_half_open_bytes",
               "selection": "complete_preamble_and_contiguous_sulfate_to_broader_sulfur_context",
               "modification_notice": "Selected excerpt; original source retained unchanged.",
               "segments": segments,
               "omitted_regions": [{"locator": key, "sha256": hashlib.sha256(value).hexdigest()}
                                   for key, value in omitted.items()]}
    return payload, omitted, retained


def producer_statement(raw):
    """Carry a caller-reviewed producer statement without changing its bytes.

    The enumerated mode is an external reviewed classification, not a detector
    of authorship or truth. Original source/version/case binding is supplied by
    the native presentation directory; this view grants no proof admission.
    """
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_STATEMENT_BYTES,
            "bounded producer-statement bytes required")
    try:
        statement = raw.decode("utf-8")
    except UnicodeError:
        raise ValueError("Evidence presentation: invalid producer-statement UTF-8") from None
    require(statement.strip() and all(char.isprintable() or char in "\t\r\n"
                                      for char in statement),
            "empty or nontext producer statement")
    payload = {
        "schema": "edgemech-producer-statement/v1",
        "evidentiary_status": "unvalidated_source_producer_statement",
        "attribution": STATEMENT_ATTRIBUTION,
        "scope_notice": STATEMENT_SCOPE,
        "source_format": "utf8-text",
        "source_bytes": len(raw),
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "source_text": statement,
    }
    return payload, {}, [f"bytes:0:{len(raw)}"]


def describe(original_raw, presentation_raw, mode):
    """Verify exact content and return hashes only, never omitted private values."""
    require(isinstance(mode, str) and mode in {
        CATALOGUE, OWNER_METHOD, API20E_CONTEXT, FAPROTAX_CONTEXT, PRODUCER_STATEMENT},
            "unsupported projection mode")
    byte_modes = {FAPROTAX_CONTEXT: faprotax_context, PRODUCER_STATEMENT: producer_statement}
    if mode in byte_modes:
        projected, omitted, retained = byte_modes[mode](original_raw)
    else:
        original = document(original_raw)
        projected, omitted, retained = {
            CATALOGUE: catalogue, OWNER_METHOD: owner_method, API20E_CONTEXT: api20e_context,
        }[mode](original)
    presentation = document(presentation_raw)
    require(tagged(projected) == tagged(presentation), "presentation content changed")
    result = {
        "schema": SCHEMA, "mode": mode,
        "source_sha256": hashlib.sha256(original_raw).hexdigest(),
        "presentation_sha256": hashlib.sha256(presentation_raw).hexdigest(),
        "retained_source_pointers": retained,
        "omitted_fields": [{"pointer": pointer, "value_sha256": hashlib.sha256(value).hexdigest()
                            if mode == FAPROTAX_CONTEXT else value_digest(value)}
                           for pointer, value in sorted(omitted.items())],
        "omitted_value_hash_encoding": "type-tagged-json/v1; sorted keys; ASCII; compact separators",
        "scope": "content_projection_not_native_proof_admission_or_scientific_verdict",
    }
    if mode in byte_modes:
        result["source_locator_kind"] = "zero_based_half_open_utf8_byte_range"
        result["omitted_value_hash_encoding"] = "raw-source-bytes/sha256"
    return result

"""Synthetic OBO modifier occurrence tests; no retained scientific source input."""
import hashlib
import json
import os
from pathlib import Path

import pytest

from edgemech import authority_definition_candidate as definition
from edgemech import authority_fact_candidate as fact

VERSION = "https://example.invalid/synthetic-obo/releases/2026-12-02/example.obo"
ENTITY = "SYN:1"


def source(suffix):
    return (
        "format-version: 1.2\n"
        f"data-version: {VERSION}\n\n"
        "[Term]\n"
        "id: SYN:1\n"
        "name: Synthetic selected term\n"
        f'def: "Synthetic definition." {suffix}\n'
        "is_a: SYN:2 ! Synthetic parent\n\n"
        "[Term]\n"
        "id: SYN:2\n"
        "name: Synthetic direct parent\n"
        'def: "Synthetic parent definition." []\n'
    ).encode()


def descriptor(raw):
    return {
        "profile": definition.PROFILE,
        "format": "obo_definition",
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "entity": ENTITY,
        "version": {"kind": "embedded", "value": VERSION},
        "selector": {"collection": "Term", "key": ENTITY, "field": "def"},
    }


def extract(suffix):
    raw = source(suffix)
    return definition.extract_definition_candidate(raw, descriptor(raw))


def fingerprints(values):
    return [hashlib.sha256(value.encode()).hexdigest() for value in values]


def modifiers(result):
    return result["definition_field"]["modifiers"]


def test_exact_selected_module_origin():
    actual = Path(definition.__file__).resolve()
    default = Path(__file__).resolve().parents[1] / "src/edgemech/authority_definition_candidate.py"
    assert actual == Path(os.environ.get("EXPECTED_DEFINITION_PATH", default)).resolve()
    expected_sha = os.environ.get("EXPECTED_DEFINITION_SHA")
    if expected_sha is not None:
        assert hashlib.sha256(actual.read_bytes()).hexdigest() == expected_sha
    assert Path(fact.__file__).resolve().parent == actual.parent


def test_repeated_key_distinct_values():
    values = ["SYN:alpha", "SYN:beta", "SYN:gamma", "SYN:delta", "SYN:epsilon"]
    suffix = '[] {' + ", ".join(f'IAO:0000119="{value}"' for value in values) + "}"
    result = extract(suffix)
    rows = modifiers(result)
    assert len(rows) == 5
    assert [row["key"] for row in rows] == ["IAO:0000119"] * 5
    assert [row["value"]["value_sha256"] for row in rows] == fingerprints(values)
    assert [row["reference"] for row in rows] == values
    assert all(row["inspected"] is False for row in rows)
    assert result["mapping_context"]["modifiers"] == rows
    assert result["external_references_inspected"] is False
    assert result["semantic_coverage"] == "REQUIRES_INDEPENDENT_REVIEW"


def test_identical_repeated_pair_preserves_multiplicity():
    result = extract('[] {IAO:0000119="SYN:alpha", IAO:0000119="SYN:alpha"}')
    rows = modifiers(result)
    assert len(rows) == 2
    assert rows[0] == rows[1]
    assert len(result["mapping_context"]["modifiers"]) == 2


def test_reordered_repeated_modifiers_preserve_occurrence_order():
    forward = modifiers(extract('[] {IAO:0000119="SYN:alpha", IAO:0000119="SYN:beta"}'))
    reverse = modifiers(extract('[] {IAO:0000119="SYN:beta", IAO:0000119="SYN:alpha"}'))
    assert forward == list(reversed(reverse))
    assert forward != reverse
    assert len(forward) == len(reverse) == 2


def test_distinct_keys_control_and_old_shape_parity():
    result = extract('[SYN:xref] {IAO:0000119="SYN:alpha", SYN:other="SYN:beta"}')
    assert [row["key"] for row in modifiers(result)] == ["IAO:0000119", "SYN:other"]
    assert len(result["contexts"]) == 2
    assert result["contexts"][0]["locator"]["key"] == "SYN:1"
    assert result["contexts"][1]["locator"]["key"] == "SYN:2"
    assert result["original_generating_version"] == "NOT_ESTABLISHED"
    output = os.environ.get("SYNTHETIC_DISTINCT_CONTROL")
    if output:
        with open(output, "x", encoding="utf-8") as stream:
            json.dump(result, stream, sort_keys=True, separators=(",", ":"), allow_nan=False)


@pytest.mark.parametrize("suffix", ["[]", "[] {}"])
def test_empty_modifiers_remain_accepted(suffix):
    assert modifiers(extract(suffix)) == []


@pytest.mark.parametrize(
    ("suffix", "message"),
    [
        ('[] {IAO:0000119 "SYN:alpha"}', "Malformed OBO modifier"),
        ('[] {plain="SYN:alpha"}', "Invalid definition-context identifier"),
        ("[] {IAO:0000119=SYN:alpha}", "Malformed quoted OBO literal"),
        ('[] {IAO:0000119="SYN:alpha" extra}', "Trailing OBO modifier data"),
        ('[] {IAO:0000119="SYN:alpha"', "Expected complete OBO xref/modifier suffix"),
        ('[] {IAO:0000119="SYN:alpha",}', "Malformed OBO reference list"),
        ('[] {IAO:0000119="SYN:alpha"} extra', "Expected complete OBO xref/modifier suffix"),
        ('[] {IAO:0000119="SYN:alpha\\q"}', "Malformed quoted OBO literal"),
    ],
)
def test_malformed_modifier_boundaries_still_refuse(suffix, message):
    with pytest.raises(definition.DefinitionReplayError, match=message):
        extract(suffix)


def test_duplicate_xref_still_refused():
    with pytest.raises(definition.DefinitionReplayError, match="Duplicate OBO definition xref"):
        extract("[SYN:xref, SYN:xref]")


def test_duplicate_json_key_still_refused():
    with pytest.raises(fact.FactReplayError, match="Duplicate mapping key"):
        json.loads('{"synthetic": 1, "synthetic": 2}', object_pairs_hook=fact.unique_keys)


@pytest.mark.parametrize("change", ["hash", "version", "entity", "selector", "parent"])
def test_identity_version_and_context_checks_still_refuse(change):
    raw = source("[]")
    selected = descriptor(raw)
    if change == "hash":
        selected["input_sha256"] = "0" * 64
    elif change == "version":
        selected["version"]["value"] = VERSION + "-other"
    elif change == "entity":
        selected["entity"] = "SYN:other"
    elif change == "selector":
        selected["selector"]["field"] = "name"
    else:
        raw = raw.replace(b"is_a: SYN:2 ! Synthetic parent", b"is_a: SYN:missing ! Synthetic parent")
        selected = descriptor(raw)
    with pytest.raises((definition.DefinitionReplayError, fact.FactReplayError)):
        definition.extract_definition_candidate(raw, selected)


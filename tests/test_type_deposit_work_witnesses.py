"""Boundaries and source identity cases for the 2026-12-12 deposit worklist."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from select_type_deposit_work_witnesses_20261212 import classify, matched_text  # noqa: E402


@pytest.mark.parametrize(("token", "text", "kind", "marker"), [
    ("ABC-M109", "(=ABC-M 109T).", "spacing_or_hyphen", "T"),
    ("DSM 201", "DSM 201<sup>T</sup>.", "exact_base", "<sup>T</sup>"),
    ("DSM 201", "DSM 201 <sup>T</sup>.", "exact_base", "<sup>T</sup>"),
    ("DSM 201", "DSM 201 T separately.", "exact_base", ""),
    ("DSM 201", "DSM 201(T).", "exact_base", "(T)"),
    ("ABC-009.2", "=ABC-009.2.", "exact_base", ""),
])
def test_actual_raw_spelling(token, text, kind, marker):
    hit = matched_text(token, text)
    assert hit["raw_spelling"] == text[hit["raw_start"]:hit["raw_end"]]
    assert (hit["match_class"], hit["type_marker"]) == (kind, marker)


@pytest.mark.parametrize("text", ["DSM 2013", "DSM 201.3", "DSM 201-A", "DSM 201/2",
                                  "X-DSM 201", '<p title="DSM 201">missing</p>'])
def test_false_prefix_or_attribute(text):
    assert not matched_text("DSM 201", text)


@pytest.mark.parametrize("token", ["DUMMY 12-34", "DUMMY 12 34"])
def test_cannot_merge_separate_numeric_components(token):
    assert not matched_text(token, "DUMMY 1234T")
    assert matched_text(token, "DUMMY 12 34T")["raw_spelling"] == "DUMMY 12 34T"


def test_other_work_pmid_is_excluded():
    record = {"General": {"BacDive-ID": 1}, "External links": {
        "@ref": 77, "culture collection no.": "ABC 30, DSM 9"},
        "Reference": [{"@id": 77, "pubmed": 42, "doi/url": "10.1234/x"}],
        "Name and taxonomic classification": {"type strain": "yes"}}
    row = {"field_pointer": "/0/External links/culture collection no.",
           "item_pointer": "/0/Reference/0", "native_doi_path": "/0/Reference/0/doi~1url",
           "doi": "10.1234/x", "_span": ("10.1234/x", 0, 9), "bacdive_id": 1,
           "deposit": "ABC 30", "owner_ref": 77, "ordinal": 88}
    assert classify(record, row, {("420", "x"): ("ABC 30", {})}) == (
        "no_matching_retained_med_abstract")

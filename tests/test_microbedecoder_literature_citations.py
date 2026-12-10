"""Check exact bibliography joins, DOI spans and measurement denominators."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import audit_microbedecoder_literature_citations_20261210 as audit  # noqa: E402


def test_exact_full_citation_required():
    row = {"fields": {"publications": "", "source_citation": "Full title. 1999."}, "references": {}}
    candidate = {"match_method": "europepmc_title_year", "resolved_doi": "doi:10.1234/example"}
    assert audit.assignment_evidence(row, {"Full title. 1999.": candidate}) == (
        "historical_candidate", ["10.1234/example"], "europepmc_title_year"
    )
    with pytest.raises(KeyError):
        audit.assignment_evidence(row, {"Full title. 1998.": candidate})


def test_literal_location_reopens_source_bytes():
    literal = "10.1234/TEST"
    ref = {"field": "source_citation", "start": 2, "end": 2 + len(literal), "raw": literal}
    row = {"fields": {"source_citation": "x " + literal}, "references": {"doi:10.1234/test": [ref]}}
    assert audit.assignment_evidence(row, {}) == ("literal", ["10.1234/test"], None)
    ref["start"] = 1
    with pytest.raises(ValueError, match="span"):
        audit.assignment_evidence(row, {})


def test_source_citation_control_bytes_and_replacement():
    assert audit.citation_text(b"ab\ncd\\ef\t\xff") == "ab\\ncd\\\\ef\\t\ufffd"


def test_key_overlap_and_covered_originals_are_counted_separately():
    in_roster = audit.resources("a", {"a"}, {"a": {"m1": [{"kind": "pdf"}, {"kind": "abstract"}], "m5": [{"kind": "abstract"}]}})
    outside = audit.resources("b", {"a"}, {})
    base = {"historical_488": False, "authored_191": False}
    result = audit.summarize([
        {**base, "route": "literal", "doi_keys": {"a": in_roster, "b": outside}},
        {**base, "route": "historical_candidate", "doi_keys": {"a": in_roster}},
    ])
    assert result["keys_on_both_routes"] == ["a"]
    assert result["union"]["doi_keys"] == 2
    assert result["union"]["typed_originals"] == 2
    assert result["union"]["verified_holdings"]["m1_body"] == {"keys": 1, "originals": 2}
    assert result["union"]["verified_holdings"]["m5_body"] == {"keys": 0, "originals": 0}
    assert result["union"]["unmeasured_keys"] == 1
    assert result["union"]["all_doi_keys_measured_originals"] == 1
    assert result["union"]["no_doi_keys_measured_originals"] == 0


def test_holdings_unmeasured_and_measured_absence_are_distinct():
    assert audit.resources("a", {"a"}, {})["hosts"] == {"m1": [], "m5": []}
    assert audit.resources("b", {"a"}, {})["hosts"] == {"m1": None, "m5": None}
    with pytest.raises(ValueError, match="outside"):
        audit.resources("b", {"a"}, {"b": {}})

"""Synthetic controls for the aggregate bibliographic reader on PR 1498, 2026-12-12."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from count_residual_numbered_reference_positions_20261212 import reference_profile


def profile(fields, *, extra=(), references=None):
    source = {
        "Culture and growth conditions": {"culture medium": fields},
        "Physiology and metabolism": {"antibiogram": list(extra)},
        "Reference": [{"@id": 1}, {"@id": 2}] if references is None else references,
    }
    return reference_profile(source, 0, {("/0/Reference/0", "1"): {"example.work"}})


def test_excluded_citation_does_not_become_an_alternative():
    state, stats, count, possible, common = profile(
        [{"link": "opaque", "growth": None, "@ref": 2}, {"@ref": 1, "growth": None}]
    )
    assert (state, count, possible, common) == ("single_without_literal", 1, set(), set())
    assert stats["excluded_fields_with_numbered_literal_doi"] == 1
    assert stats["numbered_tokens_without_literal_doi"] == 1


def test_second_route_and_non_doi_alternative_remain_visible():
    field = {"link": "opaque", "growth": None, "@ref": 1}
    extra = {"medium": "opaque", "growth": None, "@ref": 1}
    state, stats, count, possible, common = profile([field], extra=[extra])
    assert (state, count, possible, common) == (
        "alternative_with_common_literal",
        2,
        {"example.work"},
        {"example.work"},
    )
    assert stats["distinct_numbered_items_with_literal_doi_at_candidate_fields"] == 1
    assert stats["numbered_tokens_with_literal_doi"] == 2
    state, _, _, possible, common = profile([field], extra=[{**extra, "@ref": 2}])
    assert (state, possible, common) == ("alternative_some_literal_only", {"example.work"}, set())


def test_duplicate_id_and_invalid_or_missing_tokens_cannot_supply_a_literal():
    state, stats, _, possible, _ = profile(
        [
            {"link": "opaque", "growth": None, "@ref": [1, "unknown"]},
            {"link": "opaque", "growth": None},
        ],
        references=[{"@id": 1}, {"@id": 1}],
    )
    assert state == "alternative_without_literal" and not possible
    assert stats["unresolved_or_ambiguous_reference_tokens"] == 2
    assert stats["candidate_fields_without_own_reference"] == 1


def test_malformed_competing_input_keeps_attribution_open():
    state, _, _, possible, common = profile([{"link": "opaque", "growth": None, "@ref": 1}, 42])
    assert (state, possible, common) == ("unsupported_candidate_input", {"example.work"}, set())

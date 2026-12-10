"""Check occurrence identity, ambiguous references, existing holdings and source roles."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import compare_compiler_reference_abstracts_20261210 as comparison  # noqa: E402


def example(keys):
    base = {"ordinal": 1, "occurrence_id": "example", "row_sha256": "edge", "family": "shape"}
    direct = {**base, "literal_field_dois": [comparison.COMPILATION]}
    source = {**base, "target_ids": ["1", "2"], "field_pointers": ["/0/field"], "raw_record_index": 0,
              "dataset_tier": "unresolved", "dataset_article_doi": None, "same_record_dois": [],
              "ambiguous_same_record_dois": [], "other_record_only_dois": [],
              "current_candidate_bibliography_on_own_record": {key: [] for key in keys},
              "current_candidate_dois": keys, "unique_current_doi": keys[0] if len(keys) == 1 else None}
    return source, direct


def test_two_candidates_preserved_when_only_one_has_core_and_another_has_prior_text():
    source, direct = example(["candidate-a", "candidate-b"])
    current = {"candidate-a": {"pmid": "4"}}
    held = {comparison.COMPILATION: {"m1": ["fulltext"]}, "candidate-b": {"m5": ["abstract"]}}
    row = comparison.compare(source, direct, set(current), current, {}, held)
    summary = comparison.summarize([row])
    counts = summary["occurrences"]
    assert row["candidates"][0]["enrolled_in_field_med"] and not row["candidates"][1]["enrolled_in_field_med"]
    assert counts["any_current_core"] == 1 and counts["all_current_core"] == 0
    assert summary["current_candidate_text_sources"]["both"] == 1
    assert counts["indirect_core_without_literal_text"] == 0
    assert counts["indirect_core_without_literal_noncompiler_text"] == 1
    assert counts["indirect_core_without_prior_or_literal_noncompiler_text"] == 0


def test_other_record_reference_does_not_become_literal_or_same_record():
    source, direct = example(["candidate"])
    source["other_record_only_dois"] = ["candidate"]
    source["current_candidate_bibliography_on_own_record"]["candidate"] = ["/0/literature/DOI"]
    current = {"candidate": {"pmid": "5"}}
    row = comparison.compare(source, direct, set(current), current, {}, {})
    counts = comparison.summarize([row])
    assert row["indirect_core"] == ["candidate"]
    assert counts["indirect_core_candidate_provenance_combinations"] == {
        "other_record_only_reference+own_bibliography": 1}
    assert counts["occurrences"]["indirect_core_already_reachable_by_historical_lead"] == 1


def test_mismatching_physical_occurrence_is_rejected_even_if_ordinal_matches():
    row, direct = example(["candidate"])
    direct["row_sha256"] = "different"
    with pytest.raises(ValueError, match="Release identity differs"):
        comparison.compare(row, direct, {}, {}, {}, {})


def test_invalid_saved_canary_refuses_before_expanded_calculation(tmp_path, monkeypatch):
    control = tmp_path / "control.json"
    control.write_bytes(b"incorrect")
    final = tmp_path / "full.json"
    calls = []

    def inspect(root, full):
        calls.append(full)
        assert not full, "expanded calculation ran prematurely"
        return {"rows": []}

    monkeypatch.setattr(comparison, "run", inspect)
    monkeypatch.setattr(sys, "argv", ["reader", "--root", str(tmp_path), "--out", str(final),
                                      "--verified-pilot", str(control)])
    with pytest.raises(ValueError, match="Saved one-original control differs"):
        comparison.main()
    assert calls == [False]
    assert not final.exists()

"""Synthetic checks for the eleven-family census, 2026-12-11."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import bacdive_eleven_family_source_union_20261211 as union  # noqa: E402


def test_catalogue_url_alternative_has_no_doi():
    raw = {"Physiology and metabolism": {"panel": {"value": "+", "@ref": 9}},
           "Reference": [{"@id": 9, "doi/url": "https://catalog.example/item/99"}]}
    candidate = dict(position=[0, None, 0], source="panel", doi=[], pmid=[],
                     reference_bindings=[dict(reference_id="9", candidate_items=["/42/Reference/0"])])
    assert union.check_raw_owner(raw, 42, candidate)["doi"] == []
    with pytest.raises(ValueError, match="identifiers differ"):
        union.check_raw_owner(raw, 42, dict(candidate, doi=["10.1234/paper"]))


def test_common_across_all_alternatives_and_empty_parent():
    row = dict(source_class="multiple_entry", candidates=[{"doi": ["one", "two"]}, {"doi": ["one"]}])
    assert union.seven.candidates(row) == (set(), {"one"}, {"one", "two"})
    row["candidates"].append({"doi": []})
    assert union.seven.candidates(row) == (set(), set(), {"one", "two"})


@pytest.mark.parametrize("pointer", ["/42/Reference/wrong/0", "/42/Reference/-1", "/42/Reference/00"])
def test_raw_reference_locator_has_its_exact_index(pointer):
    raw = {"Physiology and metabolism": {"panel": {"value": "+", "@ref": 9}},
           "Reference": [{"@id": 9}]}
    candidate = dict(position=[0, None, 0], source="panel", doi=[], pmid=[],
                     reference_bindings=[dict(reference_id="9", candidate_items=[pointer])])
    with pytest.raises(ValueError, match="Invalid raw reference pointer"):
        union.check_raw_owner(raw, 42, candidate)


def test_historical_panel_pointer_must_belong_to_same_candidate_as_doi():
    row = dict(row_sha256="hash", candidates=[
        dict(source="panel", doi=["a"], reference_bindings=[dict(candidate_items=["other"])]),
        dict(source="entry", doi=["a"], reference_bindings=[dict(candidate_items=["item"])])])
    with pytest.raises(ValueError, match="Earlier panel"):
        union.match_panel(row, ("hash", "item", {"a"}))
    union.match_panel(row, ("hash", "other", {"a"}))


def test_different_saved_control_blocks_prior_or_full_access(monkeypatch, tmp_path):
    p = tmp_path / "pilot"
    p.write_bytes(b"wrong")
    p.chmod(0o600)
    monkeypatch.setattr(union.nine, "compressed", lambda *_: {})
    monkeypatch.setattr(union, "control", lambda *_: {"ordinal": 10})
    monkeypatch.setattr(union.seven, "read", lambda *_: pytest.fail("opened expanded input"))
    with pytest.raises(ValueError, match="Persisted original control"):
        union.run(tmp_path, tmp_path, tmp_path / "full", p)

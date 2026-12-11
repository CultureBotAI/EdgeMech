"""Verify source roles, triple-identity matches and one-original expansion order."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import bacdive_ten_family_source_union_20261211 as union  # noqa: E402


def test_accession_candidates_and_fallback_have_separate_roles():
    row = dict(deposit_citation_owners=[dict(strict_doi=[], possible_doi=["possible"])],
              strict_name_doi=["name"], strict_numeric_doi=[], strict_name_registry_doi=["registry"])
    roles = union.fields(row, dict(unique_rank_doi=["rank"], unique_rank_registry=["registry"]))
    assert roles == dict(strict_deposit=set(), possible_deposit={"possible"}, strict_name={"name"},
                         strict_numeric=set(), strict_name_registry={"registry"},
                         rank_fallback={"rank"}, rank_fallback_registry={"registry"})


def test_nonphysical_census_overlap_is_rejected():
    urn = "urn:kg-microbe:occurrence:v1:" + "1" * 64
    sha = "2" * 64
    joined = union.CensusJoin(set(), f"100\t{urn}\t{sha}\thistorical_only\n".encode())
    row = dict(ordinal=100, occurrence_id=urn, row_sha256=sha)
    for changed in (dict(ordinal=101), dict(occurrence_id=urn[:-1]+"3"), dict(row_sha256="4"*64)):
        with pytest.raises(ValueError, match="Partial census identity"):
            joined.add("case", dict(row, **changed), set(), set(), set())
    assert not joined.matches
    joined.add("case", row, set(), set(), set())
    assert joined.matches == [dict(row, family="case", evidence="historical_only")]


def test_wrong_pilot_rejected_before_ledger_or_population(tmp_path, monkeypatch):
    wrong = tmp_path / "pilot.json"
    wrong.write_bytes(b"wrong")
    wrong.chmod(0o600)
    monkeypatch.setattr(union.nine, "compressed", lambda *_: {"originals": [{}]})
    monkeypatch.setattr(union, "case", lambda *_: {"ordinal": 1})
    monkeypatch.setattr(union.seven, "read", lambda *_: pytest.fail("opened expanded inputs"))
    with pytest.raises(ValueError, match="Persisted original control"):
        union.run(tmp_path, tmp_path / "full.json", wrong)

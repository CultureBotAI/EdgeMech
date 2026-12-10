"""Check original-versus-correction identity handling on invented bibliographic data."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from verify_retained_citation_titles_20261210 import project


def test_registered_primary_replaces_correction_only_with_a_distinct_doi(tmp_path):
    candidate = dict(
        resolved_doi="doi:10.1000/correction",
        matched_title="Corrigendum to study",
        source_citation="An original study",
        edge_count=8,
        match_method="title",
    )
    raw = dict(id=3, publication_doi="10.1000/original", publication_text="An original study")
    data = json.dumps(raw).encode()
    (tmp_path / "3.json").write_bytes(data)
    ledger = {"3": hashlib.sha256(data).hexdigest()}
    entry = {"10.1000/correction": {"record_id": 3, "role": "registered_primary"}}
    result = project(candidate, {}, entry, tmp_path, ledger)
    assert result["independently_identified_original_doi"] == raw["publication_doi"]
    assert result["historical_candidate_doi"] == "10.1000/correction"
    with pytest.raises(ValueError, match="correction-title"):
        project(dict(candidate, matched_title="Study"), {}, entry, tmp_path, ledger)
    with pytest.raises(ValueError, match="disagree"):
        project(candidate, {"10.1000/correction": [3]}, {}, tmp_path, ledger)


def test_unanchored_candidate_stays_separate(tmp_path):
    candidate = dict(
        resolved_doi="doi:10.1000/a",
        matched_title="Title",
        source_citation="Title",
        edge_count=3,
        match_method="title",
    )
    result = project(candidate, {}, {}, tmp_path, {})
    assert result["sources"] == []
    assert result["independently_identified_original_doi"] is None

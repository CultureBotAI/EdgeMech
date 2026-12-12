"""Regression checks for pilot integrity and direct physical DOI matching, EdgeMech PR 1423."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import replay_partial_bacdive_publication_cells_20261212 as replay


def test_mislabeled_doi_in_both_indexes_is_rejected():
    position = [1, 2, 3]
    cell = "doi:10.1234/physical|https://example.org/1"
    saved = dict(doi="10.1234/other", occurrence_id="original", row_sha256="pin")
    prior = dict(doi=saved["doi"], row_sha256="pin", candidate_positions=[position],
                 doi_matched_positions=[position])
    rows = [dict(position=position, item="/1/Reference/0", cell=cell)]
    producer = [dict(file_line=2, cell=cell)]
    with pytest.raises(ValueError, match="physical cell"):
        replay.compare(1, saved, {"publications": cell}, producer, rows, prior)
    saved["doi"] = prior["doi"] = "10.1234/physical"
    result = replay.compare(1, saved, {"publications": cell}, producer, rows, prior)
    assert result["matching_numbered_items"] == ["/1/Reference/0"]


def test_damaged_pilot_refused_before_population_replay(tmp_path, monkeypatch):
    pilot = tmp_path / "pilot.json"
    pilot.write_bytes(replay.encode(dict(phase="pilot", rows=[dict(ordinal=replay.PILOT)], source_pins={})))
    pilot.chmod(0o600)
    monkeypatch.setattr(sys, "argv", ["replay", "unused-citations", "unused-kg", str(tmp_path), "full"])
    monkeypatch.setattr(replay, "replay", lambda *args: pytest.fail("Damaged pilot started full scan"))
    with pytest.raises(ValueError, match="complete verified pilot"):
        replay.main()
    assert not (tmp_path / "full.json").exists()

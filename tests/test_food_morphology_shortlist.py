"""Exercise the scoped field and history lookup for the six food-isolate candidates."""

import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import check_food_shape_shortlist_history_20261209 as history
import shortlist_food_shape_sources_20261209 as source


def test_publication_identifiers_stay_with_owning_field():
    def observation(owner, state, refs):
        return {
            "owner_pointer": owner,
            "field_pointer": owner + "/value",
            "reference_links": [
                {
                    "resolution": state,
                    "reference_id": "5",
                    "raw_reference_id": 5,
                    "ref_pointer": owner + "/ref",
                    "entries": [
                        {
                            "reference_pointer": "/r/5",
                            "raw_reference_id": "5",
                            "doi_occurrences": [{"role": role} for role in refs],
                        }
                    ],
                }
            ],
        }

    observations = [
        observation("/a", "unique", ["reference_doi", "record_doi"]),
        observation("/b", "unique", []),
        observation("/c", "ambiguous", ["reference_doi"]),
    ]
    (match,) = source.field_paths(observations)
    assert match["owner_pointer"] == "/a" and match["ref_pointer"] == "/a/ref"
    assert match["field_raw_reference_id"] == 5 and match["entry_raw_reference_id"] == "5"
    assert match["role"] == "reference_doi"


def test_sql_reads_only_selected_records_and_keeps_multiplicity():
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE tokens(record_index INTEGER, encoded TEXT)")
        db.executemany(
            "INSERT INTO tokens VALUES (?,?)", [(90770, "b"), (90770, "a"), (90770, "a"), (75, "c")]
        )
        data = db.serialize()
    assert source.deposits(data, {source.PILOT}).decode().splitlines() == [
        "record_index\traw_collection_identifier_encoded",
        "90770\ta",
        "90770\ta",
        "90770\tb",
    ]
    with pytest.raises(ValueError, match="Missing selected"):
        source.deposits(data, {source.PILOT, 6746600})


def test_history_rejects_different_candidate_input_before_accessing_other_sources(tmp_path):
    fields = tmp_path / "source.jsonl"
    fields.write_text(json.dumps({"ordinal": 5991599, "occurrence_id": "replacement"}) + "\n")
    with pytest.raises(ValueError, match="Digest mismatch"):
        history.read_history(SimpleNamespace(phase="canary", input=fields))


def test_roster_binds_multiset_and_distinct_input_files(tmp_path):
    a = tmp_path / "a"
    a.write_bytes(b"data")
    (tmp_path / "b").write_bytes(a.read_bytes())
    sha = source.digest(a.read_bytes())
    pin = source.digest(((sha + "\n") * 2).encode())
    rows = [{"file": "a", "sha256": sha}, {"file": "b", "sha256": sha}]
    assert len(history.roster_paths(rows, tmp_path, 2, pin)) == 2
    with pytest.raises(ValueError, match="Different neutral"):
        history.roster_paths(rows[:1], tmp_path, 2, pin)
    with pytest.raises(ValueError, match="Different neutral"):
        history.roster_paths([rows[0], dict(rows[1], sha256="0" * 64)], tmp_path, 2, pin)
    with pytest.raises(ValueError, match="repeated"):
        history.roster_paths([rows[0], rows[0]], tmp_path, 2, pin)
    with pytest.raises(ValueError, match="Unsafe"):
        history.roster_paths([rows[0], dict(rows[1], file="../b")], tmp_path, 2, pin)


@pytest.mark.parametrize("token", [b"release 5,991,599.", b"5991599", b"occurrence-123"])
def test_neutral_file_uses_content_pin_and_rejects_prior_matches(token, tmp_path, monkeypatch):
    path = tmp_path / "neutral"
    path.write_bytes(token)
    sha = source.digest(token)
    monkeypatch.setattr(history, "roster_paths", lambda *a: {path: sha})
    with pytest.raises(ValueError, match="appears"):
        history.verify_neutral([], tmp_path, {5991599}, {"occurrence-123"})
    path.write_bytes(b"new")
    with pytest.raises(ValueError, match="Digest mismatch"):
        history.verify_neutral([], tmp_path, {5991599}, {"occurrence-123"})

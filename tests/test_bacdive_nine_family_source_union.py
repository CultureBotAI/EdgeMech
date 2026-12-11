"""Verify occurrence disjointness, field roles and the one-original expansion gate."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import bacdive_nine_family_source_union_20261211 as union  # noqa: E402


def row(ordinal, identity):
    return {"ordinal": ordinal, "occurrence_id": f"urn:kg-microbe:occurrence:v1:{identity:064x}"}


@pytest.mark.parametrize("repeated", [row(1, 2), row(2, 1)])
def test_cross_family_collisions(repeated):
    joined = union.Combined(set())
    joined.add("deposit", row(1, 1), set(), set(), set())
    with pytest.raises(ValueError, match="Duplicate"):
        joined.add("lpsn", repeated, set(), set(), set())


def test_key_support_is_local_to_each_original():
    joined = union.Combined({"a", "b", "c"})
    joined.add("activity", row(1, 1), set(), {"b"}, {"a", "b", "c"})
    joined.add("lpsn", row(2, 2), {"a"}, set(), {"a"})
    joined.add("taxid", row(3, 3), set(), set(), {"c"})
    assert joined.totals() == {"direct_or_single": 1, "common_to_multiple": 1,
                               "direct_or_common": 2, "possible_only": 1, "any_possible": 3}
    assert joined.coverage["activity"]["direct_or_single"] == 0
    assert joined.coverage["taxid"]["possible_only"] == 1


def test_reject_different_persisted_pilot_before_wider_reads(tmp_path, monkeypatch):
    path = tmp_path / "pilot.json"
    path.write_bytes(b"different")
    path.chmod(0o600)
    monkeypatch.setattr(union, "compressed", lambda *_: {"originals": [{}]})
    monkeypatch.setattr(union, "case", lambda *_: {"ordinal": 1})
    monkeypatch.setattr(union.seven, "read", lambda *_: pytest.fail("expanded before verification"))
    with pytest.raises(ValueError, match="Persisted"):
        union.run(tmp_path, tmp_path / "full.json", path)

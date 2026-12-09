"""Check the one-case September raw replay and versioned #396 assessment, 2026-12-09."""

import copy
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import replay_acidobacterium_3341761_source_fidelity_20261209 as replay


def packets():
    old = yaml.safe_load((replay.DOCS / "acidobacterium-161-cell-shape-3341761.yaml").read_bytes())
    delta = yaml.safe_load(
        replay.checked(replay.DOCS / "acidobacterium-161-cell-shape-3341761-v2.yaml", replay.DELTA)
    )
    return {"packet": old}, delta


def test_only_fidelity_changes():
    old, delta = packets()
    expected = copy.deepcopy(old["packet"])
    result = replay.compose(old, delta)
    assert result.pop("version") == 2
    assert result["assessments"].pop("source_fidelity")["category"] == "SUPPORTED"
    assert expected["assessments"].pop("source_fidelity")["category"] == "NOT_ASSESSABLE"
    assert result == expected
    assert old["packet"]["assessments"]["source_fidelity"]["category"] == "NOT_ASSESSABLE"


def test_refuses_shifted_subject_and_additional_axis():
    old, delta = packets()
    with pytest.raises(ValueError):
        replay.compose(old, {**delta, "occurrence_id": "other"})
    with pytest.raises(ValueError):
        replay.compose(
            old, {**delta, "assessment_updates": {**delta["assessment_updates"], "relation": {}}}
        )


def test_authenticated_row_projection(tmp_path):
    member = tmp_path / "edges.tsv"
    rows = [b"a\tb\tc\n", b"first\trow\t\n", b"two\tone\t\n"]
    member.write_bytes(b"".join(rows))
    pin = replay.digest(member.read_bytes())
    row_sha = replay.digest(rows[-1])
    fields = {"b": "one", "a": "two"}
    assert replay.compare_member(member, pin, 2, row_sha, fields)["columns"] == 3
    for ordinal, expected, emitted in [
        (1, row_sha, fields),
        (2, "0" * 64, fields),
        (2, row_sha, {"a": "two", "b": "one", "c": "invented"}),
        (2, row_sha, {**fields, "d": ""}),
    ]:
        with pytest.raises(ValueError):
            replay.compare_member(member, pin, ordinal, expected, emitted)
    member.write_bytes(b"".join(rows).replace(b"first", b"altered"))
    with pytest.raises(ValueError):
        replay.compare_member(member, pin, 2, row_sha, fields)

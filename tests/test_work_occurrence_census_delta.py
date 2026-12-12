"""Exercise physical identity and cursor boundaries of the 766–772 census delta."""

import importlib
import sys
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("update_work_occurrence_census_20261212")


def test_predecessor_row_verification(reader):
    row = ("urn", "old-hash", "authored")
    assert reader.additions({1: row}, {1: row, 2: row}) == {2: row}
    with pytest.raises(ValueError, match="Predecessor"):
        reader.additions({1: row}, {1: ("urn", "new-hash", "authored")})


def test_two_locator_roles_are_one_record_and_no_link_stays_explicit(reader):
    original = {"row_number": 4, "occurrence_id": "urn", "bacdive_id": 10}
    cases = {n: ("urn", "hash", "authored") for n in (4, 5)}
    rows = [dict(original, locator_role=role) for role in ("subject", "publications")]
    assert reader.record_bridge(cases, rows) == {
        4: (10, ["publications", "subject"]),
        5: (None, []),
    }
    with pytest.raises(ValueError, match="identity"):
        reader.record_bridge(cases, [dict(rows[0], occurrence_id="other")])
    with pytest.raises(ValueError, match="Multiple"):
        reader.record_bridge(cases, [*rows, dict(rows[0], bacdive_id=11)])


def test_previous_cursor_consumed_requires_replacement(reader):
    rows = [{"first_outside_ordinal": "5"}]
    assert list(reader.cursor_check(rows, {4})) == rows
    with pytest.raises(ValueError, match="needs replacement"):
        list(reader.cursor_check(rows, {5}))


def test_full_refuses_unrelated_control_before_loading_inputs(reader, monkeypatch, tmp_path):
    (tmp_path / "pilot.json").write_bytes(b"{}")
    monkeypatch.setattr(
        sys,
        "argv",
        ["reader", "full", "--out", str(tmp_path), "--inputs", str(tmp_path / "absent")],
    )
    with pytest.raises(ValueError, match="enrolled digest"):
        reader.main()

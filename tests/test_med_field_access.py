"""Check DOI deduplication, same-record simultaneous availability and field-role scope."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def helper(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("cross_tabulate_bacdive_med_field_access_20261210")


def test_two_records_for_one_key_keep_joint_flags_on_same_record(helper):
    rows = [
        {"doi": "one", "isOpenAccess": "Y", "hasPDF": "N"},
        {"doi": "one", "isOpenAccess": "N", "hasPDF": "Y"},
        {"doi": "two", "isOpenAccess": "Y", "hasPDF": "Y"},
    ]
    labels = {"one": {"bibliography": 2, "unique_field_link": 1}, "two": {"unlinked_reference": 1}}
    result = helper.cross_tabulate(rows, labels)
    assert result["distinct_keys"] == 2 and result["exact_pairs"] == 3
    assert result["raw_roles"]["bibliography+unique_field_link"] == {
        "keys": 1,
        "open_access": 1,
        "has_pdf": 1,
        "both": 0,
    }
    assert result["raw_roles"]["unlinked_reference"]["both"] == 1
    with pytest.raises(ValueError):
        helper.pilot("two", rows, labels)

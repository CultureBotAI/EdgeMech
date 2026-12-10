"""Check exact one-delimiter identity and reversible raw/native deposit support."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("check_bactotraits_atcc_series_20261210")


def test_only_one_series_separator(cli):
    assert cli.variant("ATCC BAA 73") == "ATCC BAA-73"
    for value in ["ATCC BAA 073", "ATCC 73", "ATCC BAA-73", "ATCC BAA 73T", "atcc BAA 73", "JCM BAA 73"]:
        assert cli.variant(value) is None


@pytest.mark.parametrize(("change", "expected"), [
    ("none", "verified_series_separator"),
    ("second_raw_series", "raw_series_absent_ambiguous_or_assigned_elsewhere"),
    ("different_raw_record", "raw_series_absent_ambiguous_or_assigned_elsewhere"),
    ("missing_actual_source", "raw_series_absent_ambiguous_or_assigned_elsewhere"),
    ("second_native_spelling", "series_not_unique_in_native_csv"),
    ("shared_unchanged", "fewer_than_two_unchanged_other_collections"),
    ("second_absent", "outside_selected_literal_pattern"),
])
def test_two_unchanged_collections_and_bilateral_uniqueness(cli, change, expected):
    tokens = {"ATCC BAA 73", "DSM 2", "JCM 3"}
    own = {x: {8} for x in tokens}
    raw = {t: {4: ["/4/External links/culture collection no."]} for t in ("DSM 2", "JCM 3", "ATCC BAA-73")}
    if change == "second_raw_series":
        raw["ATCC BAA-73"][5] = ["other"]
    if change == "different_raw_record":
        raw["ATCC BAA-73"] = {8: ["x"]}
    if change == "missing_actual_source":
        del raw["ATCC BAA-73"]
    if change == "second_native_spelling":
        own["ATCC BAA-73"] = {9}
    if change == "shared_unchanged":
        raw["DSM 2"][5] = ["other"]
    if change == "second_absent":
        tokens.add("LOCAL 525")
    source = dict(record_index=4, native_deposits=sorted(tokens),
                  absent_deposits=sorted(t for t in tokens if t not in raw), native_row_sha256="x")
    found = cli.identify(8, source, (18, tokens, "", ""), own, raw, {18: [4]})
    assert found["status"] == expected
    if expected == "verified_series_separator":
        assert found["corroborating_collection_prefixes"] == ["DSM", "JCM"]

"""Regression checks for source/predicate coverage across registered, public and local ledgers."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts/adhoc"))
    return importlib.import_module("compare_census_origin_groups_20261213")


def make_ledgers(directory):
    first = "1\tid1\th1\tauthored_and_historical\n"
    second = "2\tid2\th2\tauthored\n"
    third = "3\tid3\th3\tm1_only_six_axis\n"
    paths = {k: directory / k for k in ("registered", "public_origin", "combined")}
    for key, data in zip(paths, (first, first + second, first + second + third), strict=True):
        paths[key].write_text(data)
    return paths


def test_later_field_evidence_and_aliases(audit, tmp_path):
    roles, ids = audit.ledgers(make_ledgers(tmp_path))
    data = tmp_path / "citations"
    data.write_text("1\tA\tW\tid1\th1\tfield\tunique\t1\n"
                    "1\tB\tW\tid1\th1\tfield\tunique\t1\n"
                    "2\tA\tW\tid2\th2\tfield\tpartial\t0\n"
                    "3\tA\tW\tid3\th3\tfield\tunique\t1\n")
    works = audit.strict_works(data, ids)
    assert audit.counts(ids, roles["public_origin"], works) == {
        "documented": 2, "authored": 2, "strict_pairs": 1, "strict_works": 1}
    assert audit.counts(ids, roles["combined"], works) == {
        "documented": 3, "authored": 3, "strict_pairs": 2, "strict_works": 1}
    data.write_text("1\tA\tW\tid1\tchanged\tfield\tunique\t1\n")
    with pytest.raises(ValueError, match="Citation identity"):
        audit.strict_works(data, ids)


@pytest.mark.parametrize(("before", "after"), [
    ("id2", "other-id"), ("h2", "other-hash"), ("\tauthored\n", "\thistorical_only\n"),
    ("m1_only_six_axis", "authored"),
])
def test_rejects_inconsistent_ledger_origin(audit, tmp_path, before, after):
    paths = make_ledgers(tmp_path)
    last = paths["combined"]
    last.write_text(last.read_text().replace(before, after))
    with pytest.raises(ValueError, match="predecessor|M1-only"):
        audit.ledgers(paths)

"""Check bidirectional literal deposit identity and the prior mixed-record hold."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return importlib.import_module("measure_bactotraits_deposit_identity_20261210")


@pytest.mark.parametrize(("tokens", "owners", "expected"), [
    ({"DSM 1", "JCM 2"}, {"DSM 1": {0}, "JCM 2": {0}}, "corroborated_record_identity"),
    ({"DSM 1", "DSM 2"}, {"DSM 1": {0}, "DSM 2": {0}}, "fewer_than_two_corroborating_collections"),
    ({"IFO 1", "NBRC 1"}, {"IFO 1": {0}, "NBRC 1": {0}}, "fewer_than_two_corroborating_collections"),
    ({"JCM 2", "DSM 1"}, {"JCM 2": {0}, "DSM 1": {0, 2}}, "fewer_than_two_corroborating_collections"),
    ({"DSM 1", "JCM 2", "CIP 9"}, {"DSM 1": {0}, "JCM 2": {0}, "CIP 9": {2}}, "deposit_points_to_other_record"),
    ({"DSM 1", "JCM 2", "CIP 9"}, {"DSM 1": {0}, "JCM 2": {0}}, "deposit_not_recorded"),
    (set(), {}, "fewer_than_two_corroborating_collections"),
])
def test_reversible_tokens(audit, tokens, owners, expected):
    row = audit.resolve((1, tokens, "Old", "Old name"), [(0, "New", "New name")], owners,
                        {t: {5} for t in tokens}, 5)
    assert row["status"] == expected


def test_exclusion_and_predecessor(audit):
    tokens = {"DSM 1", "JCM 2"}
    owners = {t: {0} for t in tokens}
    native = {t: {5} for t in tokens}
    assert audit.resolve((17851, tokens, "Old", "Old name"), [(0, "New", "New name")],
                         owners, native, 5)["status"] == "historical_mixed_row_withheld"
    assert audit.resolve((7, tokens, "Old", "Old name"), [(0, "New", "New name")], owners,
                         {t: {5, 6} for t in tokens}, 5)["status"] == "fewer_than_two_corroborating_collections"
    with pytest.raises(ValueError, match="already satisfies"):
        audit.resolve((1, tokens, "Genus", "Genus species"), [(0, "Genus", "Genus species")], owners, native, 5)

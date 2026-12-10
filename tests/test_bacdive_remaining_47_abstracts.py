"""Guard the 47-work secondary-index controls, attribution and service-stop states."""

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import check_bacdive_remaining_47_doi_abstracts_20261210 as check  # noqa: E402
from bacdive_exception_article_inventory_20261210 import abstract_digest  # noqa: E402


@pytest.mark.parametrize(("change", "expected"), [
    ({"status": 404}, "index_record_not_found"),
    ({"status": 429}, "provider_request_failed"),
    ({"exact_doi": False}, "returned_work_identity_unresolved"),
    ({"title": "Unrelated title"}, "returned_title_identity_unresolved"),
    ({"abstract_sha256": None}, "exact_work_no_substantive_abstract_returned"),
    ({}, "exact_work_abstract_returned"),
])
def test_attribution_requires_registered_work(change, expected):
    hit = {"status": 200, "exact_doi": True, "paper_id": "id", "title": "Original title.", "abstract_sha256": "sha"}
    assert check.classify({**hit, **change}, ["Original title"]) == expected


def test_standard_index_placeholders_do_not_supply_text():
    assert abstract_digest("<p>No abstract available.</p>") is None
    assert abstract_digest("Summary: Original account.") is not None


def test_stop_is_recorded_for_remaining_works_without_a_request(tmp_path, monkeypatch):
    first = check.FIRST
    cases = {k: {"work": k} for k in [first, "a", "b"]}
    calls = []

    def measure(case, cache, online, capture):
        calls.append((case["work"], online))
        state = "exact_work_no_substantive_abstract_returned" if case["work"] == first else "provider_request_failed"
        return {**case, "state": state}

    monkeypatch.setattr(check, "measure", measure)
    monkeypatch.setattr(check.time, "sleep", lambda _: None)
    pilot = tmp_path / "pilot"
    single = check.run(cases, tmp_path, False, None, first)
    pilot.write_text(json.dumps(single))
    calls.clear()
    full = check.run(cases, tmp_path, True, pilot, first)
    assert calls == [(first, False), ("a", True)]
    assert full["rows"]["b"]["state"] == "unqueried_after_provider_stop"
    assert full["rows"][first] == single["rows"][first]
    pilot.write_text("{}")
    calls.clear()
    with pytest.raises(ValueError, match="Saved pilot differs"):
        check.run(cases, tmp_path, True, pilot, first)
    assert calls == [(first, False)]


def test_transport_copy_does_not_change_saved_observation_time(tmp_path):
    obs = {"request": "test", "receipt_sha256": "receipt"}
    path = tmp_path / (check.digest(b"test") + ".json")
    path.write_text("{}")
    with pytest.raises(ValueError, match="Missing original"):
        check.receipt_time(tmp_path, obs, False)
    stamp = check.receipt_time(tmp_path, obs, True)
    os.utime(path, (1, 1))
    assert check.receipt_time(tmp_path, obs, False) == stamp
    with pytest.raises(ValueError, match="Timestamp refers"):
        check.receipt_time(tmp_path, {**obs, "receipt_sha256": "other"}, False)

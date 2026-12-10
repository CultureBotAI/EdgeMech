"""Guard the 47-work secondary-index controls, attribution and service-stop states."""

import json
import os
import sys
from http.client import IncompleteRead
from io import BytesIO
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import check_bacdive_deleted_doi_index_20261210 as graph  # noqa: E402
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


@pytest.mark.parametrize("kind", ["incomplete_response", "invalid_json"])
def test_bad_live_response_persists_and_stops_the_cohort(tmp_path, monkeypatch, kind):
    cases = {k: {"work": k, "registry_titles": ["Title"]} for k in [check.FIRST, "a", "b"]}
    calls = []

    class Response(BytesIO):
        status = 200

    class Truncated(Response):
        def read(self):
            raise IncompleteRead(b"partial", 9)

    def answer(request, timeout):
        calls.append(request.full_url)
        if len(calls) == 1:
            return Response(json.dumps({"paperId": "id", "externalIds": {"DOI": check.FIRST}, "title": "Title"}).encode())
        return Truncated() if kind == "incomplete_response" else Response(b"invalid")

    monkeypatch.setattr(graph, "urlopen", answer)
    monkeypatch.setattr(check.time, "sleep", lambda _: None)
    pilot = tmp_path / "pilot"
    pilot.write_text(json.dumps(check.run(cases, tmp_path, True, None, check.FIRST)))
    full = check.run(cases, tmp_path, True, pilot, check.FIRST)
    assert len(calls) == 2
    error = full["rows"]["a"]
    assert error["state"] == "provider_request_failed"
    assert error["source"]["error_type"] == kind and error["source"]["http_status"] == 200
    assert error["source"]["observed_bytes"] == 7
    assert full["rows"]["b"]["state"] == "unqueried_after_provider_stop"
    assert check.run(cases, tmp_path, False, pilot, check.FIRST) == full
    assert len(calls) == 2


def test_invalid_existing_receipt_is_a_hard_offline_error(tmp_path):
    case = {"work": check.FIRST, "registry_titles": ["Title"]}
    url = graph.API + "DOI:" + check.FIRST + "?fields=title,externalIds,publicationDate,abstract"
    path = tmp_path / (check.digest(url.encode()) + ".json")
    path.write_bytes(b"invalid")
    with pytest.raises(json.JSONDecodeError):
        check.measure(case, tmp_path, False)
    assert list(tmp_path.glob("*.failure.json")) == []

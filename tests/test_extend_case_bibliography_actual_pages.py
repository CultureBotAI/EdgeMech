import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import extend_case_bibliography_actual_pages_20261212 as compare  # noqa: E402


def records():
    item = {"DOI": "10.1234/registry"}
    payload = json.dumps({"status": "ok", "message-type": "work-list", "message": {
        "query": {"start-index": 0}, "total-results": 12, "items-per-page": 5, "items": [item]}}).encode()
    member = "responses/123.json"
    store = io.BytesIO()
    with zipfile.ZipFile(store, "w") as archive:
        archive.writestr(member, payload)
    receipt = {"size_bytes": len(payload), "sha256": compare.digest(payload), "http_status": 200}
    r = {"record_pointer": "/12", "item_pointer": "/12/External links/literature/4", "pmid": "123",
         "coverage": {"recurrent_plan": {"plan_row": 0}}, "cases": []}
    native = {"raw_record_pointer": r["record_pointer"], "item_pointer": r["item_pointer"],
              "pmid": r["pmid"], "source_role": "bibliography"}
    work = {"pmid": "123", "native_items": [native], "page": receipt, "state": "no_supported_hit_in_incomplete_first_page",
            "confirmed_doi": None, "candidates": [{"result_index": 0, "doi": item["DOI"], "source_fields": item,
                                                   "state": "rejected_search_hit"}]}
    return store, r, work, {"123": {**receipt, "member": member, "requested_pmid": "123"}}


def test_short_page_keeps_result_bounds_and_no_confirmed_doi():
    store, target, work, receipts = records()
    with zipfile.ZipFile(store) as archive:
        result = compare.coverage(target, {"recurrent_plan": [work]}, {"recurrent_plan": (archive, receipts)}, {})
    observed = result["source_observations"]["recurrent_crossref_page"]
    assert observed["returned_registrations"] == 1 and observed["missing_from_expected_first_page"] == 4
    assert observed["confirmed_doi"] is None


@pytest.mark.parametrize("change", ["source_pointer", "owner", "candidate", "plan_index", "role"])
def test_disagreeing_item_or_observation_refused(change):
    store, target, work, receipts = records()
    if change == "source_pointer":
        work["native_items"][0].update(raw_record_pointer="/13", item_pointer="/13/External links/literature/4")
    elif change == "owner":
        receipts["123"]["requested_pmid"] = "456"
    elif change == "candidate":
        work["candidates"][0]["doi"] = "10.1234/unrelated"
    elif change == "plan_index":
        target["coverage"]["recurrent_plan"]["plan_row"] = False
    else:
        work["native_items"][0]["source_role"] = "reference"
    with zipfile.ZipFile(store) as archive, pytest.raises(ValueError):
        compare.coverage(target, {"recurrent_plan": [work]}, {"recurrent_plan": (archive, receipts)}, {})

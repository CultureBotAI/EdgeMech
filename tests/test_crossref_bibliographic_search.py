"""Check the selected work, PII and original transfer evidence boundaries."""

import base64
import io
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compare_crossref_bibliographic_search_20261212 import evaluate  # noqa: E402
from crossref_bibliographic_search_page_20261212 import (  # noqa: E402
    ENDPOINT,
    digest,
    read_page,
    request_url,
    source_archive,
)


def fixture():
    row = {"pii": {"article_ids": ["S1234-5678(01)12345-6"]}, "esummary": {"essn": ""},
           "efetch": {"title": "Citation control", "vernacular_title": "",
                      "authors": [{"LastName": "Example", "Initials": "AJ"}], "issn": "1234-5678",
                      "journal": "Journal", "date": {"Year": "2001"}, "volume": "9", "issue": "3",
                      "pagination": {"StartPage": "410", "EndPage": "413"}}}
    item = {"DOI": "10.1234/test", "title": ["Citation control"], "type": "journal-article",
            "author": [{"family": "Example", "given": "Anne Joy"}], "alternative-id": ["S1234567801123456"],
            "container-title": ["Journal"], "ISSN": ["1234-5678"], "issued": {"date-parts": [[2001]]},
            "volume": "9", "issue": "3", "page": "410-13"}
    return row, item


def test_exact_versus_formatted_work_owned_pii():
    row, work = fixture()
    c = evaluate(row, work, 0)
    assert c["state"] == "confirmed_by_work_owned_pii"
    assert c["fields"]["literal_alternative_id"] == "differ"
    work["alternative-id"] = row["pii"]["article_ids"]
    assert evaluate(row, work, 0)["fields"]["literal_alternative_id"] == "agree"
    del work["alternative-id"]
    work["DOI"] = "10.1234/S1234567801123456"
    assert evaluate(row, work, 0)["state"] == "strong_bibliographic_corroboration"


@pytest.mark.parametrize("key,value", [
    ("type", "posted-content"), ("page", "411-15"), ("ISSN", ["2345-6789"]),
    ("author", [{"family": "Example", "given": "Thomas"}]),
    ("relation", {"is-translation-of": [{"id": "10.1234/previous"}]}),
])
def test_conflicting_metadata_prevents_confirmation(key, value):
    row, work = fixture()
    work[key] = value
    assert evaluate(row, work, 0)["state"] == "unresolved_registration_candidate"


def test_only_original_title_or_only_coordinates_are_separate_candidates():
    row, work = fixture()
    work.pop("alternative-id")
    work.update(title=["Different main title"], **{"original-title": ["Citation control"]})
    c = evaluate(row, work, 0)
    assert c["state"] == "unresolved_registration_candidate"
    assert (c["fields"]["title"], c["fields"]["original_title"]) == ("differ", "agree")
    work.pop("original-title")
    assert evaluate(row, work, 0)["state"] == "unresolved_registration_candidate"
    work["issued"] = {"date-parts": [[None]]}
    assert evaluate(row, work, 0)["state"] == "rejected_search_hit"


def test_compare_only_unambiguous_standalone_part():
    row, work = fixture()
    row["efetch"]["issue"] = "Pt 3"
    assert evaluate(row, work, 0)["fields"]["issue_part_format_agrees"]
    row["efetch"]["issue"] = "1 Pt 3"
    assert evaluate(row, work, 0)["state"] == "unresolved_registration_candidate"


def test_replay_validates_receipt_and_archive_members(tmp_path):
    plan = {"method":"GET", "parameters":{"query.bibliographic":"A & B", "rows":"5"},
            "url":ENDPOINT+"?query.bibliographic=A+%26+B&rows=5"}
    url = request_url(plan)
    body = {"status":"ok", "message-type":"work-list", "message":{"items":[], "total-results":0,
            "items-per-page":5, "query":{"start-index":0}}}
    raw = json.dumps(body).encode()
    receipt = {"effective_url":url, "planned_url":plan["url"], "requested_url":url,
               "method":"GET", "http_status":200, "size_bytes":len(raw), "sha256":digest(raw),
               "started_utc":"2026-12-12T00:01:00Z", "finished_utc":"2026-12-12T00:01:01Z"}
    path = tmp_path / (digest(url.encode()) + ".json")
    def save(r):
        path.write_text(json.dumps({**r, "body_b64":base64.b64encode(raw).decode()}))
    save(receipt)
    assert read_page(tmp_path, plan) == (receipt, raw, [])
    archived, manifest = source_archive([("1", receipt, raw)])
    with zipfile.ZipFile(io.BytesIO(archived)) as z:
        assert z.read("responses/1.json") == raw
        assert z.read("manifest.json") == manifest
    for k, bad in (("http_status", 200.0), ("effective_url", plan["url"]),
                   ("size_bytes", len(raw)+1), ("sha256", "0"*64)):
        save({**receipt, k:bad})
        with pytest.raises(ValueError, match="receipt differs"):
            read_page(tmp_path, plan)
    with pytest.raises(ValueError, match="member or acquisition"):
        source_archive([("1", receipt, raw), ("1", receipt, raw)])

    for key in ("member", "requested_pmid", "unplanned"):
        changed = {**receipt, key:"unexpected"}
        save(changed)
        with pytest.raises(ValueError, match="receipt fields"):
            read_page(tmp_path, plan)
        with pytest.raises(ValueError, match="member or acquisition"):
            source_archive([("1", changed, raw)])

    for change in ({"total-results":10}, {"total-results":False}, {"items-per-page":5.0},
                   {"query":{"start-index":1}}, {"query":{"start-index":False}}):
        raw = json.dumps({**body, "message":{**body["message"], **change}}).encode()
        save({**receipt, "sha256":digest(raw), "size_bytes":len(raw)})
        with pytest.raises(ValueError, match="Incomplete first result page"):
            read_page(tmp_path, plan)
    raw = json.dumps({**body, "message":{**body["message"], "total-results":2,
                     "items":[{"DOI":"10.1234/a"}, {"DOI":"10.1234/b"}]}}).encode()
    save({**receipt, "sha256":digest(raw), "size_bytes":len(raw)})
    assert len(read_page(tmp_path, plan)[2]) == 2

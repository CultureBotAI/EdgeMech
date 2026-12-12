"""Check the selected work, PII and original transfer evidence boundaries."""

import base64
import io
import json
import sys
import zipfile
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import compare_crossref_bibliographic_search_20261212 as comparison  # noqa: E402
import crossref_bibliographic_search_page_20261212 as transport  # noqa: E402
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


@pytest.mark.parametrize("change", [
    {"page": "410"}, {"page": "410-14"}, {"issue": ""}, {"container-title": ["Another Journal"]},
])
def test_recurrent_citation_with_missing_or_conflicting_coordinates_is_held(change):
    row, work = fixture()
    row["pii"]["article_ids"] = []
    assert evaluate(row, work, 0)["state"] == "strong_bibliographic_corroboration"
    assert evaluate(row, {**work, **change}, 0)["state"] == "unresolved_registration_candidate"


def test_recurrent_control_and_full_replay_follow_plan_order(tmp_path, monkeypatch):
    # Two enrolled PMIDs in the order of their frozen plan, with synthetic test metadata.
    rows = []
    cache = tmp_path / "cache"
    cache.mkdir()
    for uid, positions in (("1303324", 3), ("9345789", 6)):
        row, item = fixture()
        row["pii"]["article_ids"] = []
        request = {"method": "GET", "parameters": {"query.bibliographic": uid, "rows": "5"},
                   "url": f"{ENDPOINT}?query.bibliographic={uid}&rows=5"}
        rows.append({**row, "pmid": uid, "request": request, "native_items": list(range(positions)),
                     "esummary_sha256": "a" * 64, "efetch_sha256": "b" * 64,
                     "esummary_pointer": "/result/" + uid, "efetch_article_zero_based": 0})
        url = request_url(request)
        # The non-control row has two plausible registrations and must remain unresolved.
        items = [item] if uid == "9345789" else [item, {**item, "DOI": "10.1234/other"}]
        body = {"status": "ok", "message-type": "work-list", "message": {"items": items,
                "items-per-page": 5, "total-results": len(items),
                "query": {"start-index": 0, "search-terms": uid}}}
        raw = json.dumps(body).encode()
        envelope = {"effective_url": url, "requested_url": url, "planned_url": request["url"],
                    "http_status": 200, "method": "GET", "size_bytes": len(raw), "sha256": digest(raw),
                    "started_utc": "2026-12-12T00:01:00Z", "finished_utc": "2026-12-12T00:01:01Z",
                    "body_b64": base64.b64encode(raw).decode()}
        (cache / (digest(url.encode()) + ".json")).write_text(json.dumps(envelope))

    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"rows": rows}))
    out = tmp_path / "out"
    args = ["--cohort", "recurrent", "--plan", str(plan), "--out", str(out), "--responses", str(cache)]
    monkeypatch.setattr(sys, "argv", ["compare", "pilot", *args])
    with pytest.raises(ValueError, match="enrolled digest"):
        comparison.main()
    test_pin = digest(plan.read_bytes())
    monkeypatch.setitem(comparison.PLANS, "recurrent", (test_pin, 2, 9, "9345789"))
    comparison.main()
    pilot_bytes = (out / "pilot.json").read_bytes()
    pilot = json.loads(pilot_bytes)
    assert (pilot["plan_sha256"], pilot["row"]["pmid"]) == (test_pin, "9345789")
    assert pilot["row"]["confirmed_doi"] is None
    monkeypatch.setattr(sys, "argv", ["compare", "full", *args, "--pilot-sha256", "0" * 64])
    with pytest.raises(ValueError, match="enrolled digest"):
        comparison.main()
    assert not (out / "full.json").exists()
    pilot_arg = ["--pilot-sha256", digest(pilot_bytes)]
    target = rows[0]
    uid = target["pmid"]
    monkeypatch.setattr(comparison, "RECOVERY_PMID", uid)
    url = request_url(target["request"])
    target_file = cache / (digest(url.encode()) + ".json")
    held = json.loads(target_file.read_bytes())
    target_file.unlink()
    previous, = cache.iterdir()
    prefix = f"{digest(previous.read_bytes())}  {previous.name}\n"
    monkeypatch.setattr(comparison, "RECOVERY_PREFIX_SHA256", digest(prefix.encode()))
    calls = []

    class Response(io.BytesIO):
        status = 200

        def geturl(self):
            return url

    class Opener:
        def open(self, request, timeout):
            calls.append(request.full_url)
            return Response(base64.b64decode(held["body_b64"]))

    monkeypatch.setattr(transport, "build_opener", lambda *_: Opener())
    for extra in ([], ["--canary-pmid", "9345789"]):
        monkeypatch.setattr(sys, "argv", ["compare", "full", *args, *pilot_arg, "--fetch", *extra])
        with pytest.raises(ValueError, match="designated next PMID"):
            comparison.main()
    monkeypatch.setattr(sys, "argv", ["compare", "canary", *args, *pilot_arg, "--canary-pmid", uid, "--fetch"])
    comparison.main()
    checkpoint = (out / f"canary-{uid}.json").read_bytes()
    comparison.main()  # Retry reopens the same work.
    assert json.loads(checkpoint)["row"]["page"]["sha256"] == held["sha256"]
    assert calls == [url] and (out / f"canary-{uid}.json").read_bytes() == checkpoint
    full_args = ["compare", "full", *args, *pilot_arg, "--canary-pmid", uid, "--canary-sha256"]
    monkeypatch.setattr(sys, "argv", [*full_args, "0" * 64, "--fetch"])
    with pytest.raises(ValueError, match="enrolled digest"):
        comparison.main()
    monkeypatch.setattr(sys, "argv", [*full_args, digest(checkpoint), "--fetch"])
    comparison.main()
    result = json.loads((out / "full.json").read_bytes())
    assert calls == [url] and result["recovery_canary"]["sha256"] == digest(checkpoint)
    assert result["recovery_canary"]["pmid"] == uid
    assert [r["pmid"] for r in result["rows"]] == ["1303324", "9345789"]
    assert result["rows"][1] == pilot["row"]
    assert all(r["confirmed_doi"] is None for r in result["rows"])
    assert result["native_position_states"] == {
        "multiple_registration_candidates": 3, "strong_bibliographic_corroboration": 6}
    manifest = (out / "source-manifest.json").read_bytes()
    with zipfile.ZipFile(out / "crossref-bibliographic-responses.zip") as archive:
        assert archive.namelist() == ["responses/1303324.json", "responses/9345789.json", "manifest.json"]
        assert archive.read("manifest.json") == manifest


def test_replay_validates_receipt_and_archive_members(tmp_path, monkeypatch):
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
    prefix = {}
    same_bytes = path.read_bytes()
    assert read_page(tmp_path, plan, envelope_hashes=prefix) == (receipt, raw, [])
    # A later rewrite cannot authenticate, or invalidate, bytes already selected for comparison.
    save(dict(receipt, started_utc="2026-12-11T00:00:00Z"))
    assert digest(path.read_bytes()) != digest(same_bytes)
    assert prefix == {path.name: digest(same_bytes)}
    monkeypatch.setattr(comparison, "RECOVERY_PREFIX_SHA256", digest(f"{digest(same_bytes)}  {path.name}\n".encode()))
    comparison.check_recovery_prefix(prefix)
    with pytest.raises(ValueError, match="retained recovery envelopes"):
        comparison.check_recovery_prefix({path.name: digest(path.read_bytes())})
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
        if change != {"total-results": 10}:
            with pytest.raises(ValueError, match="Incomplete first result page"):
                read_page(tmp_path, plan, allow_short_page=True)
    raw = json.dumps({**body, "message":{**body["message"], "total-results":2,
                     "items":[{"DOI":"10.1234/a"}, {"DOI":"10.1234/b"}]}}).encode()
    save({**receipt, "sha256":digest(raw), "size_bytes":len(raw)})
    assert len(read_page(tmp_path, plan)[2]) == 2


@pytest.mark.parametrize("actual,total,status,decision", [
    (4, 158105, "short_first_page", "no_supported_hit_in_incomplete_first_page"),
    (0, 7, "short_first_page", "no_supported_hit_in_incomplete_first_page"),
    (0, 0, "reported_zero_results", "provider_reported_zero_results"),
    (2, 2, "all_reported_results_returned", "no_supported_hit_in_returned_page"),
    (5, 20, None, "no_supported_hit_in_returned_page"),
    (2, 1, None, None), (6, 20, None, None),
])
def test_measure_actual_registration_page(tmp_path, actual, total, status, decision):
    row, _ = fixture()
    request = {"method": "GET", "parameters": {"query.bibliographic": "test", "rows": "5"},
               "url": f"{ENDPOINT}?query.bibliographic=test&rows=5"}
    row.update(request=request, pmid="123", native_items=[], esummary_sha256="a"*64, esummary_pointer="/result/123",
               efetch_sha256="b"*64, efetch_article_zero_based=0, pii={"article_ids": []})
    body = {"status": "ok", "message-type": "work-list", "message": {"total-results": total, "items-per-page": 5,
            "query": {"start-index": 0, "search-terms": None}, "items": [{"DOI": f"10.1234/{i}"} for i in range(actual)]}}
    raw = json.dumps(body).encode()
    url = request_url(request)
    receipt = {"effective_url": url, "requested_url": url, "planned_url": request["url"],
               "method": "GET", "http_status": 200, "size_bytes": len(raw), "sha256": digest(raw),
               "started_utc": "2026-12-12T00:01:00Z", "finished_utc": "2026-12-12T00:01:01Z"}
    (tmp_path / (digest(url.encode()) + ".json")).write_text(json.dumps({**receipt, "body_b64": base64.b64encode(raw).decode()}))
    if decision is None:
        with pytest.raises(ValueError, match="first result page"):
            comparison.measure(row, tmp_path, False, allow_short_page=True)
        return
    result, returned = comparison.measure(row, tmp_path, False, allow_short_page=True)
    assert returned == raw and len(result["candidates"]) == actual and result["state"] == decision
    if status:
        assert result["page_scope"] == dict(status=status, expected_first_page_items=min(5, total), actual_returned_items=actual,
                reported_total_results=total, reported_items_per_page=5, requested_rows=5,
                first_page_items_unaccounted_for=min(5, total)-actual)
    else:
        assert "page_scope" not in result


def test_case_linked_metadata_pilot_and_interrupted_resume(tmp_path, monkeypatch):
    selected = ",".join(transport.IDENTITY_FIELDS)
    rows, urls = [], {}
    for uid in ("1", "2", "3"):
        row, item = fixture()
        params = {"query.bibliographic": "Citation control " + uid, "rows": "5", "select": selected}
        url = ENDPOINT + "?" + urlencode(params)
        row.update(pmid=uid, request={"method": "GET", "parameters": params, "url": url},
                   native_items=["/" + uid], esummary_pointer="/result/" + uid, esummary_sha256="a" * 64,
                   efetch_article_zero_based=1, efetch_sha256="b" * 64)
        rows.append(row)
        urls[uid] = url
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"rows": rows}))
    out = tmp_path / "output"
    args = ["--cohort", "case-linked", "--plan", str(plan), "--out", str(out)]
    monkeypatch.setitem(comparison.PLANS, "case-linked", (digest(plan.read_bytes()), 3, 3, "1"))
    monkeypatch.setattr(comparison.time, "sleep", lambda _: None)
    calls = []
    bodies = {}

    class Response(io.BytesIO):
        status = 200

        def geturl(self):
            return self.url

    class Opener:
        def open(self, req, timeout):
            url = req.full_url
            calls.append(url)
            if url == urls["3"] and calls.count(url) == 1:
                raise HTTPError(url, 503, "unavailable", {}, io.BytesIO(b"temporarily unavailable"))
            data = [] if url == urls["2"] else [item]
            body = {"status": "ok", "message-type": "work-list", "message": {"items": data, "total-results": 10,
                    "items-per-page": 5, "query": {"start-index": 0, "search-terms": None}}}
            bodies[url] = json.dumps(body).encode()
            response = Response(bodies[url])
            response.url = url
            return response

    monkeypatch.setattr(transport, "build_opener", lambda *_: Opener())
    monkeypatch.setattr(sys, "argv", ["compare", "pilot", *args, "--fetch"])
    comparison.main()
    pilot = (out / "pilot.json").read_bytes()
    assert calls == [urls["1"]]
    assert json.loads(pilot)["row"]["state"] == "bibliographic_candidate_pending_work_role"
    assert json.loads(pilot)["row"]["confirmed_doi"] is None
    monkeypatch.setattr(sys, "argv", ["compare", "full", *args, "--fetch", "--pilot-sha256", "0" * 64])
    with pytest.raises(ValueError, match="digest"):
        comparison.main()
    assert calls == [urls["1"]]
    full_argv = ["compare", "full", *args, "--pilot-sha256", digest(pilot)]
    monkeypatch.setattr(sys, "argv", [*full_argv, "--fetch"])
    with pytest.raises(ValueError, match="HTTP receipt"):
        comparison.main()
    assert not (out / "full.json").exists()
    comparison.main()
    assert calls == [urls["1"], urls["2"], urls["3"], urls["3"]]
    result = json.loads((out / "full.json").read_bytes())
    assert result["rows"][1]["state"] == "no_supported_hit_in_incomplete_first_page"
    assert all(row["confirmed_doi"] is None for row in result["rows"])
    with zipfile.ZipFile(out / "crossref-bibliographic-responses.zip") as source:
        for uid, url in urls.items():
            assert source.read("responses/" + uid + ".json") == bodies[url]
    monkeypatch.setattr(sys, "argv", full_argv)
    comparison.main()
    assert len(calls) == 4


@pytest.mark.parametrize(("extra", "message"), [
    ({"relation": {}}, "fields in returned works"), ({"abstract": "unselected"}, "fields in returned works"),
    ({"link": []}, "fields in returned works"),
    ({"author": [{"family": "Example", "abstract": "unselected"}]}, "nested registration fields"),
])
def test_explicit_selection_rejects_unrequested_fields_before_storage(tmp_path, monkeypatch, extra, message):
    params = {"query.bibliographic": "Synthetic title", "rows": "5", "select": ",".join(transport.IDENTITY_FIELDS)}
    request = {"url": ENDPOINT + "?" + urlencode(params), "method": "GET", "parameters": params}
    with pytest.raises(ValueError, match="Unexpected query plan"):
        request_url(request)

    class Response(io.BytesIO):
        status = 200

        def geturl(self):
            return request["url"]

    class Opener:
        def open(self, req, timeout):
            assert req.full_url == request["url"]
            return Response(json.dumps({"status": "ok", "message-type": "work-list", "message": {
                "items": [{"DOI": "10.1234/example", **extra}], "total-results": 1,
                "items-per-page": 5, "query": {"start-index": 0, "search-terms": None}}}).encode())

    monkeypatch.setattr(transport, "build_opener", lambda *_: Opener())
    with pytest.raises(ValueError, match=message):
        read_page(tmp_path, request, True, allow_short_page=True, explicit_identity=True)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("component", [
    {"author": [{"given": "A", "abstract": "unselected"}]},
    {"author": [{"affiliation": [{"name": "Institute", "id": [{"id": "A", "link": "unselected"}]}]}]},
    {"issued": {"date-parts": [[2001]], "reference": []}},
    {"title": [{"given": "unselected"}]},
])
def test_explicit_selection_rejects_unexpected_nested_fields(component):
    assert not transport.matches_shape({"DOI": "10.1234/test", **component}, transport.IDENTITY_SHAPE)


def test_ordinary_selected_nested_bibliographic_metadata():
    row = {"DOI": "10.1234/test", "author": [{"given": "A", "family": "Example", "sequence": "first",
           "affiliation": [{"name": "Institute", "place": ["City"],
                            "id": [{"id": "ROR example", "id-type": "ROR"}]}],
           "role": [{"role": "author", "vocabulary": "example"}]}], "issued": {"date-parts": [[2001, 5]]}}
    assert set(transport.IDENTITY_SHAPE) == set(transport.IDENTITY_FIELDS)
    assert transport.matches_shape(row, transport.IDENTITY_SHAPE)


@pytest.mark.parametrize(("first", "reason"), [
    ([{"DOI": "unusable"}], "missing-or-malformed-doi"), ([{}], "missing-or-malformed-doi"),
    ([{"DOI": None}], "missing-or-malformed-doi"), ([{"DOI": 123}], "missing-or-malformed-doi"),
    ([{"DOI": "10.1234/A"}, {"DOI": "10.1234/a"}], "repeated-doi"),
])
def test_scoped_rejected_bytes_survive_corrected_doi_retry(tmp_path, monkeypatch, first, reason):
    params = {"query.bibliographic": "Test work", "rows": "5", "select": ",".join(transport.IDENTITY_FIELDS)}
    url = ENDPOINT + "?" + urlencode(params)
    request = {"method": "GET", "url": url, "parameters": params}
    raw = [json.dumps({"status": "ok", "message-type": "work-list", "message": {
           "items": items, "total-results": len(items), "items-per-page": 5,
           "query": {"start-index": 0, "search-terms": None}}}).encode()
           for items in (first, [{"DOI": "10.1234/ok"}])]
    calls = []

    class Response(io.BytesIO):
        status = 200

        def geturl(self):
            return url

    class Opener:
        def open(self, req, timeout):
            calls.append(req.full_url)
            return Response(raw[len(calls) - 1])

    monkeypatch.setattr(transport, "build_opener", lambda *_: Opener())
    opts = {"allow_short_page": True, "explicit_identity": True}
    with pytest.raises(ValueError, match=reason):
        read_page(tmp_path, request, True, **opts)
    key = digest(url.encode())
    assert not (tmp_path / (key + ".json")).exists()
    witness, = (tmp_path / "rejected" / key / reason).glob("*.json")
    held = witness.read_bytes()
    assert digest(held) == witness.stem and base64.b64decode(json.loads(held)["body_b64"]) == raw[0]
    assert read_page(tmp_path, request, True, **opts)[1] == raw[1]
    assert read_page(tmp_path, request, True, **opts)[1] == raw[1]
    assert calls == [url, url] and witness.read_bytes() == held

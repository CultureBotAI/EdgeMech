"""Regression controls for offline case-bibliography request eligibility, #321."""

import csv
import gzip
import io
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import plan_case_linked_bibliographic_requests_20261212 as plan  # noqa: E402


@pytest.mark.parametrize(("holds", "note", "doi", "prior", "xml", "expected"), [
    (["1"], {}, [], False, True, "lane_hold"),
    ([], {"status": "serial_count_control"}, [], False, True, "serial_count_control"),
    ([], {"status": "native_edition_only"}, [], False, True, "native_edition_only"),
    ([], {}, ["10.1234/example"], False, True, "already_attributed"),
    ([], {}, [], True, True, "prior_title_request"),
    ([], {}, [], False, False, "summary_only"),
])
def test_planning_scope(holds, note, doi, prior, xml, expected):
    assert plan.status("1", holds, note, doi, prior, xml) == expected


def test_duplicate_native_key_cannot_overwrite_portable_doi_state():
    fields = ["record_pointer", "item_pointer", "pmid", "native_role", "pubmed_response_sha256",
              "med_status", "pubmed_status", "openalex_status", "openalex_candidate_doi", "v4_role",
              "medra_disposition", "registered_object_role", "journal_identifier_role",
              *(f"v{n}_confirmed_doi" for n in range(4, 11))]
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=fields, delimiter="\t")
    writer.writeheader()
    row = {"record_pointer": "/2", "item_pointer": "/2/External links/literature/1", "pmid": "1"}
    writer.writerow(row)
    writer.writerow({**row, "v10_confirmed_doi": "10.1234/example"})
    with pytest.raises(ValueError, match="Repeated portable citation position"):
        plan.portable_items(gzip.compress(stream.getvalue().encode()))


def test_only_registration_identity_fields_enter_the_planned_wire_url():
    params = {"query.bibliographic": "A Work Smith 1992 1 2", "rows": "5"}
    url = plan.ENDPOINT + "?" + urlencode(params)
    source = {"method": "GET", "parameters": params, "url": url}
    request = plan.restricted_request(source)
    actual = parse_qs(urlsplit(request["url"]).query)
    fields = actual["select"][0].split(",")
    assert fields == list(plan.SELECT)
    assert {"abstract", "reference", "link", "resource", "relation"}.isdisjoint(fields)
    assert set(actual) == {"query.bibliographic", "rows", "select"}
    assert source["url"] == url and "select" not in params
    with pytest.raises(ValueError, match="Invalid bibliographic request"):
        plan.restricted_request({**source, "parameters": {**params, "mailto": "redacted"}})
    with pytest.raises(ValueError, match="Different source URL"):
        plan.restricted_request({**source, "url": url + "&select=abstract"})

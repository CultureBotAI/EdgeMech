"""Verify publisher ownership, native bibliography identity and cumulative work/holdings semantics."""

import json
import sys
from copy import deepcopy
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import append_cnki_journal_attributions_20261211 as reader  # noqa: E402


class Members(dict):
    def read(self, name):
        return self[name]


def fixture(owned=True):
    doi, pmid = "10.9999/test", "13"
    native = {"native_role": "bibliography", "record_pointer": "/5", "item_pointer": "/5/External links/literature/1"}
    response = {"uid": pmid, "articleids": [{"value": pmid, "idtype": "pubmed"}], "lang": ["eng"], "pubdate": "2000"}
    pubmed = Members({"page": json.dumps({"result": {pmid: response}}).encode()})
    page = {"url": "https://example.org/article", "status": 200, "retrieved_at": "2000-01-02", "citation_tags": [],
            "selected_elements": {"paperDetail_doi": "DOI: " + doi} if owned else {"cited_doi": doi}}
    journal = Members({"13/front.json": json.dumps(page).encode()})
    role = {"doi": doi, "pmid": pmid, "pubmed_response_member": "page", "pubmed_response_sha256": reader.digest(pubmed["page"]),
            "pubmed_pointer": "/result/" + pmid, "role": "publisher_article_identifier_verified", "native_items": [native],
            "reason": "Article citation metadata", "evidence": [
                {"member": "13/front.json", "url": page["url"], "sha256": reader.digest(journal["13/front.json"])}]}
    item = {**native, "pmid": pmid, "openalex_status": "same_work_doi", "openalex_candidate_doi": doi,
            "disposition": "outside_checked_registry", "v6_confirmed_doi": "", "pubmed_response_sha256": role["pubmed_response_sha256"]}
    return role, pubmed, journal, [item]


def test_requires_doi_owned_by_article():
    role, pubmed, journal, items = fixture()
    original = deepcopy(items)
    item, extra = reader.source_row(role, pubmed, journal, items)
    assert items == original and item == original[0] and extra[-1] == role["doi"]
    with pytest.raises(ValueError, match="article-owned"):
        reader.source_row(*fixture(owned=False))


def test_rejects_sibling_citation_and_existing_confirmation():
    role, pubmed, journal, items = fixture()
    role["native_items"][0]["item_pointer"] = "/5/External links/literature/2"
    with pytest.raises(ValueError, match="native citation"):
        reader.source_row(role, pubmed, journal, items)
    role, pubmed, journal, items = fixture()
    items[0]["v6_confirmed_doi"] = "10.9999/prior"
    with pytest.raises(ValueError, match="Predecessor"):
        reader.source_row(role, pubmed, journal, items)


def test_prior_route_is_preserved_and_unknown_m5_is_explicit():
    new = dict(zip(reader.WORK, reader.work_row("10.9999/test", None, "13", set()), strict=True))
    assert new["m1_held"] == "0" and new["m5_held"] == "NA"
    with pytest.raises(ValueError, match="positive holdings"):
        reader.work_row("10.9999/test", None, "13", {"pmid:13"})
    prior = {k: new[k] for k in reader.WCOLS}
    prior.update(v6_source_routes="literal", m5_held="1")
    updated = reader.work_row("10.9999/test", prior, "13", set())
    assert updated[:len(prior)] == list(prior.values())
    assert updated[-3:] == ["literal+" + reader.ROUTE, "13", "1"]

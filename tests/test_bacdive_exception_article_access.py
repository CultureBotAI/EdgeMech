"""Check the residual DOI cohort's identity, canary and text-availability boundaries."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import bacdive_exception_article_inventory_20261210 as inventory  # noqa: E402
import check_bacdive_deleted_doi_index_20261210 as deleted  # noqa: E402
import measure_bacdive_exception_text_20261210 as access  # noqa: E402
import summarize_bacdive_exception_text_20261210 as summary  # noqa: E402


def core_page(keys, hits):
    return {"hitCount": len(hits), "resultList": {"result": hits},
            "request": {"queryString": " OR ".join('DOI:"' + k + '"' for k in keys), "resultType": "core"}}


def test_prior_pmid_from_another_work_cannot_provide_an_abstract():
    doi = "10.0000/work"
    target = {"trusted_pmid": "17", "retained_abstracts": [], "indexed_metadata": []}
    wrong = {"doi": doi, "source": "MED", "pmid": "18", "id": "18", "abstractText": "Other work."}
    inconsistent = {**wrong, "id": "17"}
    correct = {**wrong, "pmid": "17", "id": "17", "abstractText": "Correct work."}
    inventory.inspect_provider(json.dumps(core_page([doi], [wrong, inconsistent, correct])), "src", {doi: [target]})
    assert [r["identifier"] for r in target["retained_abstracts"]] == [["MED", "17"]]
    assert target["retained_abstracts"][0]["sha256"] == access.digest(b"Correct work.")


@pytest.mark.parametrize("change", ["query", "hit_count"])
def test_changed_or_truncated_provider_response_fails(change):
    doi = "10.0000/test"
    page = core_page([doi], [])
    if change == "query":
        page["request"]["queryString"] = "unrelated"
    else:
        page["hitCount"] = 1
    with pytest.raises(ValueError):
        access.observations("epmc", page, [doi])


def test_offline_replay_preserves_wrong_doi_as_unattributed(tmp_path):
    doi = access.PILOT
    source = {"rows": {doi: {"work": doi, "trusted_pmid": None}}}
    matching = {"doi": doi, "source": "MED", "pmid": "17", "id": "17", "title": "Other title.",
                "abstractText": "Available text."}
    other = {**matching, "doi": "10.0000/unrelated", "id": "19", "pmid": "19"}
    page = core_page([doi], [matching, other])
    cached = tmp_path / (access.digest(access.lookup_url("epmc", [doi]).encode()) + ".json")
    cached.write_text(json.dumps(page))
    report = access.run("epmc", {doi}, source, tmp_path, doi, False, False)
    hits, unmatched = summary.check_pages(report, source, tmp_path, {doi}, {doi: ["Expected title"]})
    assert not hits[doi][0]["registry_title_match"]
    assert hits[doi][0]["med_identity_consistent"]
    assert unmatched == [{"source": "MED", "identifier": "19", "returned_doi": "10.0000/unrelated",
                          "page_sha256": access.digest(cached.read_bytes())}]
    assert set(hits) == {doi}


def test_title_comparison_ignores_markup_typography_and_trailing_punctuation():
    assert summary.title_key("<i>Genus</i> sécond sp. nov.") == summary.title_key("Genus second sp nov")
    assert summary.title_key("Erratum: Title") != summary.title_key("Title")


@pytest.mark.parametrize("empty", ["<jats:abstract><jats:title>Abstract</jats:title></jats:abstract>",
                                   "<p> Summary: </p>", "<p> &nbsp; </p>"])
def test_placeholder_deposit_remains_eligible_for_core(tmp_path, monkeypatch, empty):
    doi = access.PILOT
    enrollment = {"rows": {doi: {"work": doi, "trusted_pmid": None, "already_has_text": False}}}
    source = tmp_path / "enrollment"
    source.write_text(json.dumps(enrollment))
    deposited = {"status": "ok", "message-type": "work-list",
                 "message": {"items": [{"DOI": doi, "type": "journal-article", "abstract": empty}],
                             "total-results": 1}}
    dest = tmp_path / (access.digest(access.lookup_url("crossref", [doi]).encode()) + ".json")
    dest.write_text(json.dumps(deposited))
    prior = {"retained_abstracts": []}
    inventory.inspect_provider(dest.read_bytes(), "page", {doi: [prior]})
    assert prior["retained_abstracts"] == []
    cross = access.run("crossref", {doi}, enrollment, tmp_path, doi, False, False)
    cross_file = tmp_path / "crossref"
    observations, _ = summary.check_pages(cross, enrollment, tmp_path, {doi}, {})
    assert cross["rows"][doi]["matches"][0]["abstract_sha256"] is None
    assert observations[doi][0]["abstract_sha256"] is None
    hit = {"doi": doi, "source": "MED", "pmid": "17", "id": "17", "abstractText": "Actual summary text."}
    core_file = tmp_path / (access.digest(access.lookup_url("epmc", [doi]).encode()) + ".json")
    core_file.write_text(json.dumps(core_page([doi], [hit])))
    result = tmp_path / "core"
    monkeypatch.setattr(access, "ENROLLMENT", access.digest(source.read_bytes()))
    cross["enrollment_sha256"] = access.ENROLLMENT
    cross_file.write_text(json.dumps(cross))
    monkeypatch.setattr(sys, "argv", ["reader", "--provider", "epmc", "--enrollment", str(source),
                                     "--cache", str(tmp_path), "--out", str(result), "--crossref-full", str(cross_file),
                                     "--crossref-sha256", access.digest(cross_file.read_bytes())])
    access.main()
    assert json.loads(result.read_bytes())["rows"][doi]["matches"][0]["abstract_sha256"] == access.digest(
        hit["abstractText"].encode())


def test_historical_pmid_requires_the_same_raw_title_bearing_bibliography_object(monkeypatch):
    doi = "10.0000/test"
    record = {"External links": {"literature": [{"DOI": doi, "title": "Registered article"},
                                                {"DOI": "10.0000/other", "Pubmed-ID": "17"}]}}
    monkeypatch.setattr(deleted, "iter_records", lambda _: [(1, record)])
    with pytest.raises(ValueError, match="Missing same-item"):
        deleted.raw_citations(None, {doi: "17"})
    record["External links"]["literature"][0]["Pubmed-ID"] = "17"
    witnesses = deleted.raw_citations(None, {doi: "17"})[doi]
    result = deleted.compare({"title": "Different article", "abstract_sha256": "a"}, witnesses)
    assert not result["raw_title_match"]
    assert result["bibliography"] == [{"pointer": "/1/External links/literature/0",
                                       "title": "Registered article", "pmids": ["17"]}]


def test_failed_control_never_starts_expansion(tmp_path, monkeypatch):
    pilot = tmp_path / "pilot"
    pilot.write_text("{}")
    source = {"rows": {access.PILOT: {"work": access.PILOT, "trusted_pmid": None, "already_has_text": False}}}
    monkeypatch.setattr(access, "checked_file", lambda *a: json.dumps(source))
    modes = []

    def observe(provider, eligible, enrollment, cache, key, single, live):
        modes.append((single, live))
        return {"scope": "single"}

    monkeypatch.setattr(access, "run", observe)
    monkeypatch.setattr(sys, "argv", ["runner", "--provider", "crossref", "--cache", str(tmp_path),
                                     "--enrollment", str(tmp_path / "enrolled"), "--out", str(tmp_path / "out"),
                                     "--online", "--verified-pilot", str(pilot)])
    with pytest.raises(ValueError, match="saved real pilot differs"):
        access.main()
    assert modes == [(True, False)] and not (tmp_path / "out").exists()

"""Exercise bounded DOI/title identity checks against synthetic registry records."""

import base64
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def titles(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("check_remaining_microbedecoder_titles_20261210")


def result(items):
    return {
        "status": "ok",
        "message-type": "work-list",
        "message": {"items": items, "total-results": len(items)},
    }


def record():
    return {
        "DOI": "10.0000/ONE",
        "title": ["An <i>example</i> title"],
        "type": "journal-article",
        "page": "20-26",
        "volume": "14",
        "author": [{"family": "Pérez"}],
        "published-print": {"date-parts": [[1993]]},
    }


def test_exact_request_scope_and_visible_absence(titles):
    one = record()
    keys = ["10.0000/one", "10.0000/missing"]
    assert titles.records(result([one]), keys) == {keys[0]: one}
    assert titles.compare({}, None) == {"outcome": "not_returned"}
    for response in [result([one, one]), result([{"DOI": "10.0000/another"}])]:
        with pytest.raises(ValueError):
            titles.records(response, keys)
    truncated = result([one])
    truncated["message"]["total-results"] = 2
    with pytest.raises(ValueError):
        titles.records(truncated, keys)


def test_native_citation_controls_the_match(titles):
    prior = {
        "native_reference": "Perez, P. An example title. Journal 14, 20-26 (1993).",
        "historical_matched_title": "An example title.",
    }
    one = record()
    assert titles.compare(prior, one)["outcome"] == "matching_title_author_year"
    assert all(titles.compare(prior, one)["anchors"].values())
    missing = {**prior, "native_reference": "Another work (1993)."}
    assert titles.compare(missing, one)["outcome"] == "bibliographic_variation_requires_review"
    assert titles.compare(prior, {**one, "title": []})["outcome"] == "missing_or_ambiguous_title"
    assert titles.compare(prior, {**one, "type": "posted-content"})["outcome"] == (
        "resource_type_requires_review"
    )
    assert titles.compare(prior, {**one, "relation": {"is-version-of": ["record"]}})["outcome"] == (
        "registered_relationship_requires_review"
    )
    for altered in [
        {"title": ["Correction: An example title"]},
        {"update-to": [{"type": "correction"}]},
    ]:
        assert (
            titles.compare(prior, {**one, **altered})["outcome"]
            == "notice_or_update_requires_review"
        )


def test_title_subtitle_and_coauthors_with_damaged_first_author(titles):
    one = {
        **record(),
        "subtitle": ["Second part"],
        "author": [{"family": "Pérez"}, {"family": "Lin"}, {"family": "Gray"}],
    }
    prior = {
        "native_reference": "P�rez, Lin, Gray. An example title. Second part. J 14, 20 (1993).",
        "historical_matched_title": "An example title. Second part.",
    }
    result = titles.compare(prior, one)
    assert result["outcome"] == "matching_title_coauthors_year_volume_page"
    assert not result["anchors"]["first_author_in_native_reference"]
    assert result["matching_coauthors"] == ["Gray", "Lin"]
    assert (
        titles.compare(
            {**prior, "native_reference": prior["native_reference"].replace("Gray", "")}, one
        )["outcome"]
        == "bibliographic_variation_requires_review"
    )


def test_native_bytes_are_checked_before_lossy_display(titles):
    raw = b"P\xe9rez"
    ident = {"occurrence_id": "one", "row_sha256": "r"}
    physical = {**ident, "fields": {"source_citation_base64": base64.b64encode(raw).decode()}}
    assignment = {**ident, "native_citation_sha256": titles.digest(raw)}
    candidate = {"native_reference": "P�rez"}
    assert titles.enrolled_citation(physical, assignment, candidate) == raw
    physical["fields"]["source_citation_base64"] = base64.b64encode("P�rez".encode()).decode()
    with pytest.raises(ValueError):
        titles.enrolled_citation(physical, assignment, candidate)

"""Test public resource-DOI metadata identity, item role and staged acquisition."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import check_bacdive_repository_summaries_20261210 as check  # noqa: E402


def record(doi, number=8):
    return {"id": number, "resource_doi": doi, "doi": "10.6084/item", "is_public": True,
            "status": "public", "title": "Original paper", "defined_type_name": "journal contribution",
            "version": 2, "files": [], "description": "This article describes an independent observation on the original specimen.",
            "license": {"name": "In Copyright"}, "url_public_html": "https://example.org/item",
            "is_metadata_record": True, "modified_date": "2026-12-10"}


def test_repository_description_and_item_identifier_remain_distinct():
    row = check.measurement(check.FIRST, ["Original paper"], record(check.FIRST))
    assert row["resource_doi"] == check.FIRST and row["item_doi"] == "10.6084/item"
    assert row["item_version"] == 2 and row["repository_file_count"] == 0
    assert row["description_sha256"] and row["description_characters"] > 0
    assert "specimen" not in str(row)


@pytest.mark.parametrize("changes", [{"title": "Data for Original paper"},
                                     {"defined_type_name": "dataset"}, {"description": "Original paper"}])
def test_supplements_other_titles_and_repeated_titles_are_not_article_summaries(changes):
    outcome = check.measurement(check.FIRST, ["Original paper"], {**record(check.FIRST), **changes})
    assert outcome["description_sha256"] is None


def test_wrong_resource_doi_is_rejected_even_when_item_doi_matches():
    with pytest.raises(ValueError, match="Wrong item"):
        check.measurement(check.FIRST, ["Original paper"], {**record(check.SECOND), "doi": check.FIRST})


def test_resource_search_uses_all_pages_and_journal_detail(monkeypatch, tmp_path):
    monkeypatch.setattr(check, "PAGE", 1)
    seen = []

    def response(cache, name, url, data, fetch):
        seen.append(url)
        if data:
            query = json.loads(data)
            assert query["resource_doi"] == check.FIRST
            return ([{"id": 8, "resource_doi": check.FIRST}] if "page" not in query else []), "search"
        return record(check.FIRST), "detail"

    monkeypatch.setattr(check, "response", response)
    row = check.check_case(check.FIRST, {"registry_titles": ["Original paper"]}, tmp_path, True)
    assert seen == [check.BASE + "/search", check.BASE + "/8", check.BASE + "/search"]
    assert row["status"] == "matched_article_repository_summary"
    assert len(row["search_response_sha256"]) == 2


def test_expansion_checks_saved_controls_before_unseen_dois(monkeypatch, tmp_path):
    asked = []

    def inspect(doi, case, cache, online):
        asked.append((doi, online))
        return {"search_response_sha256": [check.FIRST_SEARCH],
                "items": [{"response_sha256": check.FIRST_RECORD, "description_sha256": check.FIRST_SUMMARY}]}

    monkeypatch.setattr(check, "check_case", inspect)
    (tmp_path / "first-control.json").write_text("{}")
    with pytest.raises(ValueError, match="Saved control differs"):
        check.run({check.FIRST: {}, check.SECOND: {}, "another": {}}, tmp_path, "full", True)
    assert asked == [(check.FIRST, False)]


def test_variant_requires_identity_beyond_the_final_notation():
    item = {"item_id": 22834838, "response_sha256": "known"}
    case = {"literal_doi": check.SECOND, "registry_titles": ["Original, long title (22: 63)"]}
    index = {"work": check.SECOND, "source": {"doi": check.SECOND, "exact_doi": True, "receipt_sha256": "known",
                                             "title": "Original, long title (22:ω63)"}}
    raw = {**record(check.SECOND, 22834838), "version": 1, "title": "Unrelated title (22 : 6 omega 3)"}
    with pytest.raises(ValueError, match="Title difference"):
        check.corroborate_colwellia(item, case, index, raw)


def test_typed_work_relation_survives_repository_item_classification():
    raw = {"related_materials": [
        {"identifier": check.FIRST.upper(), "identifier_type": "DOI", "relation": "IsSupplementTo",
         "link": "https://doi.org/" + check.FIRST},
        {"identifier": check.SECOND, "identifier_type": "DOI", "relation": "Cites"}]}
    assert check.resource_relations(raw, check.FIRST) == [
        {"identifier": check.FIRST.upper(), "identifier_type": "DOI", "relation": "IsSupplementTo",
         "link": "https://doi.org/" + check.FIRST}]


def test_failed_second_item_control_refuses_any_new_search(monkeypatch, tmp_path):
    first = {"search_response_sha256": [check.FIRST_SEARCH],
             "items": [{"response_sha256": check.FIRST_RECORD, "description_sha256": check.FIRST_SUMMARY}]}
    wrong = {"search_response_sha256": ["changed"], "items": []}
    (tmp_path / "first-control.json").write_text(json.dumps(first))
    (tmp_path / "second-control.json").write_text(json.dumps(wrong))
    asked = []

    def read(doi, case, cache, online):
        asked.append((doi, online))
        return first if doi == check.FIRST else wrong

    monkeypatch.setattr(check, "check_case", read)
    with pytest.raises(ValueError, match="Live control"):
        check.run({check.FIRST: {}, check.SECOND: {}, "another": {}}, tmp_path, "full", True)
    assert asked == [(check.FIRST, False), (check.SECOND, False)]

"""Keep bibliography and same-work metadata roles distinct in retained source matches."""

import csv
import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from check_retained_publisher_item_identifiers_20261211 import (  # noqa: E402
    check_positive_control,
    crossref_works,
    unresolved_items,
    work_matches,
)


def test_original_work_identifier_and_title_stay_separate_from_citations():
    item = {"DOI": "10.9999/unit", "title": ["A title."], "alternative-id": ["AB-345"],
            "reference": [{"article-title": "Another article", "DOI": "10.9999/other"}]}
    page = {"status": "ok", "message-type": "work-list", "message": {"items": [item]}}
    assert list(crossref_works(page)) == [("/message/items/0", item)]
    matches = work_matches(item, {"a title": {"1"}, "another article": {"2"}}, {"AB-345": {"3"}})
    assert matches == {"1": {"same_title"}, "3": {"same_alternative_id"}}
    assert not work_matches({**item, "DOI": ""}, {"a title": {"1"}}, {})


def test_wrapped_single_and_list_pointers_resolve_in_the_source_document():
    work = {"DOI": "10.9999/resolved"}
    for kind, message in [("work", work), ("work-list", {"items": [work]})]:
        body = {"status": "ok", "message-type": kind, "message": message}
        source = {"status": 200, "body": body}
        (pointer, observed), = crossref_works(source)
        target = source
        for part in pointer.removeprefix("/").split("/"):
            target = target[int(part)] if isinstance(target, list) else target[part]
        assert target is observed is work


def test_later_unresolved_table_preserves_native_singleton_and_list_items():
    def reader():
        return csv.DictReader(io.StringIO(
            "pmid\titem_pointer\trecord_pointer\tnative_role\tpubmed_status\tpubmed_response_sha256\t"
            "v4_confirmed_doi\tv8_confirmed_doi\topenalex_candidate_doi\n"
            "8\t/2/External links/literature\t/2\tbibliography\tno_typed_doi\tabc\t\t\t10.1234/a\n"
            "8\t/7/External links/literature/0\t/7\tbibliography\tno_typed_doi\tabc\t\t\t10.1234/a\n"
            "9\t/3/External links/literature/0\t/3\tbibliography\tno_typed_doi\tdef\t\t10.1234/work\t\n"
        ), delimiter="\t")

    locators = {"8": {"uid": "8", "source_sha256": "abc"}}
    assert unresolved_items(reader(), locators, "v8_confirmed_doi", 2, None) == (
        {"8": ["/2/External links/literature", "/7/External links/literature/0"]}, {"8": "10.1234/a"})
    with pytest.raises(ValueError, match="latest"):
        unresolved_items(reader(), locators, "v4_confirmed_doi", 2, None)
    with pytest.raises(ValueError, match="Incomplete"):
        unresolved_items(reader(), locators, "v8_confirmed_doi", 1, "8")


def test_original_title_belongs_to_registry_work_and_is_an_optional_lead():
    work = {"DOI": "10.1234/work", "title": ["A translated title"], "original-title": ["The Original."],
            "reference": [{"original-title": "A cited work"}]}
    titles = {"the original": {"3"}, "a cited work": {"8"}}
    assert work_matches(work, titles, {}) == {}
    assert work_matches(work, titles, {}, original_titles=True) == {"3": {"same_original_title"}}
    assert not work_matches({"DOI": "10.1234/unit", "title": [".", " "]}, {"": {"9"}}, {})


def test_saved_pilot_requires_expected_registered_title_match():
    data = {"item_doi_column": "v8_confirmed_doi", "by_pmid": {"7": {"registry_leads": []}}}
    with pytest.raises(ValueError, match="Positive"):
        check_positive_control(data, "7", "v8_confirmed_doi", "10.1234/work")

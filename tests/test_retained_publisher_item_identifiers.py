"""Keep bibliography and same-work metadata roles distinct in retained source matches."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from check_retained_publisher_item_identifiers_20261211 import (  # noqa: E402
    crossref_works,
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

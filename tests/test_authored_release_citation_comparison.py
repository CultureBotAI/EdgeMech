"""Keep own-row and documented alias matches distinct in the release citation comparison."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compare_authored_release_citations_20261211 import (
    citations,
    disposition,
    fraction_groups,
    other_token,
)


def test_same_literal_and_documented_work_links():
    first, final, other = "10.1234/first", "10.1234/final", "10.1234/other"
    aliases = {first: final}
    assert disposition(first, final, [first], aliases) == "same_literal_doi"
    assert disposition(first, final, [final], aliases) == "documented_work_doi_only"
    assert disposition(final, final, [first], aliases) == "documented_work_doi_only"
    assert disposition(first, final, [other], aliases) == "no_matching_publication_doi"
    cell = "https://bacdive.dsmz.de/strain/1|DOI:10.1234/FIRST"
    (found,) = citations(cell)
    assert found["field"] == "publications" and found["key"] == first
    assert cell[slice(*found["span"])] == found["literal"]
    assert not any(other_token(t) for t in cell.split("|"))
    assert other_token("another-prefix:10.1234/extra")


def test_work_shared_by_an_exported_and_an_unexported_binding():
    rows = [
        {"work": "one", "disposition": "same_literal_doi"},
        {"work": "one", "disposition": "no_matching_publication_doi"},
        {"work": "two", "disposition": "no_matching_publication_doi"},
    ]
    assert fraction_groups(rows, "work", {"same_literal_doi"}) == {"some": 1, "none": 1}

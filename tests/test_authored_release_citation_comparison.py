"""Keep own-row and documented alias matches distinct in the release citation comparison."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compare_authored_release_citations_20261211 import (
    citations,
    disposition,
    fraction_groups,
    other_token,
    verified_control_first,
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


@pytest.mark.parametrize("prefix", ["http://", "https://", "HTTP://"])
def test_pubmed_url_is_one_recognized_token(prefix):
    url = prefix + "pubmed.ncbi.nlm.nih.gov/123/"
    assert [(entry["kind"], entry["key"]) for entry in citations(url)] == [("pmid", "123")]
    assert not other_token(url)


def test_wrong_pilot_row_hash_prevents_second_physical_read():
    from compare_authored_release_citations_20261211 import encoded

    visits = []
    key = "10.1234/control"

    def physical_groups():
        for n in [2, 1]:
            visits.append(n)
            yield [
                dict(
                    ordinal=n,
                    row_sha256="a" * 64,
                    field_key=key,
                    work_key=key,
                    release_dois=[key],
                    disposition="same_literal_doi",
                )
            ]

    pilot, _ = verified_control_first(physical_groups(), 2, key, None)
    assert visits == [2]
    visits.clear()
    original = encoded(pilot)
    pilot["rows"][0]["row_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="Persisted pilot differs"):
        verified_control_first(physical_groups(), 2, key, encoded(pilot))
    assert visits == [2]
    visits.clear()
    _, rows = verified_control_first(physical_groups(), 2, key, original)
    assert visits == [2, 1] and [row["ordinal"] for row in rows] == [1, 2]

"""Check author-order, version and coordinate evidence in a retained CSL registration."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compare_medra_pubmed_identity_20261211 import comparison, decide  # noqa: E402


def example(**changes):
    native = {"uid": "391", "title": "Example", "vernaculartitle": "", "source": "J Example",
              "fulljournalname": "Journal of Example", "pubdate": "2010 Spring", "volume": "4",
              "issue": "1", "pages": "177-81", "issn": "1234-1234", "essn": "",
              "authors": [{"name": "Smith AB"}, {"name": "Meyer J"}]}
    csl = {"type": "article-journal", "title": "Example.", "container-title": "Journal of Example",
           "ISSN": ["1234-1234"], "issued": {"date-parts": [[2010]]}, "volume": "4", "issue": "1",
           "page": "177–181", "author": [{"family": "Smith", "given": "Anna Beth"},
                                         {"family": "Meyer", "given": "Jane"}]}
    csl.update(changes)
    return comparison(native, csl)


def test_positive_keeps_order_and_expands_abbreviated_end_page():
    evidence = example()
    assert decide(evidence)[0] == "primary_article_verified"
    assert evidence["ordered_byline"]["matching_positions"] == [1, 2]
    assert evidence["fields"]["last_page"] == "agree"


def test_permuted_authors_and_different_date_are_retained():
    authors = [{"family": "Meyer", "given": "J"}, {"family": "Smith", "given": "A B"}]
    assert decide(example(author=authors, issued={"date-parts": [[2011]]})) == (
        "unresolved", ["same_names_different_order", "year_differ"])


def test_differing_issns_cannot_use_equal_venue_and_explicit_version_retains_its_role():
    assert decide(example(ISSN=["7777-7777"])) == ("unresolved", ["venue_or_serial_unconfirmed"])
    assert decide(example(relation={"is-version-of": [{"id": "10.1234/example"}]}))[0] == "alternate_version_or_deposit"
    assert decide(example(version="2"))[0] == "unresolved"

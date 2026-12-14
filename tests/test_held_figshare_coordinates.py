"""Regression tests for bibliographic ambiguity and DOI spelling comparisons."""

import json

from scripts.adhoc.check_figshare_held_article_coordinates import bibliographic_match, insertion


def test_spelling_must_preserve_entire_cell():
    assert insertion("0.1034/abc", "10.1034/abc") == {"offset": 0, "text": "1"}
    assert insertion("10.1234/a7", "10.1234/a7-0") == {"offset": 10, "text": "-0"}
    assert insertion("10.1034/abc", "10.1014/abc") is None
    assert insertion("DOI", "10.1034/abc") is None


def test_unique_article_and_matching_authority_required():
    doi = "10.1234/fixture"
    witness = dict(
        pmid="81",
        doi=[doi],
        exact=True,
        shared_deposits=["COLL 23"],
        year_matches=True,
        first_page_matches=True,
    )
    row = dict(type_publication_doi=doi, species="Genus example", witnesses=json.dumps([witness]))
    paper = dict(doi=doi, pmid="81", title="Genus example sp. nov.")
    assert bibliographic_match(row, [paper, paper])
    assert not bibliographic_match(row, [paper, dict(paper, pmid="82")])
    assert not bibliographic_match(row, [dict(paper, title="Genus examplea")])
    assert not bibliographic_match(dict(row, witnesses="[]"), [paper])
    assert not bibliographic_match(row, [])

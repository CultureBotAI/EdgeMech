"""Synthetic checks for explicit DOI coordinates and same-item vernacular metadata."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from resolve_registry_publication_roles_20261211 import literal_coordinates, resolve  # noqa: E402


def test_separate_labeled_coordinates_match_but_suffix_alone_is_insufficient():
    med = {"volume":"29","issue":"5 Suppl","pages":"1811-15"}
    assert literal_coordinates("10.9999/demo/29/5(sup)/2019/1811-1815",med)
    assert not literal_coordinates("10.9999/demo/29/5/2019/1811-1815",med)
    assert not literal_coordinates("10.9999/demo/1811-1815",med)


def test_matching_vernacular_title_preserves_disjoint_issns():
    med = {"title":"English title","pages":"10-11","volume":"1","issue":"1"}
    evidence = {"registered_titles":["Titel."],"pubmed_fields":med,"article_number":None,"relations":{},
                "registry_type":"journal-article","fields":{"title":"differ","issn":"differ","year":"agree"}}
    row = {"openalex_doi":"10.9999/demo","pmid":"7","registry_evidence":evidence,
           "disposition":"unresolved_bibliographic_discrepancy"}
    revised = resolve(row, {**med,"uid":"7","vernaculartitle":"Titel"}, "a"*64)
    assert revised["vernacular_title"] == "agree"
    assert revised["disposition"] == "unresolved_bibliographic_discrepancy"

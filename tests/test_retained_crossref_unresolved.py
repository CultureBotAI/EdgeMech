"""Bibliographic retrieval agreement never promotes approximate titles to primary DOI identity."""

import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"adhoc"))
from match_retained_crossref_to_unresolved_20261212 import match_basis  # noqa: E402
from unresolved_crossref_comparison_sources_20261212 import summary_fields  # noqa: E402


def fields():
    return dict.fromkeys(("issn","venue","first_page","article_number","volume","year","ordered_byline"),"differ")


def test_coordinates_require_all_selected_anchors():
    f={**fields(),"issn":"agree","volume":"agree","year":"agree","first_page":"agree"}
    assert match_basis(f,{"title":"One title","vernacular_title":""},{"title":["Unrelated"]},
                       "rejected_search_hit")=="candidate_matching_serial_year_volume_start"
    assert match_basis({**f,"year":"differ"},{"title":"One title","vernacular_title":""},
                       {"title":["Unrelated"]},"rejected_search_hit") is None


def test_similar_title_is_only_a_candidate():
    f={**fields(),"ordered_byline":"agree"}
    n={"title":"A descriptive bibliography of the western library collection",
       "vernacular_title":""}
    w={"title":["A descriptive bibliography of the eastern library collection"]}
    assert match_basis(f,n,w,"rejected_search_hit")=="candidate_similar_title"
    assert match_basis(fields(),{"title":"Collection A","vernacular_title":""},
                       {"original-title":["Other index"]},"rejected_search_hit") is None


def test_summary_uses_ordered_names_and_does_not_guess_a_collective_initial():
    s={"title":"Control","vernaculartitle":"", "authors":[{"authtype":"Author","name":"De Last AB"},
       {"authtype":"CollectiveName","name":"Work Group"}],"fulljournalname":"Sample","issn":"",
       "volume":"3","issue":"2","pubdate":"Spring 1982","pages":"223-27"}
    f=summary_fields(s)
    assert f["authors"]==[{"LastName":"De Last","Initials":"AB"},{"CollectiveName":"Work Group"}]
    assert f["pagination"]=={"StartPage":"223","EndPage":"227"} and f["date"]=={"Year":"1982"}

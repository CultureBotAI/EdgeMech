"""Synthetic checks for explicit DOI coordinates and same-item vernacular metadata."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from resolve_registry_publication_roles_20261211 import (  # noqa: E402
    literal_coordinates,
    main,
    resolve,
)


def test_separate_labeled_coordinates_match_but_suffix_alone_is_insufficient():
    med = {"volume":"29","issue":"5 Suppl","pages":"1811-15"}
    suffix = "/29/5(sup)/2019/99/1811-1815"
    assert literal_coordinates("10.36721/pjps" + suffix, med)
    assert not literal_coordinates("10.9999/pjps" + suffix, med)
    assert not literal_coordinates("10.36721/demo" + suffix, med)
    assert not literal_coordinates("10.36721/pjps/29/5/2019/99/1811-1815", med)
    assert not literal_coordinates("10.36721/pjps/1811-1815", med)


@pytest.mark.parametrize("flag", ["--exceptions", "--exception-sha"])
def test_exception_file_and_digest_are_required_together(monkeypatch, tmp_path, capsys, flag):
    missing_path = str(tmp_path / "missing")
    monkeypatch.setattr(sys, "argv", [
        "resolve", "full", "--strict-dir", missing_path, "--archive", missing_path,
        "--out", str(tmp_path), flag, "unused",
    ])
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2
    assert "must be supplied together" in capsys.readouterr().err
    assert not (tmp_path / "full.json").exists()


def test_matching_vernacular_title_preserves_disjoint_issns():
    med = {"title":"English title","pages":"10-11","volume":"1","issue":"1"}
    evidence = {"registered_titles":["Titel."],"pubmed_fields":med,"article_number":None,"relations":{},
                "registry_type":"journal-article","fields":{"title":"differ","issn":"differ","year":"agree"}}
    row = {"openalex_doi":"10.9999/demo","pmid":"7","registry_evidence":evidence,
           "disposition":"unresolved_bibliographic_discrepancy"}
    revised = resolve(row, {**med,"uid":"7","vernaculartitle":"Titel"}, "a"*64)
    assert revised["vernacular_title"] == "agree"
    assert revised["disposition"] == "unresolved_bibliographic_discrepancy"

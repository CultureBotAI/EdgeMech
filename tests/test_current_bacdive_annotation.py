"""Separate a frozen numeric cross-reference, current item label and record bibliography."""

import importlib
from pathlib import Path

import pytest
from lxml import html


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("compare_current_bacdive_annotation_20261210")


def source(reader):
    html_text = f"""<h3>Cell morphology</h3><table>
    <thead><tr><th>@ref</th><th>Gram stain</th><th>Motility</th></tr></thead>
    <tbody><tr><td><a href="/strain/12#ref7">7</a></td><td>negative</td><td><i alt="No"></i></td></tr></tbody>
    </table><table><tr><td><a id="ref7"></a></td><td><a href="https://doi.org/{reader.COMPILER}">source</a>
    <b>originally annotated from <a href="/strain/12#ref8">#8</a></b></td></tr>
    <tr><td><a id="ref8"></a></td><td><a href="https://doi.org/10.1000/article">article</a>
    <a href="https://pubmed.ncbi.nlm.nih.gov/34/">PubMed</a></td></tr></table>"""
    raw = {
        "General": {"BacDive-ID": 12},
        "local": {"@ref": 7, "motility": "no"},
        "Reference": [{"@id": 7, "doi/url": reader.COMPILER, "ID_cross_reference": 8}],
        "bib": "10.1000/article",
    }
    original = dict(
        ordinal=1,
        occurrence_id="a",
        row_sha256="s",
        family="motility",
        raw_record_index=4,
        article_doi="10.1000/article",
        dataset_row=3,
        field_pointers=["/4/local/motility"],
        bibliography_pointers=["/4/bib"],
    )
    return raw, original, html_text


def result(reader, raw, src, markup):
    return reader.compare(src, raw, html.fromstring(markup))["field_comparisons"][0]


def test_exact_positive_and_missing_historical_target(reader):
    raw, src, markup = source(reader)
    out = result(reader, raw, src, markup)
    assert out["cross_version_named_source_chain"]
    assert out["current_field_values"] == ["No"]
    assert out["current_source_items"] == [
        dict(reference_id="8", archived_target_entries=[], dois=["10.1000/article"], pmids=["34"])
    ]
    assert out["archived_cross_reference_ids"] == ["8"]


@pytest.mark.parametrize(
    "old,new",
    [
        ("originally annotated from", "cited alongside"),
        ("/strain/12#ref8", "/strain/13#ref8"),
        ('href="/strain/12#ref7"', 'href="/strain/13#ref7"'),
        ('alt="No"', 'alt="Yes"'),
        ("10.1000/article", "10.1000/other"),
    ],
)
def test_related_citation_does_not_make_an_explicit_chain(reader, old, new):
    raw, src, markup = source(reader)
    assert not result(reader, raw, src, markup.replace(old, new))[
        "cross_version_named_source_chain"
    ]


def test_wrong_or_missing_raw_crossref_preserves_current_result(reader):
    raw, src, markup = source(reader)
    raw["Reference"][0]["ID_cross_reference"] = 9
    out = result(reader, raw, src, markup)
    assert (
        out["current_named_source_matches_dataset"] and not out["cross_version_named_source_chain"]
    )
    del raw["Reference"][0]["ID_cross_reference"]
    assert not result(reader, raw, src, markup)["cross_version_named_source_chain"]
    raw["Reference"][0]["doi/url"] += "0"
    with pytest.raises(ValueError, match="Archived compiler"):
        result(reader, raw, src, markup)


def test_duplicate_reference_anchor_is_ambiguous(reader):
    raw, src, markup = source(reader)
    with pytest.raises(ValueError, match="unique current reference"):
        result(reader, raw, src, markup + '<table><tr><td><a id="ref8"></a></td></tr></table>')

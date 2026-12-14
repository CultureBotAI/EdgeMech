"""Exercise HTML work identifiers, rendering boundaries and catalogue URL ambiguity."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compare_resident_html_to_native_pmids import decode_html, inspect_html  # noqa: E402


def test_separate_html_links_and_rendered_citations():
    raw = b"""<html><head><base href="https://pubmed.ncbi.nlm.nih.gov/"></head><body>
        <cite>Someone, 1999. A pot of <i>green tea</i>.</cite>
        <a href="/321/">PubMed</a> <a href="https://doi.org/10.1234/foreign">another work</a>
        <a href="https://scholar.google.com/scholar_lookup?pmid=321&amp;doi=10.1234/OWN">Scholar</a>
        <p>A different existing title</p><cite>partial shared phrase</cite></body></html>"""
    indexes = {
        "pmid": {"321": {"321"}},
        "pmcid": {},
        "coordinates": {},
        "title": {"a pot of green tea": {"321"}, "a different existing title": {"99"}},
    }
    report = inspect_html(raw, indexes, "321", {"https://example.org/article"})
    assert report["counts"]["cite_elements"] == 2
    assert [c["dois"] for c in report["positive_control"]] == [[], ["10.1234/own"]]
    assert [m["source"] for m in report["matches"]] == ["hyperlink", "hyperlink", "cite_text"]
    assert {m["target"] for m in report["matches"]} == {"321"}


def test_relative_url_with_conflicting_bases_and_unterminated_cite():
    raw = b'<a href="123/">candidate</a><cite>Something that never closes'
    indexes = {"pmid": {"123": {"123"}}, "pmcid": {}, "coordinates": {}, "title": {}}
    report = inspect_html(
        raw, indexes, None, {"https://pubmed.ncbi.nlm.nih.gov/", "https://example.com/"}
    )
    assert not report["matches"]
    assert report["counts"]["ambiguous_relative_links"] == 1
    assert report["counts"]["unclosed_cite_elements"] == 1


def test_page_fragments_and_view_queries_do_not_identify_a_cited_work():
    raw = b"""<a href="#ref3">reference</a><a href="?report=xml">XML</a>
              <a href="https://pubmed.ncbi.nlm.nih.gov/321/#details">details</a>
              <a href="/123/#details">different article</a>"""
    indexes = {
        "pmid": {"321": {"321"}, "123": {"123"}},
        "pmcid": {},
        "coordinates": {},
        "title": {},
    }
    report = inspect_html(raw, indexes, "321", {"https://pubmed.ncbi.nlm.nih.gov/321/"})
    assert not report["positive_control"]
    assert report["counts"]["page_navigation_links"] == 3
    assert [row["target"] for row in report["matches"]] == ["123"]


def test_inert_or_hidden_citation_text_cannot_supply_a_title():
    raw = b"""<cite><span hidden><span>A hidden work title</span><br></span>
        <template>A hidden work title</template><script>A hidden work title</script>
        <style>A hidden work title</style>A visible work title</cite>
        <div hidden><cite>A hidden work title</cite></div>"""
    indexes = {
        "pmid": {},
        "pmcid": {},
        "coordinates": {},
        "title": {"a hidden work title": {"123"}, "a visible work title": {"321"}},
    }
    report = inspect_html(raw, indexes, None, set())
    assert report["counts"]["cite_elements"] == 1
    assert [row["target"] for row in report["matches"]] == ["321"]


def test_canonical_charset_applies_before_in_document_declaration():
    markup = '<meta charset="utf-8"><cite>Une révision du nom</cite>'
    raw = markup.encode("cp1252")
    types = {"text/html", "text/html; charset=windows-1252"}
    indexes = {"pmid": {}, "pmcid": {}, "coordinates": {}, "title": {"une révision du nom": {"12"}}}
    assert inspect_html(raw, indexes, None, set(), types)["matches"][0]["target"] == "12"
    assert decode_html(markup.encode("utf-16"), types) == markup
    with pytest.raises(ValueError, match="different HTML text"):
        decode_html(raw, types | {"text/html; charset=cp1251"})

"""Verify source-coordinate URL grouping without resolving or exporting resource IDs."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from group_noid_citation_urls_20261211 import path_class, url_parts  # noqa: E402


def test_path_keeps_catalogue_and_article_routes_but_suppresses_resource_ids():
    assert path_class("/pmc/articles/PMC123/") == "/pmc/articles/{pmcid}"
    assert path_class("/content/3/11/22.short") == "/content/{number}/{number}/{segment}"
    assert path_class("/catalogue/strain/abc123.html") == "/catalogue/strain/{file}.html"


def test_hostname_is_the_actual_authority_not_the_path_or_query():
    host, path, query, fragment = url_parts("https://example.org/pmc/articles/PMC1?q=NCBI#s")
    assert (host, query, fragment) == ("example.org", True, True)
    assert path_class(path) == "/pmc/articles/{pmcid}"
    with pytest.raises(ValueError, match="authority"):
        url_parts("https://user@ncbi.nlm.nih.gov/pmc/articles/PMC1")

"""Exercise the title and same-item identity checks for the five registered articles."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
from compare_five_registered_bibliographies_20261210 import (  # noqa: E402
    matching_article,
    strain_comparison,
)


def test_duplicate_indexed_title_does_not_identify_the_original_article():
    source = {"crossref": [{"title": "Taxon study", "doi": "current", "resource_type": "journal-article"}],
              "epmc_med": []}
    entries = [{"title": "Taxon study.", "pmid": "1"}, {"title": "Taxon study", "pmid": "2"}]
    with pytest.raises(ValueError, match="unique corresponding MED"):
        matching_article("current", source, entries)


def test_identifiers_on_different_bibliography_items_do_not_match():
    raw = {"External links": {"literature": [{"DOI": "old", "Pubmed-ID": "2", "title": "Example"},
                                             {"DOI": "wrong", "Pubmed-ID": "1", "title": "Example"}]}}
    with pytest.raises(ValueError, match="same strain bibliography item"):
        strain_comparison(1, raw, {"doi": "old", "pmid": "1", "title": "Example."})

"""Count actual category membership and identifier multiplicity in the LPSN exposure."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from count_lpsn_publication_matches_20261210 import (  # noqa: E402
    PUBLICATION,
    TAXON,
    doi_key,
    matched,
    population,
    scheme,
)


def test_category_profiles_bound_both_endpoints():
    cats = {"tax": "biolink:NamedThing|" + TAXON, "obj": PUBLICATION, "wrong": "biolink:ChemicalEntity"}
    assert matched("tax", "obj", cats)
    for s, o in [("obj", "tax"), ("wrong", "obj"), ("tax", "wrong"), ("missing", "obj")]:
        assert not matched(s, o, cats)


def test_duplicate_pairs_and_doi_pmid_are_counted_at_their_own_level():
    cats = {"t": TAXON, "u": TAXON, "DOI:10.1234/ABC": PUBLICATION, "PMID:1": PUBLICATION}
    rows = [(1, "t", "DOI:10.1234/ABC", "r"), (2, "t", "DOI:10.1234/ABC", "r"),
            (3, "u", "DOI:10.1234/ABC", "r"), (4, "t", "PMID:1", "r")]
    got = population(rows, cats, {"10.1234/abc"})
    assert (got["occurrences"], got["distinct_taxon_ids"], got["distinct_publication_ids"]) == (4, 2, 2)
    assert (got["distinct_taxon_publication_pairs"], got["duplicate_pair_occurrences"]) == (3, 1)
    assert (got["doi_ids_also_in_bacdive"], got["occurrences_with_doi_also_in_bacdive"]) == (1, 3)
    assert got["distinct_taxa_by_identifier"] == {"doi": 2, "pmid": 1}


@pytest.mark.parametrize("curie,expected", [("doi:", None), ("notdoi:x", None), ("pMiD:123", "pmid")])
def test_identifier_boundary(curie, expected):
    assert scheme(curie) == expected
    assert doi_key("doi:10.1234/XÉ;") == "10.1234/xÉ;"

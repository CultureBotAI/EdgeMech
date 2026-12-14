"""Check published-DOI, type-identity and unresolved-article roles."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from check_incremental_figshare_publications import (  # noqa: E402
    adjudicate,
    compare,
    source_relationship,
)


def example(cell="10.5555/c", page="12"):
    row = {"Genus name": "Test", "species name": "example", "strain name": "F1",
           "culture collection codes": "DSM=11|JCM22T", "article doi": cell,
           "IJSEM year": "2000", "article first page": page}
    obj = {"id": "3", "name": "Test example", "doi": ["10.5555/c"], "types": ["F1", "DSM 11", "JCM 22"],
           "citation": "Species description. Journal 2000; 20:12-19.", "pmid": "100", "category": "species"}
    return row, obj


def test_raw_string_and_coordinate_supplement():
    row, obj = example(" DOI: 10.5555/C ", "19")
    outcome = compare(row, {"test example": [obj]}, {"10.5555/c": [obj]}, {"3": obj}, {}, [])
    assert outcome["result"] == "same_doi_types_with_discrepant_metadata"
    assert outcome["raw_cell"] == " DOI: 10.5555/C "
    assert outcome["witnesses"][0]["first_page_matches"] is False


def test_external_alias_or_independently_identified_second_key():
    row, obj = example("10.5555/old")
    old = dict(obj, name="Another species", types=["G8"], doi=["10.5555/old"], id="4", pmid="200")
    args = row, {"test example": [obj]}, {"10.5555/old": [old]}, {"3": obj, "4": old}
    assert compare(*args, {"10.5555/old": "10.5555/c"}, [])["result"] == "verified_publisher_equivalence"
    assert compare(*args, {}, [])["result"] == "distinct_archived_publication_keys"
    row["article first page"] = "99"
    assert compare(*args, {}, [])["result"] == "insufficient_type_publication_evidence"


@pytest.mark.parametrize(("raw", "kind"), [
    ("DOI 10.5555/c data", "same_doi_token_in_decorated_cell"),
    ("DOI", "no_article_identifier_in_cell"),
    ("garbled", "unparsed_spelling_without_exact_doi_token"),
    ("DOI 10.5555/c2 data", "unparsed_spelling_without_exact_doi_token"),
])
def test_annotated_and_unparsed_source_cells(raw, kind):
    assert source_relationship({"reported_doi": "", "raw_cell": raw, "result": ""}, "10.5555/c", []) == kind


def test_distinct_article_needs_evidence_for_both_papers_and_the_individual_row():
    raw, obj = example("10.5555/r", "23")
    row = compare(raw, {"test example": [obj]}, {}, {"3": obj}, {}, [])
    witness = {"authority_id": "3", "type_pmid": "100", "reported_pmid": "111",
               "publication_role": "later_taxonomic_study_of_same_taxon"}
    med = {key: [{"pmid": pmid, "title": title, "pages": pages, "year": "2000"}]
           for key, pmid, title, pages in [("10.5555/r", "111", "Test example emended", "23-26"),
                                           ("10.5555/c", "100", "Test example sp. nov.", "12-19")]}
    assert adjudicate(1, row, witness, {"3": obj}, med)["relationship"] == witness["publication_role"]
    med["10.5555/r"][0]["title"] = "Unrelated species"
    with pytest.raises(ValueError, match="taxon title"):
        adjudicate(1, row, witness, {"3": obj}, med)
    row["collection"] = "DSM 21"
    with pytest.raises(ValueError, match="collection identifiers"):
        adjudicate(1, row, witness, {"3": obj}, med)

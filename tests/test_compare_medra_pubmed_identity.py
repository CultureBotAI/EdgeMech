"""Check author-order, version and coordinate evidence in a retained CSL registration."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from compare_medra_pubmed_identity_20261211 import (  # noqa: E402
    compare_row,
    comparison,
    decide,
    digest,
)


def example(**changes):
    native = {"uid": "391", "title": "Example", "vernaculartitle": "", "source": "J Example",
              "fulljournalname": "Journal of Example", "pubdate": "2010 Spring", "volume": "4",
              "issue": "1", "pages": "177-81", "issn": "1234-1234", "essn": "",
              "authors": [{"name": "Smith AB"}, {"name": "Meyer J"}]}
    csl = {"type": "article-journal", "DOI": "10.1234/example", "title": "Example.", "container-title": "Journal of Example",
           "ISSN": ["1234-1234"], "issued": {"date-parts": [[2010]]}, "volume": "4", "issue": "1",
           "page": "177–181", "author": [{"family": "Smith", "given": "Anna Beth"},
                                         {"family": "Meyer", "given": "Jane"}]}
    csl.update(changes)
    return comparison(native, csl)


def test_positive_keeps_order_and_expands_abbreviated_end_page():
    evidence = example()
    assert decide(evidence)[0] == "primary_article_verified"
    assert evidence["ordered_byline"]["matching_positions"] == [1, 2]
    assert evidence["fields"]["last_page"] == "agree"


def test_permuted_authors_and_different_date_are_retained():
    authors = [{"family": "Meyer", "given": "J"}, {"family": "Smith", "given": "A B"}]
    assert decide(example(author=authors, issued={"date-parts": [[2011]]})) == (
        "unresolved", ["same_names_different_order", "year_differ"])


def test_differing_issns_cannot_use_equal_venue_and_explicit_version_retains_its_role():
    assert decide(example(ISSN=["7777-7777"])) == ("unresolved", ["venue_or_serial_unconfirmed"])
    assert decide(example(relation={"is-version-of": [{"id-type": "pmid", "id": "391"}]}))[0] == "alternate_version_or_deposit"
    assert decide(example(version="2"))[0] == "unresolved"


@pytest.mark.parametrize("entries", [[{}], "is-version-of", [{"id": "10.1234/example"}],
                                     [{"id-type": "unknown", "id": "391"}]])
def test_unbound_and_self_referential_relationships_remain_unresolved(entries):
    evidence = example(relation={"is-version-of": entries})
    assert evidence["registered_targets_to_original"] == []
    assert decide(evidence)[0] == "unresolved"


def test_distinct_registry_doi_target_does_not_establish_the_pubmed_identity():
    evidence = example(relation={"is-translation-of": [{"id-type": "doi", "id": "10.1234/prior"}]})
    assert evidence["registered_targets_to_original"] == [
        {"direction": "is-translation-of", "kind": "doi", "id": "10.1234/prior", "same_pubmed_uid": None}]
    assert decide(evidence)[0] == "unresolved"


def test_negative_source_label_must_agree_with_actual_successful_response():
    raw = b'{"DOI":"10.1234/example","type":"article-journal","title":"Example"}'
    ncbi = {"pmid": "9", "openalex_doi": "10.1234/example", "pubmed_response_sha256": "ab",
            "pubmed_response_pointer": "/result/9"}
    row = {"number": 0, "requested_doi": ncbi["openalex_doi"], "openalex_linked_pmid": "9",
           "source_member": "responses/0.json", "sha256": digest(raw), "http_code": 200,
           "state": "incomplete_registration_metadata", "source_fields": {}}
    with pytest.raises(ValueError, match="state disagrees"):
        compare_row(row, raw, ncbi)


def test_numeric_labels_preserve_native_spelling_and_prevent_an_issue_mismatch():
    evidence = example(volume="Volume 4", issue="Number 1")
    assert evidence["fields"]["volume"] == evidence["fields"]["issue"] == "differ"
    assert evidence["substantive_fields"]["volume"] == evidence["substantive_fields"]["issue"] == "agree"
    assert decide(evidence)[0] == "primary_article_verified"
    assert decide(example(issue="Number 2"))[0] == "unresolved"

"""Check immediate deposit source identity independently of sibling paper roles."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import deposit_field_citation_evidence_20261211 as evidence  # noqa: E402


def field_example():
    ident = (90, "original", "sha")
    selected = [
        [[4, "General", "BacDive-ID"], 17],
        [[4, "External links", "@ref"], 2],
        [[4, "External links", "culture collection no."], "ABC 10, PT 12"],
        [[4, "Reference", 0, "@id"], 2],
        [
            [4, "Reference", 0, "doi/url"],
            "https://www.dsmz.de/collection/catalogue/details/culture/DSM-10",
        ],
        [[4, "Reference", 1, "@id"], 3],
        [[4, "Reference", 1, "doi/url"], "10.1234/article"],
    ]
    field = "/4/External links/culture collection no."
    mapping = {
        "ordinal": 90,
        "occurrence_id": "original",
        "row_sha256": "sha",
        "bacdive_id": 17,
        "record_identity": "unique_record",
        "field_status": "unique_reference_items",
        "predicate": "biolink:close_match",
        "transform": "deposit",
        "field_pointers": [field],
        "field_to_reference_item_and_doi": [[field, "/4/Reference/0", None]],
        "direct_dois": [],
    }
    release = {
        "predicate": "biolink:close_match",
        "relation": "skos:closeMatch",
        "subject": "kgmicrobe.strain:bacdive_17",
        "publications": "https://bacdive.dsmz.de/strain/17",
        "object": "kgmicrobe.strain:PT-12",
    }
    return mapping, selected, {"bacdive_id": 17}, {"record_pointer": "/4"}, release, ident


def test_immediate_catalogue_has_no_doi():
    roles, _ = evidence.deposit_roles(*field_example())
    assert roles["immediate_reference_id"] == 2
    assert roles["direct_article_dois"] == []


@pytest.mark.parametrize(
    "mutation",
    ["reference_id_type", "sibling", "unlisted_deposit", "different_reference", "doi_owner"],
)
def test_source_mismatches(mutation):
    mapping, selected, strain, record, release, ident = field_example()
    if mutation == "reference_id_type":
        selected[1][1] = 2.0
    elif mutation == "sibling":
        mapping["field_to_reference_item_and_doi"][0][1] = "/4/Reference/1"
    elif mutation == "unlisted_deposit":
        release["object"] = "kgmicrobe.strain:PT-2"
    elif mutation == "different_reference":
        selected[1][1] = 3
    else:
        selected[4][1] = "10.1234/article"
    with pytest.raises(ValueError):
        evidence.deposit_roles(mapping, selected, strain, record, release, ident)


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        {},
        {"characters": 1, "utf8_bytes": 1, "sha256": "unbound"},
        {"characters": True, "utf8_bytes": 1, "sha256": "a" * 64},
        {"characters": 1, "utf8_bytes": 1.0, "sha256": "a" * 64},
    ],
)
def test_jointly_invalid_measurements_are_not_concordant(invalid):
    assert not evidence.same_normalized_measurement(invalid, invalid)


def test_valid_normalized_digests_and_counts_must_agree():
    first = {"characters": 8, "utf8_bytes": 9, "sha256": "a" * 64}
    assert evidence.same_normalized_measurement(first, dict(first))
    assert not evidence.same_normalized_measurement(first, {**first, "sha256": "b" * 64})

"""Synthetic checks for identity, sign and DOI ownership in the compilation evidence queue."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from trace_compilation_gram_dois_20261210 import (  # noqa: E402
    COMPILATION,
    CompactCompilation,
    compilation_signs,
    trace,
)


def example(gram="positive", codes="DSM100T|KCTC200T"):
    dataset = {
        "Genus name": "Example",
        "species name": "ficta",
        "strain name": "A-1T",
        "culture collection codes": codes,
        "gram status": gram,
        "article doi": "10.1234/fixture",
    }
    source = {
        "raw_identity": [
            {"owner_pointer": "/4/name", "species": "Example ficta", "strain_designation": "A-1"}
        ],
        "raw_collection_fields": [{"pointer": "/4/banks", "literal": "DSM 100, KCTC 200"}],
        "raw_record_indices": [4],
        "type_status": [{"pointer": "/4/type", "value": "yes"}],
    }
    comp = {"role": "reference_doi", "normalized_doi": COMPILATION}
    bib = {"role": "bibliography_doi", "normalized_doi": "10.1234/fixture"}
    field = {
        "field_pointer": "/4/test/gram",
        "raw_value": "positive",
        "raw_references": 7,
        "reference_field": "/4/test/@ref",
        "bindings": [
            {
                "resolution": "unique",
                "raw_id": 7,
                "items": [{"pointer": "/4/Reference/0", "doi_mentions": [comp]}],
            }
        ],
    }
    pair = {
        "raw_index": 4,
        "bacdive_id": 888,
        "originals": {"positive": [{"ordinal": 11}], "negative": [{"ordinal": 12}]},
        "observations": {"positive": [field], "negative": []},
        "other_gram_values": [],
        "record_doi_mentions": [comp, bib],
    }
    return dataset, source, pair


def assess(rows, source, pair, owners=None):
    table = CompactCompilation(enumerate(rows, 1))
    default = {("DSM", "100"): {4}, ("KCTC", "200"): {4}}
    (result,) = trace(
        pair, source, table, default if owners is None else owners, {("A-", "1", ""): {4}}
    )
    return result


def test_signed_source_and_original_paper_remain_distinct():
    data, source, pair = example()
    row = assess([data], source, pair)
    assert row["dataset_gram_comparison"] == "matches_compilation_owned_sign"
    assert row["same_sign_article_lead"] == "10.1234/fixture"
    assert [m["role"] for m in row["independent_raw_roles_for_article"]] == ["bibliography_doi"]
    assert row["compilation_links"][0]["mentions"][0]["normalized_doi"] == COMPILATION
    assert row["comparator_originals"] == [{"ordinal": 12}]
    pair["observations"]["positive"][0]["bindings"][0]["resolution"] = "ambiguous"
    assert not list(compilation_signs(pair))


def test_comparator_or_unreported_gram_retains_identity_without_same_sign_lead():
    for value, expected in [
        ("negative", "matches_comparator_sign"),
        ("variable", "missing_or_other_dataset_gram_value"),
    ]:
        data, source, pair = example(gram=value)
        row = assess([data], source, pair)
        assert row["identity_linked_article_doi"] == "10.1234/fixture"
        assert row["dataset_gram_comparison"] == expected
        assert row["same_sign_article_lead"] is None


def test_competing_identity_wrong_taxon_and_colliding_deposit_are_held():
    data, source, pair = example()
    duplicate = assess([data, data], source, pair)
    assert duplicate["identity_status"] == "competing_compilation_rows"
    assert len(duplicate["candidates"]) == 2 and duplicate["identity_linked_article_doi"] is None
    assert (
        assess([dict(data, **{"species name": "altera"})], source, pair)["identity_status"]
        == "taxon_name_unmatched"
    )
    assert (
        assess([data], source, pair, {("DSM", "100"): {4, 9}})["identity_status"]
        == "raw_deposit_owner_collision"
    )


def test_literal_match_cannot_hide_compact_deposit_or_owner_conflict():
    data, source, pair = example(codes="DSM=100|KCTC999")
    data["strain name"] = "A-1"
    assert assess([data], source, pair)["identity_status"] == "conflicting_collection_accessions"
    data["culture collection codes"] = "DSM=100|KCTC=200"
    assert assess([data], source, pair)["identity_status"] == "literal_identity"
    assert (
        assess([data], source, pair, {("DSM", "100"): {4, 5}})["identity_status"]
        == "raw_deposit_owner_collision"
    )

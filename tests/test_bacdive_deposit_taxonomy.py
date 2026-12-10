"""Keep literal numeric assignments, species references, shared deposits and bibliography independent."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import trace_bacdive_deposit_taxonomy_20261210 as audit  # noqa: E402
import trace_deposit_taxonomy_fallback_fields_20261210 as fallback  # noqa: E402


def test_native_numeric_selector_checks_levels_but_keeps_singleton_representation():
    assert (
        audit.num_selected({"NCBI tax id": {"NCBI tax id": 11, "Matching level": "subspecies"}}, 2)
        == "/2/General/NCBI tax id"
    )
    items = [
        {"NCBI tax id": 1, "Matching level": "species"},
        {"NCBI tax id": 2, "Matching level": "strain"},
        {"NCBI tax id": 3, "Matching level": "strain"},
    ]
    assert audit.num_selected({"NCBI tax id": items}, 2).endswith("/1")
    assert (
        audit.num_selected({"NCBI tax id": [{"NCBI tax id": 7, "Matching level": "subspecies"}]}, 2)
        is None
    )


def test_owner_reference_accepts_only_its_own_authenticated_reference():
    raw = {"@ref": 10}
    old = {
        "links": [
            {
                "pointer": "/r/@ref",
                "reference_id": "10",
                "resolution": "unique",
                "entries": [{"pointer": "/r/ref", "pmids": [], "doi_indices": [0]}],
            }
        ]
    }
    inventory = [{"pointer": "/r/ref/doi", "doi": "article"}]
    links = audit.compact_links(raw, old, inventory)
    assert audit.ids([{"links": links}]) == (["article"], [], [])
    assert audit.ids([{"links": links}, {"links": links}]) == ([], [], [])
    with pytest.raises(ValueError, match="reference differs"):
        audit.compact_links({"@ref": 11}, old, inventory)


def test_rank_fallback_keeps_each_matching_field_and_verifies_its_reference_owner():
    group = "Name and taxonomic classification"
    raw = {group: {"family": "shared label", "order": "shared label", "@ref": 19}}
    info = {"classification": [{"owner": f"/7/{group}", "links": [{"id": "19"}]}]}
    matches = fallback.rank_matches(raw, info, 7, "shared label")
    assert [m["pointer"] for m in matches] == [f"/7/{group}/family", f"/7/{group}/order"]
    assert audit.ids(matches) == ([], [], [])
    raw[group]["@ref"] = 20
    with pytest.raises(ValueError, match="Classification reference"):
        fallback.rank_matches(raw, info, 7, "shared label")


def test_shared_collection_fields_keep_owner_specific_dois_without_strict_attribution():
    row = {
        "subject": "kgmicrobe.strain:TEST",
        "target": "NCBITaxon:42",
        "predicate": "biolink:subclass_of",
        "relation": "rdfs:subClassOf",
        "source": "infores:bacdive",
        "producer": [{"ordinal": 5}],
        "node_witnesses": [{"name": "name", "category": "biolink:OrganismTaxon"}],
    }
    links = [
        {
            "resolution": "unique",
            "candidates": [
                {"dois": [["p", "paper"], ["r", audit.REGISTRY]], "pmids": [{"pmid": "33"}]}
            ],
        }
    ]
    record = {
        "prior_raw_projection": True,
        "numeric": [{"id": 42, "owner": "n", "links": []}],
        "selected_numeric_owner": "n",
        "classification": [{"owner": "s", "species": "name", "links": links}],
        "record_doi_roles": {"bibliography_doi": ["other"]},
    }
    own = {"index": 1, "bacdive_id": 1, "matches": [["p", "TEST"]], "literal_token_matches": 1}
    previous = {
        (1, "42"): [{"ordinal": 4, "name_doi": ["paper"], "name_pmid": ["33"], "numeric_doi": []}]
    }
    single = audit.bind(row, {row["subject"]: [own]}, {1: record}, {}, previous)
    assert single["strict_name_doi"] == ["paper"] and single["strict_name_registry_doi"] == [
        audit.REGISTRY
    ]
    assert not single["strict_numeric_doi"]
    assert (
        audit.summarize([single], {1: record})["originals"][
            "same_name_doi_on_prior_direct_original"
        ]
        == 1
    )
    multi = audit.bind(
        row,
        {row["subject"]: [own, own | {"index": 2, "bacdive_id": 2}]},
        {1: record, 2: record},
        {},
        previous,
    )
    assert not multi["strict_name_doi"] and all(
        o["name_ids"][0] == ["paper"] for o in multi["owners"]
    )

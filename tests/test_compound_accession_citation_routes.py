"""Adversarial identity and namespace cases for the compound extension, 2026-12-09."""

import importlib
from copy import deepcopy
from pathlib import Path

import pytest


@pytest.fixture
def routes(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("compound_accession_citation_routes_20261209")


def spec(literal):
    return {
        "disposition": "one_raw_record_one_literal",
        "raw_records": [{"bacdive_id": 47, "index": 4, "tokens": [{"literal": literal}]}],
    }


@pytest.mark.parametrize(
    "literal",
    [
        "IFO-3283-01",
        "IFO 3283 01",
        "IFO 3283-01 derivative",
        "IFO 3283-01/42C",
        "IFO 03283-01",
        "ifo 3283-01",
        "IFO 3283-A1",
        "IFO 3283–01",
        "IFO 3283-01-2",
    ],
)
def test_unsupported_literal_is_never_promoted(routes, literal):
    token = "kgmicrobe.strain:" + literal.replace(" ", "-")
    assert routes.namespace_match(token, spec(literal), {"IFO"}) == (None, "outside_compound_form")


def test_collection_designation_keeps_padding_and_namespace(routes):
    token = "kgmicrobe.strain:IFO-3283-01"
    choice, hold = routes.namespace_match(token, spec("IFO 3283-01"), {"IFO"})
    assert hold is None
    assert choice[:2] == ("IFO 3283-01", "IFO")
    assert routes.namespace_match(token, spec("IFO 3283-1"), {"IFO"}) == (
        None,
        "outside_compound_form",
    )
    assert routes.namespace_match(token, spec("IFO 3283-01"), {"OTHER"}) == (
        None,
        "unqualified_collection_prefix",
    )


def test_different_literal_and_records_stay_held(routes):
    for disposition in (
        "multiple_raw_records",
        "multiple_literal_spellings_in_one_record",
        "no_raw_collection_match",
    ):
        assert routes.namespace_match(
            "kgmicrobe.strain:IFO-7-00", {"disposition": disposition}, {"IFO"}
        ) == (None, disposition)


def test_unique_graph_authority_is_required(routes):
    node = [{"name": "IFO 3283-01", "category": "biolink:OrganismTaxon"}]
    match = {
        "bacdive_curie": "kgmicrobe.strain:bacdive_47",
        "designation_role": "object",
        "relation": "skos:closeMatch",
        "source": "infores:bacdive",
    }
    facts = {"producer_nodes": node, "release_nodes": node, "producer_close_matches": [match]}
    assert routes.graph_disposition(facts, "IFO 3283-01", 47) is None
    for key, value in (
        ("producer_nodes", []),
        ("release_nodes", node + node),
        ("producer_close_matches", []),
        (
            "producer_close_matches",
            [match, dict(match, bacdive_curie="kgmicrobe.strain:bacdive_48")],
        ),
        ("producer_close_matches", [dict(match, source="infores:other")]),
    ):
        changed = deepcopy(facts)
        changed[key] = value
        assert routes.graph_disposition(changed, "IFO 3283-01", 47).startswith("held_")


def test_registry_rejects_ambiguous_coll_codes_and_non_culture_codes(routes):
    registry = importlib.import_module("project_biocollections_namespaces_20261209")
    sep = "\t|\t"
    hdr = sep.join(
        [
            "coll_id",
            "inst_id",
            "coll_name",
            "coll_code",
            "coll_size",
            "collection_type",
            "url_rule",
            "url",
            "qualifier_type",
            "comments",
        ]
    )

    def entry(num, code, kind="culture collection", qual="culture-collection"):
        return sep.join([str(num), "10", "Example", code, "0", kind, "", "", "" + qual, ""])

    data = "\n".join(
        [
            hdr,
            entry(1, "IFO"),
            entry(2, "DUP"),
            entry(3, "DUP"),
            entry(4, "MUS", "museum"),
            entry(5, "LAB", qual="specimen-voucher"),
            entry(6, "A B"),
        ]
    ).encode()
    prefixes = registry.projection(data)["prefixes"]
    assert set(prefixes) == {"IFO"}
    assert prefixes["IFO"]["coll_id"] == 1

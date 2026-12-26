"""Test frozen catalog access, independent taxonomy roles and withheld ambiguous matches for #387."""

import hashlib
import importlib
import sqlite3
from pathlib import Path

import pytest


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    return (
        importlib.import_module("pilot_bacdive_taxonomic_classification_owner_20261209"),
        importlib.import_module("bacdive_taxonomy_owner_links_20261209"),
    )


def test_query_the_verified_bytes_even_after_replacement(tmp_path, modules):
    pilot, _ = modules
    files = [tmp_path / "observed", tmp_path / "replacement"]
    for value, path in enumerate(files):
        with sqlite3.connect(path) as db:
            db.execute("create table source(id)")
            db.execute("insert into source values (?)", (value,))
    expected = hashlib.sha256(files[0].read_bytes()).hexdigest()
    with pilot.verified_catalog(files[0], expected) as snapshot:
        files[1].replace(files[0])
        assert snapshot.execute("select id from source").fetchall() == [(0,)]
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            snapshot.execute("delete from source")
    with pytest.raises(ValueError, match="Digest"):
        with pilot.verified_catalog(files[0], expected):
            pass


def test_name_and_numeric_provenance_remain_independent(modules):
    _, m = modules
    row = dict(
        target="42",
        bacdive_id=55,
        source="infores:bacdive",
        predicate="biolink:subclass_of",
        relation="rdfs:subClassOf",
    )
    node = [{"category": "biolink:OrganismTaxon", "name": "Example taxon"}]
    refs = [
        {"resolution": "unique", "entries": [{"doi_indices": [0, 1], "pmids": [{"pmid": "123"}]}]},
        {"resolution": "ambiguous", "entries": [{"doi_indices": [2], "pmids": []}]},
    ]
    raw = {
        "numeric": [{"id": 42, "level": "species", "links": []}],
        "classification": [{"species": "Example taxon", "links": refs}],
        "record_doi_inventory": [
            {"doi": "10.1000/article"},
            {"doi": m.REGISTRY},
            {"doi": "10.1000/other"},
        ],
    }
    result = m.assess(row, [1], node, raw, [1])
    assert result["disposition"] == "exact_numeric_and_taxon_name"
    assert result["name_owner_identifiers"] == {
        "doi": ["10.1000/article"],
        "registry_doi": [m.REGISTRY],
        "pmid": ["123"],
    }
    assert not any(result["numeric_owner_identifiers"].values())
    raw["numeric"].append({"id": "42", "level": "strain", "links": []})
    assert m.assess(row, [1], node, raw, [1])["disposition"] == "numeric_ambiguous"
    assert m.assess(row, [1], node, raw, [1])["name_owner_identifiers"]["doi"] == [
        "10.1000/article"
    ]
    assert not any(m.assess(row, [1, 2], node, raw, [1])["name_owner_identifiers"].values())
    assert m.assess(row, [1], node, None, [1, 2])["disposition"] == "raw_ambiguous"
    raw["classification"].append(dict(raw["classification"][0]))
    assert not any(m.assess(row, [1], node, raw, [1])["name_owner_identifiers"].values())


def test_pmid_pointers_preserve_repeated_values_and_credit_only_marked_routes(modules):
    _, m = modules
    result = m.pmid_observations(
        {"@id": 123, "pmid": [321, 321], "doi/url": "https://example.com/12345"}, "/1/Reference"
    )
    assert result == [
        {"pmid": "321", "pointer": "/1/Reference/pmid/0"},
        {"pmid": "321", "pointer": "/1/Reference/pmid/1"},
    ]


@pytest.fixture
def verifier(modules):
    return importlib.import_module("verify_bacdive_taxonomy_cohort_20261209")


def source_fixture(modules):
    _, model = modules
    db = sqlite3.connect(":memory:")
    db.execute(
        "create table doi_occurrences (record_index,pointer,role,raw_token,start_char,end_char,normalized_doi,reference_pointer)"
    )
    raw = {
        "General": {"BacDive-ID": 8},
        "Name and taxonomic classification": {"species": "Example taxon", "@ref": "007"},
        "Reference": [
            {"@id": 7, "doi/url": "10.1000/ABC", "pubmed": 12345678},
            {"@id": 8, "pubmed": 23456789},
        ],
    }
    db.execute(
        "insert into doi_occurrences values (0,'/0/Reference/0/doi~1url','reference_doi','10.1000/ABC',0,11,'10.1000/abc','/0/Reference/0')"
    )
    return raw, model.bibliographic_source(raw, 0, db), db


@pytest.mark.parametrize(
    "mutation",
    [
        "normalized",
        "missing_inventory",
        "short_pmid",
        "missing_pmid",
        "wrong_source_key",
        "wrong_doi_indices",
        "wrong_resolution",
        "wrong_owner_pointer",
    ],
)
def test_replay_checks_complete_catalog_and_typed_reference_ids(modules, verifier, mutation):
    raw, saved, db = source_fixture(modules)
    try:
        verifier.source_replay(raw, saved, db)
        link = saved["classification"][0]["links"][0]
        entry = link["entries"][0]
        if mutation == "normalized":
            saved["record_doi_inventory"][0]["doi"] = "10.1000/substituted"
        elif mutation == "missing_inventory":
            saved["record_doi_inventory"] = []
        elif mutation == "short_pmid":
            entry["pmids"][0]["pmid"] = "12345"
        elif mutation == "missing_pmid":
            entry["pmids"] = []
        elif mutation == "wrong_source_key":
            link["reference_id"] = "8"
            entry.update(
                pointer="/0/Reference/1",
                raw_id=8,
                doi_indices=[],
                pmids=[{"pointer": "/0/Reference/1/pubmed", "pmid": "23456789"}],
            )
        elif mutation == "wrong_doi_indices":
            entry["doi_indices"] = []
        elif mutation == "wrong_resolution":
            link["resolution"] = "ambiguous"
        else:
            link["pointer"] = "/0/Reference/0/@id"
        with pytest.raises(ValueError):
            verifier.source_replay(raw, saved, db)
    finally:
        db.close()


def test_balanced_disposition_swap_is_rejected(modules, verifier):
    _, model = modules
    base = dict(
        target="42",
        bacdive_id=8,
        predicate="biolink:subclass_of",
        relation="rdfs:subClassOf",
        source="infores:bacdive",
    )
    cells = [
        b"kgmicrobe.strain:bacdive_8",
        b"biolink:subclass_of",
        b"NCBITaxon:42",
        b"rdfs:subClassOf",
        b"infores:bacdive",
    ]
    raw = dict(
        numeric=[dict(id=42, level="species", links=[])],
        classification=[dict(species="Example taxon", links=[])],
        record_doi_inventory=[],
    )
    rows = []
    for target_name in ["Example taxon", "Other taxon"]:
        nodes = [{"category": "biolink:OrganismTaxon", "name": target_name}]
        result = dict(
            **base, release_nodes=nodes, producer=[1], **model.assess(base, [1], nodes, raw, [0])
        )
        assert verifier.verify_disposition(result, cells, 8, [0], raw) == result["disposition"]
        rows.append(result)
    rows[0]["disposition"], rows[1]["disposition"] = rows[1]["disposition"], rows[0]["disposition"]
    for row in rows:
        with pytest.raises(ValueError, match="disposition"):
            verifier.verify_disposition(row, cells, 8, [0], raw)

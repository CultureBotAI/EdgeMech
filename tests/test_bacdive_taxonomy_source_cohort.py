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

"""Saved index and union readback contrasts for the issue321 partition successor."""

import copy
import importlib
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return tuple(importlib.import_module(name) for name in (
        "measure_release_accession_coverage_20261209", "verify_release_accession_coverage_20261209",
        "catalog_bacdive_dois_20261209"))


def source():
    return {"General": {"BacDive-ID": 140893, "doi": "10.1234/version"},
            "External links": [None, {"culture collection no.": 'KACC 16954, (ALT:22)', "@ref": "009"}],
            "Reference": [{"@id": 9, "pubmed": 123, "doi/url": "10.1234/paper"}]}


@pytest.mark.parametrize("mutation", [None, "token_omission", "token_addition", "raw_type", "extra_record"])
def test_independent_index_reopen_detects_loss_widening_and_type_change(modules, monkeypatch, mutation):
    producer, verifier, _ = modules
    raw = source()
    monkeypatch.setattr(verifier, "iter_records", lambda _: iter([(0, raw)]))
    with closing(sqlite3.connect(":memory:")) as db:
        producer.populate(db, [(0, raw)])
        if mutation == "token_omission":
            db.execute("DELETE FROM tokens WHERE encoded='ALT-22'")
        elif mutation == "token_addition":
            db.execute("INSERT INTO tokens VALUES('EXTRA-1',0)")
        elif mutation == "raw_type":
            changed = producer.project_record(raw)
            changed["External links"][1]["@ref"] = 9
            db.execute("UPDATE records SET projection=?", (producer.encoded(changed).decode(),))
        elif mutation == "extra_record":
            db.execute("INSERT INTO records VALUES (999,'{}')")
        if mutation:
            with pytest.raises(ValueError):
                verifier.verify_index(db, Path("unused"))
        else:
            assert verifier.verify_index(db, Path("unused")) == {
                "raw_records": 1, "retained_identifier_records": 1, "encoded_record_pairs": 2}


def fixture(modules):
    producer, _, catalog = modules
    raw = source()
    db, idx = sqlite3.connect(":memory:"), sqlite3.connect(":memory:")
    db.executescript(catalog.SCHEMA)
    catalog.insert_record(db, 0, raw)
    producer.populate(idx, [(0, raw)])
    rows = [{"row_number": 3019806, "occurrence_id": "id1", "source_row":
             b"kgmicrobe.strain:KACC-16954\tNCBITaxon:1743261\n"},
            {"row_number": 3019807, "occurrence_id": "id2", "source_row":
             b"kgmicrobe.strain:KACC-99999\tNCBITaxon:2\n"}]
    def lookup(ordinal, _):
        return {"scope_disposition": "eligible", "release_locators": [],
                "occurrence_id": "id1" if ordinal == 3019806 else "id2",
                "row_sha256": "a" * 64, "unresolved_release_inputs": []}
    reader = SimpleNamespace(db=db, malformed={}, lookup=lookup,
        census={"source": {"header": ["subject", "object"]}, "partitions": [
            {"first_row": 3019806, "last_row": 3019807, "sha256": "b" * 64}]},
        shard=lambda _: (SimpleNamespace(to_pylist=lambda: rows), b""))
    report = producer.measure(reader, idx, 0)
    report.update(bindings={}, producer_sha256="c" * 64)
    pilot = {"accession_route": copy.deepcopy(report["bibliographic_provenance"][0]["accession_routes"][0]["route"]),
             "frozen_release_lookup": lookup(3019806, None)}
    return db, idx, reader, report, pilot


@pytest.mark.parametrize("mutation", [None, "count", "omit_missed", "duplicate", "widen", "proof", "science", "extra"])
def test_partition_readback_replays_counts_provenance_and_kacc_control(modules, mutation):
    _, verifier, _ = modules
    db, idx, reader, report, pilot = fixture(modules)
    try:
        if mutation == "count":
            report["counts"]["additional_distinct_bibliographic_occurrences"] = 2
        elif mutation == "omit_missed":
            report["bibliographic_provenance"].pop()
        elif mutation == "duplicate":
            report["bibliographic_provenance"].append(report["bibliographic_provenance"][0])
        elif mutation == "widen":
            report["bibliographic_provenance"][1]["accession_routes"][0]["bibliographic_flags"]["field_linked_publication"] = True
        elif mutation == "proof":
            pilot["accession_route"]["candidate_records"][0]["record_doi_observations"][0]["raw_doi"] = "changed"
        elif mutation == "science":
            report["production_credit"] = True
        elif mutation == "extra":
            report["scientific_approval"] = True
        if mutation:
            with pytest.raises(ValueError):
                verifier.verify_partition(reader, idx, report, pilot)
        else:
            result = verifier.verify_partition(reader, idx, report, pilot)
            assert result["retained_kacc_control_compared"] is True
            assert result["counts"]["additional_distinct_bibliographic_occurrences"] == 1
            assert result["saved_occurrences_replayed"] == 2
    finally:
        db.close()
        idx.close()

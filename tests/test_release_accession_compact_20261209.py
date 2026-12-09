"""Lossless compact reporting and frozen-writer resource contrast, issue321/228."""

import copy
import importlib
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return tuple(importlib.import_module(name) for name in (
        "measure_release_accession_coverage_20261209", "measure_release_accession_compact_20261209",
        "verify_release_accession_compact_20261209", "catalog_bacdive_dois_20261209"))


def setup(modules, count=12):
    original, _, _, catalog = modules
    source = {"General": {"BacDive-ID": 140893},
              "External links": [{"culture collection no.": "KACC 16954", "@ref": "009"}],
              "Reference": [{"@id": i, "doi/url": f"10.1234/reference-{i}-repeated-payload", "pubmed": str(123 + i)}
                            for i in range(20)]}
    db, idx = sqlite3.connect(":memory:"), sqlite3.connect(":memory:")
    db.executescript(catalog.SCHEMA)
    catalog.insert_record(db, 0, source)
    original.populate(idx, [(0, source)])
    rows = [{"row_number": 3019806 + i, "occurrence_id": f"id{i}", "source_row":
             b"kgmicrobe.strain:KACC-16954\tNCBITaxon:1743261\n"} for i in range(count)]
    def lookup(ordinal, _):
        return {"scope_disposition": "eligible", "release_locators": [],
                "occurrence_id": f"id{ordinal - 3019806}", "row_sha256": "a" * 64,
                "unresolved_release_inputs": []}
    reader = SimpleNamespace(db=db, malformed={}, lookup=lookup,
        census={"source": {"header": ["subject", "object"]}, "partitions": [
            {"first_row": 3019806, "last_row": 3019805 + count, "sha256": "b" * 64}]},
        shard=lambda _: (SimpleNamespace(to_pylist=lambda: rows), b""))
    pilot = {"accession_route": original.accession_route(db, [(0, source)], {}, "KACC 16954", ["subject"], []),
             "frozen_release_lookup": lookup(3019806, None)}
    return db, idx, reader, pilot


def finish(report):
    report.update(bindings={}, producer_sha256="c" * 64,
                  index_lineage={"index_producer_sha256": "old", "index_verifier_sha256": "old-verifier",
                                 "index_readback_sha256": "proof"})
    return report


def test_repeated_payload_budget_contrast(modules, monkeypatch):
    original, compact, verifier, _ = modules
    monkeypatch.setattr(original, "MAX_REPORT_BYTES", 65536)
    db, idx, reader, pilot = setup(modules)
    try:
        # An explicit offline negative-control run selects the unchanged frozen
        # writer. It must fail this positive compact-output assertion in a fresh
        # pytest process; the variable is not read by any production source.
        writer = original if os.environ.get("EDGE_ACCESSION_TEST_FROZEN_WRITER") == "1" else compact
        report = finish(writer.measure(reader, idx, 0))
        assert report["counts"]["additional_distinct_bibliographic_occurrences"] == 12
        assert len(report["bibliographic_provenance"]) == 12
        assert len({r["ordinal"] for r in report["bibliographic_provenance"]}) == 12
        assert len(original.encoded(report)) < original.MAX_REPORT_BYTES
        assert len(report["payloads"]) == 4
        assert verifier.verify_partition(reader, idx, report, pilot)["saved_occurrences_replayed"] == 12
    finally:
        db.close()
        idx.close()


def test_compact_expansion_is_exact_frozen_writer_output(modules):
    original, compact, verifier, _ = modules
    db, idx, reader, pilot = setup(modules, count=2)
    try:
        full = original.measure(reader, idx, 0)
        result = finish(compact.measure(reader, idx, 0))
        used = set()
        expanded = copy.deepcopy(result["bibliographic_provenance"])
        for row in expanded:
            for route in row["accession_routes"]:
                route["route"] = verifier.reopen_route(route.pop("route_ref"), result["payloads"], used)
        assert original.encoded(expanded) == original.encoded(full["bibliographic_provenance"])
        assert result["counts"] == full["counts"] and result["route_counts"] == full["route_counts"]
        assert used == set(result["payloads"])
        assert verifier.verify_partition(reader, idx, result, pilot)["retained_kacc_control_compared"]
    finally:
        db.close()
        idx.close()


@pytest.mark.parametrize("mutation", ["drop_payload", "payload_type", "extra_payload", "wrong_route",
                                      "omit_row", "count", "widen", "extra", "inline"])
def test_compact_verifier_rejects_reference_and_union_drift(modules, mutation):
    original, compact, verifier, _ = modules
    db, idx, reader, pilot = setup(modules, count=2)
    try:
        report = finish(compact.measure(reader, idx, 0))
        first = report["bibliographic_provenance"][0]["accession_routes"][0]
        if mutation == "drop_payload":
            del report["payloads"][first["route_ref"]]
        elif mutation == "payload_type":
            report["payloads"][first["route_ref"]]["candidate_records"][0]["bacdive_id"] = "140893"
        elif mutation == "extra_payload":
            report["payloads"][original.sha(original.encoded("unrelated"))] = "unrelated"
        elif mutation == "wrong_route":
            first["route_ref"] = "0" * 64
        elif mutation == "omit_row":
            report["bibliographic_provenance"].pop()
        elif mutation == "count":
            report["counts"]["additional_distinct_bibliographic_occurrences"] = 3
        elif mutation == "widen":
            first["bibliographic_flags"]["field_linked_publication"] = False
        elif mutation == "extra":
            report["scientific_approval"] = True
        elif mutation == "inline":
            first["route"] = {}
        with pytest.raises(ValueError):
            verifier.verify_partition(reader, idx, report, pilot)
    finally:
        db.close()
        idx.close()


def test_compact_still_refuses_same_limit_without_expansion(modules, monkeypatch):
    original, compact, _, _ = modules
    monkeypatch.setattr(original, "MAX_REPORT_BYTES", 1)
    db, idx, reader, _ = setup(modules, count=1)
    try:
        with pytest.raises(ValueError, match="unchanged bounded"):
            compact.measure(reader, idx, 0)
    finally:
        db.close()
        idx.close()


def test_codec_retains_ambiguous_route_and_raw_reference_types(modules):
    original, compact, verifier, catalog = modules
    source = {"General": {"BacDive-ID": 1}, "External links":
              {"culture collection no.": "KACC 16954", "@ref": "009"},
              "Reference": [{"@id": 9, "doi/url": "10.1234/one"},
                            {"@id": "009", "doi/url": "10.1234/two"}]}
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(catalog.SCHEMA)
        catalog.insert_record(db, 0, source)
        route = original.accession_route(db, [(0, source)], {}, "KACC 16954", ["subject"],
                    [{"release_field": "publications", "token_index": 3, "bacdive_id": 99}])
    payloads = compact.Payloads()
    ref = compact.compact_route(route, payloads)
    expanded = verifier.reopen_route(ref, payloads.nodes, set())
    assert original.encoded(expanded) == original.encoded(route)
    link = expanded["candidate_records"][0]["matched_collection_fields"][0]["field_owner_references"][0]
    assert link["resolution"] == "ambiguous_reference" and link["raw_reference_id"] == "009"
    assert [r["reference_entry_raw_id"] for r in link["reference_candidates"]] == [9, "009"]
    assert expanded["explicit_locator_overlap"][0]["role_relative_to_accession"] == "publication_source"

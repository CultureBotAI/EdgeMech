"""Issue321 typed source transport, exact reconstruction and refusal evidence."""

import copy
import importlib
import os
import sqlite3
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return tuple(importlib.import_module(name) for name in (
        "measure_release_accession_coverage_20261209", "measure_release_accession_compact_20261209",
        "measure_release_accession_references_20261209", "verify_release_accession_references_20261209",
        "catalog_bacdive_dois_20261209"))


def fixture(modules, count=12, references=24):
    original, _, _, _, catalog = modules
    sources = [{"General": {"BacDive-ID": 140893 + i},
                "External links": [{"culture collection no.": f"KACC {16954 + i}",
                                    "@ref": [0, "009", 9, "missing", None]}],
                "Reference": [{"@id": n, "doi/url": f"10.1234/record-{i}-reference-{n}-distinct-bibliography",
                               "pubmed": str(1000 + i * 100 + n)} for n in range(references)]
                             + [{"@id": "009", "doi/url": f"10.1234/record-{i}-alternative"}]}
               for i in range(count)]
    db, idx = sqlite3.connect(":memory:"), sqlite3.connect(":memory:")
    db.executescript(catalog.SCHEMA)
    for i, source in enumerate(sources):
        catalog.insert_record(db, i, source)
    original.populate(idx, enumerate(sources))
    rows = [{"row_number": 3019806 + i, "occurrence_id": f"id{i}",
             "source_row": f"kgmicrobe.strain:KACC-{16954 + i}\tNCBITaxon:1743261\n".encode()}
            for i in range(count)]

    def lookup(ordinal, _):
        i = ordinal - 3019806
        locators = [] if i % 3 == 0 else [{"release_field": "object" if i % 3 == 1 else "publications",
                                          "token_index": 0, "bacdive_id": 900001 + i}]
        return {"scope_disposition": "eligible", "release_locators": locators, "occurrence_id": f"id{i}",
                "row_sha256": "a" * 64, "unresolved_release_inputs": []}

    reader = SimpleNamespace(db=db, malformed={}, lookup=lookup,
        census={"source": {"header": ["subject", "object"]}, "partitions": [
            {"first_row": 3019806, "last_row": 3019805 + count, "sha256": "b" * 64}]},
        shard=lambda _: (SimpleNamespace(to_pylist=lambda: rows), b""))
    pilot = {"accession_route": original.accession_route(db, [(0, sources[0])], {}, "KACC 16954", ["subject"], []),
             "frozen_release_lookup": lookup(3019806, None)}
    return db, idx, reader, pilot


def finish(report):
    report.update(bindings={}, producer_sha256="c" * 64,
                  index_lineage={"index_producer_sha256": "old", "index_verifier_sha256": "old-verifier",
                                 "index_readback_sha256": "proof"})
    return report


def test_heterogeneous_record_budget_contrast(modules, monkeypatch):
    original, frozen, references, verifier, _ = modules
    monkeypatch.setattr(original, "MAX_REPORT_BYTES", 131072)
    db, idx, reader, pilot = fixture(modules)
    try:
        # Fresh-process offline negative selects exact preserved compact02.
        # Neither production source nor launcher reads this fixture selector.
        writer = frozen if os.environ.get("EDGE_ACCESSION_TEST_FROZEN_COMPACT") == "1" else references
        report = finish(writer.measure(reader, idx, 0))
        assert len(report["bibliographic_provenance"]) == 12
        assert len(report["payloads"]) == 12
        assert report["counts"]["additional_distinct_bibliographic_occurrences"] == 4
        assert report["counts"]["bibliographic_occurrences_with_explicit_overlap"] == 8
        assert len(original.encoded(report)) < original.MAX_REPORT_BYTES
        result = verifier.verify_partition(reader, idx, report, pilot)
        assert result["saved_occurrences_replayed"] == 12 and result["retained_kacc_control_compared"]
    finally:
        db.close()
        idx.close()


def test_all_original_route_fields_and_raw_reference_types_reconstruct_exactly(modules):
    original, _, references, verifier, _ = modules
    db, idx, reader, pilot = fixture(modules, count=2)
    try:
        original_report = original.measure(reader, idx, 0)
        report = finish(references.measure(reader, idx, 0))
        expanded = copy.deepcopy(report["bibliographic_provenance"])
        used = set()
        for row in expanded:
            for route in row["accession_routes"]:
                route["route"] = verifier.reopen_route(route.pop("route_ref"), report["payloads"], used, reader, idx)
        assert original.encoded(expanded) == original.encoded(original_report["bibliographic_provenance"])
        assert report["counts"] == original_report["counts"]
        assert report["route_counts"] == original_report["route_counts"]
        assert used == set(report["payloads"])
        links = expanded[0]["accession_routes"][0]["route"]["candidate_records"][0]["matched_collection_fields"][0][
            "field_owner_references"]
        # Match the unchanged reader, which normalizes non-ID literals to null;
        # the exact literal and original type remain in the pinned projection.
        assert [link["raw_reference_id"] for link in links] == [0, "009", 9, None, None]
        projection = original.load_artifact_json(idx.execute("SELECT projection FROM records WHERE record_index=0").fetchone()[0])
        assert projection["External links"][0]["@ref"] == [0, "009", 9, "missing", None]
        assert [link["resolution"] for link in links] == [
            "unique_reference", "ambiguous_reference", "ambiguous_reference", "unresolved_reference", "unresolved_reference"]
        assert verifier.verify_partition(reader, idx, report, pilot)["retained_kacc_control_compared"]
    finally:
        db.close()
        idx.close()


@pytest.mark.parametrize("second_token,resolution", [("KACC 16954", "ambiguous_raw_records"),
    ('"KACC 16954"', "ambiguous_producer_encoding")])
def test_multiple_record_encoding_alternatives_and_missed_routes_are_preserved(modules, second_token, resolution):
    original, _, references, verifier, _ = modules
    db, idx, reader, _ = fixture(modules, count=2)
    try:
        projection = original.load_artifact_json(idx.execute("SELECT projection FROM records WHERE record_index=1").fetchone()[0])
        projection["External links"][0]["culture collection no."] = second_token
        idx.execute("UPDATE records SET projection=? WHERE record_index=1", (original.encoded(projection).decode(),))
        idx.execute("UPDATE tokens SET encoded='KACC-16954' WHERE record_index=1")
        full = original.measure(reader, idx, 0)
        pilot = {"accession_route": full["bibliographic_provenance"][0]["accession_routes"][0]["route"],
                 "frozen_release_lookup": reader.lookup(3019806, None)}
        report = finish(references.measure(reader, idx, 0))
        expanded = copy.deepcopy(report["bibliographic_provenance"])
        used = set()
        for row in expanded:
            for route in row["accession_routes"]:
                route["route"] = verifier.reopen_route(route.pop("route_ref"), report["payloads"], used, reader, idx)
        assert original.encoded(expanded) == original.encoded(full["bibliographic_provenance"])
        assert report["route_counts"] == {resolution: 1, "unmatched": 1}
        assert verifier.verify_partition(reader, idx, report, pilot)["saved_occurrences_replayed"] == 2
    finally:
        db.close()
        idx.close()


@pytest.mark.parametrize("mutation", ["kind", "raw", "catalog", "index_binding", "projection", "record_bool",
    "record_number", "record_pointer", "strain_type", "count_bool", "count", "value", "omitted", "extra",
    "owner_pointer", "source_changed", "payload_changed", "payload_extra", "row_omitted", "wrong_flags", "wrong_counts"])
def test_reference_readback_rejects_corrupt_omitted_extra_wrong_source_and_type(modules, mutation):
    original, _, references, verifier, _ = modules
    db, idx, reader, pilot = fixture(modules, count=2)
    try:
        report = finish(references.measure(reader, idx, 0))
        row = report["bibliographic_provenance"][0]["accession_routes"][0]
        old_key = row["route_ref"]
        route = report["payloads"].pop(old_key)
        candidate = route["candidate_records"][0]
        locator = candidate["record_doi_observations_source"]
        if mutation == "kind":
            locator["kind"] = "record_malformed_doi_leads"
        elif mutation in ("raw", "catalog"):
            locator[mutation + "_sha256"] = "0" * 64
        elif mutation == "index_binding":
            locator["index_binding"] = "other.index"
        elif mutation == "projection":
            locator["projection_sha256"] = "0" * 64
        elif mutation == "record_bool":
            locator["record_index"] = False
        elif mutation == "record_number":
            locator["record_index"] = 1
        elif mutation == "record_pointer":
            locator["record_pointer"] = "/1"
        elif mutation == "strain_type":
            locator["bacdive_id"] = str(locator["bacdive_id"])
        elif mutation == "count_bool":
            locator["value_count"] = True
        elif mutation == "count":
            locator["value_count"] += 1
        elif mutation == "value":
            locator["value_sha256"] = "0" * 64
        elif mutation == "omitted":
            del locator["projection_sha256"]
        elif mutation == "extra":
            locator["opaque_source"] = "elsewhere"
        elif mutation == "owner_pointer":
            candidate["matched_collection_fields"][0]["field_owner_references_source"]["collection_field_pointer"] = "/1"
        elif mutation == "source_changed":
            db.execute("UPDATE doi_occurrences SET raw_token='10.1234/changed' WHERE record_index=0")
        elif mutation == "payload_extra":
            report["payloads"][original.sha(original.encoded("extra"))] = "extra"
        elif mutation == "row_omitted":
            report["bibliographic_provenance"].pop()
        elif mutation == "wrong_flags":
            row["bibliographic_flags"]["field_linked_publication"] = False
        elif mutation == "wrong_counts":
            report["counts"]["eligible_occurrences"] += 1
        key = original.sha(original.encoded(route))
        report["payloads"][key] = route
        row["route_ref"] = key
        if mutation == "payload_changed":
            locator["value_count"] += 1
        with pytest.raises(ValueError):
            verifier.verify_partition(reader, idx, report, pilot)
    finally:
        db.close()
        idx.close()


def mocked_args(tmp_path):
    return SimpleNamespace(out=tmp_path / "report.json", failure_receipt=tmp_path / "failure.json", partition=0,
                           census=None, scope=None, catalog=None, verifier_receipt=None, index=None, index_sha256="d" * 64)


def test_bounded_failure_receipt_retains_actual_budget_components_and_cannot_repeat(modules, monkeypatch, tmp_path):
    original, _, references, _, _ = modules
    db, idx, reader, _ = fixture(modules, count=1)
    args = mocked_args(tmp_path)
    monkeypatch.setattr(original, "MAX_REPORT_BYTES", 1024)
    monkeypatch.setattr(references, "read_index_lineage", lambda _: {})
    monkeypatch.setattr(references, "open_lookup", lambda *_: nullcontext(reader))
    monkeypatch.setattr(original, "open_index", lambda *_: nullcontext(idx))
    try:
        with pytest.raises(ValueError, match="unchanged bounded"):
            references.produce(args)
        raw = args.failure_receipt.read_bytes()
        assert len(raw) <= 4096 and not args.out.exists()
        saved = references.load_artifact_json(raw)
        assert saved["complete"] is False and saved["current_ordinal"] == 3019806
        assert saved["row_bytes"] > 0 and saved["payload_bytes"] > 0
        assert saved["row_bytes"] + saved["payload_bytes"] > saved["cumulative_limit"] == 512
        assert saved["serialized_bytes"] is None and "counts" not in saved
        with pytest.raises(ValueError, match="Failure destination exists"):
            references.produce(args)
        assert args.failure_receipt.read_bytes() == raw
    finally:
        db.close()
        idx.close()


def test_copy_failure_preserves_diagnostic_without_claiming_completion(modules, monkeypatch, tmp_path):
    original, _, references, _, _ = modules
    db, idx, reader, _ = fixture(modules, count=1)
    args = mocked_args(tmp_path)
    monkeypatch.setattr(references, "read_index_lineage", lambda _: {})
    monkeypatch.setattr(references, "open_lookup", lambda *_: nullcontext(reader))
    monkeypatch.setattr(original, "open_index", lambda *_: nullcontext(idx))
    save = references.save_once

    def refuse_report(path, data):
        if path == args.out:
            raise OSError("injected report write refusal")
        save(path, data)

    monkeypatch.setattr(references, "save_once", refuse_report)
    try:
        with pytest.raises(OSError, match="injected"):
            references.produce(args)
        saved = references.load_artifact_json(args.failure_receipt.read_bytes())
        assert saved["complete"] is False and saved["serialized_bytes"] > 0
        assert saved["error_type"] == "OSError" and not args.out.exists()
    finally:
        db.close()
        idx.close()


def test_report_and_diagnostic_paths_must_be_distinct(modules, tmp_path):
    args = mocked_args(tmp_path)
    args.failure_receipt = args.out
    with pytest.raises(ValueError, match="distinct"):
        modules[2].produce(args)
    assert not args.out.exists()

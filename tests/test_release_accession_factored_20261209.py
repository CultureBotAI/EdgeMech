"""Issue321 exact nested interning: offline shared-record/source-node contrasts."""

import copy
import importlib
import os
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
import test_release_accession_references_20261209 as previous


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return tuple(importlib.import_module(name) for name in (
        "measure_release_accession_coverage_20261209", "measure_release_accession_references_20261209",
        "measure_release_accession_factored_20261209", "verify_release_accession_factored_20261209",
        "catalog_bacdive_dois_20261209"))


def fixture(modules, records=12, copies=4):
    db, idx, reader, pilot = previous.fixture(modules, count=records)
    original_rows = reader.shard(0)[0].to_pylist()
    old_lookup = reader.lookup
    rows = []
    for repeat in range(copies):
        for j, source in enumerate(original_rows):
            number = repeat * records + j
            rows.append(dict(source, row_number=3019806 + number, occurrence_id=f"row{number}"))

    def lookup(ordinal, _):
        number = ordinal - 3019806
        result = old_lookup(3019806 + number % records, None)
        result.update(occurrence_id=f"row{number}", release_locators=[] if number == 0 else
                      [{"release_field": "publications" if number % 2 else "object",
                        "token_index": 0, "bacdive_id": 900000 + number}])
        return result

    reader.lookup = lookup
    reader.census["partitions"][0]["last_row"] = rows[-1]["row_number"]
    reader.shard = lambda _: (SimpleNamespace(to_pylist=lambda: rows), b"")
    pilot["frozen_release_lookup"] = lookup(3019806, None)
    return db, idx, reader, pilot


def test_many_record_route_overlap_budget_contrast(modules, monkeypatch):
    original, frozen, factored, verifier, _ = modules
    monkeypatch.setattr(original, "MAX_REPORT_BYTES", 262144)
    db, idx, reader, pilot = fixture(modules)
    try:
        # Select unchanged v3 only in the separate fresh-process negative.
        # This variable is not used by production code or the launcher.
        writer = frozen if os.environ.get("EDGE_ACCESSION_TEST_FROZEN_REFERENCES") == "1" else factored
        report = previous.finish(writer.measure(reader, idx, 0))
        assert len(report["bibliographic_provenance"]) == 48
        assert Counter(n["node_kind"] for n in report["payloads"].values()) == {
            "record_binding": 12, "candidate_record": 12, "accession_route": 48}
        assert report["counts"]["additional_distinct_bibliographic_occurrences"] == 1
        assert report["counts"]["bibliographic_occurrences_with_explicit_overlap"] == 47
        assert len(original.encoded(report)) < original.MAX_REPORT_BYTES
        result = verifier.verify_partition(reader, idx, report, pilot)
        assert result["saved_occurrences_replayed"] == 48 and result["retained_kacc_control_compared"]
    finally:
        db.close()
        idx.close()


def test_entire_v3_payload_then_original_route_are_byte_equal(modules):
    original, frozen, factored, verifier, _ = modules
    db, idx, reader, pilot = fixture(modules, records=3, copies=3)
    try:
        old = frozen.measure(reader, idx, 0)
        full = original.measure(reader, idx, 0)
        report = previous.finish(factored.measure(reader, idx, 0))
        used = set()
        for new_row, old_row, full_row in zip(report["bibliographic_provenance"],
                old["bibliographic_provenance"], full["bibliographic_provenance"], strict=True):
            for new_route, old_route, full_route in zip(new_row["accession_routes"], old_row["accession_routes"],
                                                       full_row["accession_routes"], strict=True):
                restored_v3 = verifier.reopen_v3_route(new_route["route_ref"], report["payloads"], used)
                assert original.encoded(restored_v3) == original.encoded(old["payloads"][old_route["route_ref"]])
                restored = verifier.reopen_route(new_route["route_ref"], report["payloads"], used, reader, idx)
                assert original.encoded(restored) == original.encoded(full_route["route"])
        assert used == set(report["payloads"])
        assert report["counts"] == old["counts"] == full["counts"]
        assert report["route_counts"] == old["route_counts"] == full["route_counts"]
        assert verifier.verify_partition(reader, idx, report, pilot)["saved_occurrences_replayed"] == 9
        record_nodes = [n["value"] for n in report["payloads"].values() if n["node_kind"] == "candidate_record"]
        for record in record_nodes:
            refs = [record[k + "_source"]["record_binding_ref"] for k in
                    ("record_doi_observations", "record_malformed_doi_leads")]
            refs += [f["field_owner_references_source"]["record_binding_ref"]
                     for f in record["matched_collection_fields"]]
            assert len(set(refs)) == 1  # Exact repeated metadata is shared, not omitted.
    finally:
        db.close()
        idx.close()


def retag(report, original, old_key, value):
    """Retag altered synthetic DAG ancestors so semantic guards get exercised."""
    payloads = report["payloads"]
    old_kind = payloads[old_key]["node_kind"]
    new_key = original.sha(original.encoded(value))
    del payloads[old_key]
    payloads[new_key] = value
    for row in report["bibliographic_provenance"]:
        for route in row["accession_routes"]:
            if route["route_ref"] == old_key:
                route["route_ref"] = new_key
    for key, node in list(payloads.items()):
        if key == new_key:
            continue
        candidate = copy.deepcopy(node)
        body, changed = candidate["value"], False
        if old_kind == "candidate_record" and candidate["node_kind"] == "accession_route":
            if old_key in body["candidate_record_refs"]:
                body["candidate_record_refs"] = [new_key if r == old_key else r for r in body["candidate_record_refs"]]
                changed = True
        elif old_kind == "record_binding" and candidate["node_kind"] == "candidate_record":
            locators = [body[k + "_source"] for k in ("record_doi_observations", "record_malformed_doi_leads")]
            locators += [f["field_owner_references_source"] for f in body["matched_collection_fields"]]
            for locator in locators:
                if locator.get("record_binding_ref") == old_key:
                    locator["record_binding_ref"] = new_key
                    changed = True
        if changed:
            retag(report, original, key, candidate)


@pytest.mark.parametrize("mutation", ["missing_shared", "corrupt_shared", "extra_shared", "wrong_kind", "extra_node_field",
    "binding_extra", "binding_missing", "wrong_raw", "wrong_projection", "wrong_record_type", "wrong_record_pointer",
    "wrong_count", "inline_binding", "wrong_child_kind", "record_omitted", "record_duplicate", "row_omitted"])
def test_missing_corrupt_extra_and_rehashed_shared_node_semantics_are_rejected(modules, mutation):
    original, _, factored, verifier, _ = modules
    db, idx, reader, pilot = fixture(modules, records=2, copies=2)
    try:
        report = previous.finish(factored.measure(reader, idx, 0))
        nodes = report["payloads"]
        binding_key = next(k for k, n in nodes.items() if n["node_kind"] == "record_binding")
        record_key = next(k for k, n in nodes.items() if n["node_kind"] == "candidate_record")
        route_key = report["bibliographic_provenance"][0]["accession_routes"][0]["route_ref"]
        key = binding_key
        node = copy.deepcopy(nodes[key])
        if mutation == "missing_shared":
            del nodes[key]
        elif mutation == "corrupt_shared":
            nodes[key]["value"]["record_index"] = 1
        elif mutation == "extra_shared":
            extra = {"node_kind": "record_binding", "value": {}}
            nodes[original.sha(original.encoded(extra))] = extra
        elif mutation == "row_omitted":
            report["bibliographic_provenance"].pop()
        else:
            if mutation == "wrong_kind":
                node["node_kind"] = "candidate_record"
            elif mutation == "extra_node_field":
                node["other"] = 1
            elif mutation == "binding_extra":
                node["value"]["other"] = 1
            elif mutation == "binding_missing":
                del node["value"]["projection_sha256"]
            elif mutation == "wrong_raw":
                node["value"]["raw_sha256"] = "0" * 64
            elif mutation == "wrong_projection":
                node["value"]["projection_sha256"] = "0" * 64
            elif mutation == "wrong_record_type":
                node["value"]["record_index"] = False
            elif mutation == "wrong_record_pointer":
                node["value"]["record_pointer"] = "/1"
            elif mutation in ("wrong_count", "inline_binding", "wrong_child_kind"):
                key, node = record_key, copy.deepcopy(nodes[record_key])
                locator = node["value"]["record_doi_observations_source"]
                if mutation == "wrong_count":
                    locator["value_count"] += 1
                elif mutation == "inline_binding":
                    locator["record_index"] = 0
                else:
                    locator["record_binding_ref"] = route_key
            elif mutation in ("record_omitted", "record_duplicate"):
                key, node = route_key, copy.deepcopy(nodes[route_key])
                if mutation == "record_omitted":
                    node["value"]["candidate_record_refs"].pop()
                else:
                    node["value"]["candidate_record_refs"] *= 2
            retag(report, original, key, node)
        with pytest.raises(ValueError):
            verifier.verify_partition(reader, idx, report, pilot)
    finally:
        db.close()
        idx.close()


def test_factored_budget_accounts_for_all_typed_nodes_without_cap_expansion(modules, monkeypatch):
    original, _, factored, _, _ = modules
    db, idx, reader, _ = fixture(modules, records=1, copies=1)
    try:
        diagnostic = {}
        report = factored.measure(reader, idx, 0, diagnostic)
        expected_payload = sum(len(original.encoded(value)) + len(key) + 10
                               for key, value in report["payloads"].items())
        assert diagnostic["payload_bytes"] == expected_payload
        assert diagnostic["row_bytes"] == sum(len(original.encoded(row)) for row in report["bibliographic_provenance"])
        monkeypatch.setattr(original, "MAX_REPORT_BYTES", 1024)
        with pytest.raises(ValueError, match="unchanged bounded"):
            factored.measure(reader, idx, 0, diagnostic)
        assert diagnostic["row_bytes"] + diagnostic["payload_bytes"] > diagnostic["cumulative_limit"] == 512
    finally:
        db.close()
        idx.close()

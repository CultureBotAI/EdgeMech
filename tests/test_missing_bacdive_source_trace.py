"""Regression checks for missing-strain trace input identities and per-strain accounting (#310)."""

import importlib
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    tracer = importlib.import_module("trace_missing_bacdive_sources_20261209")
    bridge = tmp_path / "locators.parquet"
    numbers = [1, 2, 2, 3]
    pq.write_table(pa.table({"row_number": numbers, "occurrence_id": [f"id:{n}" for n in numbers],
                             "bacdive_id": [101, 102, 102, 102]}), bridge)
    bridge_sha = tracer.digest(bridge.read_bytes())
    monkeypatch.setattr(tracer, "FULL_BRIDGE", bridge_sha)
    part = tmp_path / "rows.parquet"
    table = pa.table({"row_number": [1, 2, 3], "occurrence_id": ["id:1", "id:2", "id:3"],
                      "primary_knowledge_source": ["test"] * 3, "predicate": ["test:related"] * 3})
    pq.write_table(table, part)
    manifest = tmp_path / "manifest.json"
    descriptor = {"path": part.name, "rows": 3, "bytes": part.stat().st_size,
                  "sha256": tracer.digest(part.read_bytes())}
    manifest.write_text(json.dumps({"partitions": [descriptor]}))
    monkeypatch.setattr(tracer, "PIN", tracer.digest(manifest.read_bytes()))
    summary = tmp_path / "join.json"
    recap = {"locator_sha256": bridge_sha, "catalog_sha256": tracer.FULL_CATALOG,
             "raw_sha256": tracer.RAW_SHA, "scientific_review_credit": 0,
             "strain_ids": {"missing_ids": 2},
             "graph_occurrences": {"mixed_found_and_missing_ids": 0, "explicit_locator_no_raw_record": 3},
             "unresolved_strains": [{"bacdive_id": 101, "graph_occurrences": 1, "raw_records": 0},
                                    {"bacdive_id": 102, "graph_occurrences": 2, "raw_records": 0}]}
    summary.write_text(json.dumps(recap))
    monkeypatch.setattr(tracer, "ACCEPTED_FULL_JOINS", {tracer.digest(summary.read_bytes())})
    return tracer, manifest, bridge, summary, tmp_path / "out.json"


def test_trace_collapses_repeated_roles_and_checkpoints_all_target_rows(inputs):
    tracer, manifest, bridge, summary, output = inputs
    result = tracer.trace(manifest, bridge, summary, output, False)
    assert json.loads(output.read_bytes()) == result
    assert result["occurrences"] == 3 and result["selected_strains"] == 2
    assert result["groups"] == [{"primary_knowledge_source": "test", "predicate": "test:related",
                                 "occurrences": 3, "distinct_strains": 2}]
    assert result["scientific_review_credit"] == 0


def test_same_count_partition_with_changed_predicate_rejected(inputs):
    tracer, manifest, bridge, summary, output = inputs
    part = manifest.parent / "rows.parquet"
    rows = pq.read_table(part).to_pylist()
    rows[0]["predicate"] = "test:changed"
    pq.write_table(pa.Table.from_pylist(rows), part)
    with pytest.raises(ValueError, match="SHA-256"):
        tracer.trace(manifest, bridge, summary, output, False)
    assert not output.exists()


def test_matching_row_number_with_wrong_occurrence_identity_is_rejected(inputs):
    tracer, manifest, _, _, _ = inputs
    with pytest.raises(ValueError, match="mismatched release occurrence"):
        tracer.trace_partitions(manifest, json.loads(manifest.read_bytes()), {1: ("other-id", 101)})


def test_swapping_two_strain_counts_rejected_even_when_total_still_matches(inputs, monkeypatch):
    tracer, manifest, bridge, summary, output = inputs
    changed = json.loads(summary.read_bytes())
    changed["unresolved_strains"][0]["graph_occurrences"] = 2
    changed["unresolved_strains"][1]["graph_occurrences"] = 1
    summary.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match="summary SHA-256"):
        tracer.trace(manifest, bridge, summary, output, False)
    monkeypatch.setattr(tracer, "ACCEPTED_FULL_JOINS", {tracer.digest(summary.read_bytes())})
    with pytest.raises(ValueError, match="individual missing strains"):
        tracer.trace(manifest, bridge, summary, output, False)
    assert not output.exists()

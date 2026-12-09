"""An exact historical projection and byte-compatible release do not certify derivation."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("trace_lpsn_historical_lineage_20261209")


def test_source_fields_preserve_blank_and_absent_values(audit):
    historic = {"subject": "a", "publications": "", "enriched_record_dois": "fictional"}
    producer = {"subject": "a", "publications": "", "agent_type": "automated_agent"}
    released = producer | {"publications": "PMID:4", "source_record": "foo"}
    checked = audit.compare(historic, producer, released)
    assert checked["retained_release_source_columns_compared"] == ["publications", "subject"]
    assert checked["retained_release_source_columns_differing"] == ["publications"]
    assert checked["producer_release_columns_differing"] == ["publications"]
    assert checked["retained_producer_columns_differing"] == ["agent_type"]
    assert checked["release_columns_absent_in_retained_record"] == ["agent_type", "source_record"]
    assert checked["nonempty_release_columns_outside_producer"] == ["source_record"]


def test_identical_projection_preserves_each_occurrence_and_validates_stream(audit, tmp_path):
    path = tmp_path / "edges.tsv"
    line = b"a\tp\tb\t\n"
    data = b"subject\tpredicate\tobject\tpublications\n" + line * 2
    path.write_bytes(data)
    member = {"sha256": audit.digest(data), "rows": 2, "bytes": len(data)}
    _, _, matches = audit.matching_rows(path, member, ("a", "p", "b"))
    assert [r[0] for r in matches] == [1, 2]
    assert all(r[1] == audit.digest(line) and r[2]["publications"] == "" for r in matches)
    with pytest.raises(ValueError, match="exactly one"):
        audit.only(matches)
    with pytest.raises(ValueError, match="byte identity"):
        audit.matching_rows(path, member | {"sha256": "0" * 64}, ("a", "p", "b"))


@pytest.mark.parametrize(
    ("size", "count", "expected"),
    [(11, 9, "different_bytes"), (10, 8, "different_reported_row_counts"),
     (10, 9, "unknown_equal_size_and_row_count")],
)
def test_snapshot_differences_and_equal_metadata_remain_distinct(audit, size, count, expected):
    module = importlib.import_module("profile_historical_transform_versions_20261209")
    assert module.class_for(size, count, {"bytes": 10, "sha256": "f" * 64}, 9) == expected


def test_matching_paths_and_counts_do_not_certify_parquet_handoff(audit):
    module = importlib.import_module("profile_historical_transform_versions_20261209")
    observed = {"non_ontology_edges_parquet": "/workspace/materialized.parquet", "total_strict_non_ontology_rows": 50}
    final = {"final_parquet_path": "/workspace/review.parquet", "global_totals": {"total_rows": 50}}
    sample = {"input_files": {"review": "review.parquet"}, "input_identity_limitation": "No input SHA"}
    receipt = module.sampling_handoff(observed, final, sample)
    assert receipt["materialized_output"] != receipt["named_sample_review_input"]
    assert receipt["intermediate_parquet_byte_lineage_certified"] is False
    with pytest.raises(ValueError, match="different review product"):
        module.sampling_handoff(observed, final, sample | {"input_files": {"review": "another.parquet"}})

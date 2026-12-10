"""Check literal table cells and distinguish measured empty holdings from unmeasured keys."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("reconcile_authored_compilation_citations_20261210")


def test_table_numbers_and_values_are_literal(reader):
    table = [{"article doi": "doi-a"}, {"article doi": "doi-b"}]
    candidate = {"data_row": 2, "fields": {"article doi": "doi-b"}}
    assert reader.select_dataset(table, [candidate]) == [candidate]
    for bad in [0, True, 3, 1]:
        with pytest.raises(ValueError):
            reader.select_dataset(table, [dict(candidate, data_row=bad)])


def test_key_outside_measurement_remains_unmeasured(reader):
    resource = {
        "kind": "abstract",
        "size_bytes": 50,
        "record_sha256": "1" * 64,
        "object_sha256": "2" * 64,
    }
    holdings = {"resources": {"a": {"m1": [resource], "m5": []}}}
    measured = reader.holdings_for("a", {"a"}, holdings)
    assert measured["hosts"]["m1"] == {"status": "other_verified_bytes", "records": [resource]}
    assert measured["hosts"]["m5"]["status"] == "no_verified_bytes"
    assert reader.holdings_for("b", {"a"}, holdings)["hosts"]["m5"]["status"] == "unmeasured"


def test_compact_recovery_requires_same_occurrence_and_preserves_original_hold(reader):
    fields = {"article doi": "key"}
    source = dict(
        computed_original_article_doi=None,
        disposition="no_candidate_source_row",
        occurrence_id="one",
        row_sha256="row",
        compilation_row_candidates=[],
        literal_compiler_source_paths=[],
    )
    overlay = dict(
        occurrence_id="one", row_sha256="row", doi="key", dataset_row=1, dataset_fields=fields
    )
    _, _, rows, key, earlier, later = reader.trace_shape(source, overlay)
    assert (rows, key) == ([{"data_row": 1, "fields": fields}], "key")
    assert (earlier, later) == ("no_candidate_source_row", "qualified_compact_deposits")
    with pytest.raises(ValueError):
        reader.trace_shape(source, dict(overlay, occurrence_id="other"))

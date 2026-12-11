"""Check catalogue URL accession identity with repeated source IDs and type aliases."""

import importlib
from pathlib import Path

import pytest


def test_only_writer_equivalent_accession_cells_are_counted(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    module = importlib.import_module("compare_catalogue_url_source_cells_20261211")
    groups = {"one": [{"bacdive_id": 7}, {"bacdive_id": "007"}, {"bacdive_id": True}],
              "two": [{"other_id": 7}, {"bacdive_id": "7"}, {"bacdive_id": 7.0}]}
    assert module.native_cells(groups, {"7", "8"}) == {"7": [1, 5], "8": []}
    with pytest.raises(ValueError, match="malformed"):
        module.native_cells({"one": {"bacdive_id": 7}}, {"7"})


def test_complete_source_scope(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    module = importlib.import_module("compare_catalogue_url_source_cells_20261211")
    source = {"release_occurrences_by_source_multiplicity": {"single_file": 2},
              "release_occurrences_with_equal_key_multiplicity": 2,
              "by_transform_file": {"mediadive/edges.tsv": {
                  "source_rows_with_exact_publications": 2, "distinct_matching_keys": 2}}}
    proof = {"selection_sha256": "original", "source_files": source}
    module.verify_emitter(proof, "original", 2)
    with pytest.raises(ValueError, match="selection"):
        module.verify_emitter(proof, "changed", 2)
    source["release_occurrences_by_source_multiplicity"] = {"single_file": 1, "multiple_files": 1}
    with pytest.raises(ValueError, match="one emitter"):
        module.verify_emitter(proof, "original", 2)

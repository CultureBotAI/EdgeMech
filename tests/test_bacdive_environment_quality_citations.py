"""Regress the override direction and same-record attribution of this 802-original inventory."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import bacdive_location_field_citations_20261211 as location  # noqa: E402
from bacdive_environment_quality_citations_20261211 import FAMILY, identifier_summary  # noqa: E402
from bacdive_location_field_citations_20261211 import LOCATION, category_target  # noqa: E402


def test_quality_uses_only_its_exact_override_and_opposite_endpoint_direction():
    assert (FAMILY.strain_column, FAMILY.category_column) == (LOCATION.category_column, LOCATION.strain_column)
    quality = ("PATO:123", "example", "PATO", FAMILY.override)
    direct = ("ENVO:123", "example", "ENVO", None)
    host = (*quality[:3], "METPO:2000067")
    assert category_target(quality, "example", "prefix:", FAMILY.override) == "PATO:123"
    assert category_target(quality, "example", "prefix:", None) is None
    for mapping in (host, direct, None):
        assert category_target(mapping, "example", "prefix:", FAMILY.override) is None
    assert category_target(direct, "Example", "prefix:", None) == "ENVO:123"
    assert category_target(None, "Example", "prefix:", None) == "prefix:example"


def test_distinct_sibling_keys_do_not_acquire_immediate_field_credit():
    item = {"role": "reference_doi", "dois": [{"normalized": "10.1234/a"}], "pmids": []}
    context = {"citation_items": {"p": item}, "sibling_isolation_references": [
        {"reference_bindings": [{"candidate_items": ["p"]}]}]}
    row = {"record_indices": [19], "matching_raw_cells": [{"field_pointer": "f", "parent_pointer": "parent"}],
           "has_unresolved_reference": False, "qualified_field_dois": [], "qualified_field_pmids": []}
    result = identifier_summary({"rows": [row, row], "counts": {}, "records": {19: context}})
    assert result["qualified_field_doi_keys"] == []
    assert result["related_identifier_counts"]["resolved_descriptive_sibling/dois"] == {"originals": 2, "records": 1}
    assert result["distinct_related_identifier_counts"]["resolved_descriptive_sibling/dois"] == 1
    assert result["distinct_category_cells"] == 1


def test_gather_uses_legacy_subject_and_explicit_quality_object(monkeypatch, tmp_path):
    def catalogue(root, db):
        db.execute("CREATE TABLE records AS SELECT 1 AS record_index, 2 AS bacdive_id")

    def projection(record, index, wanted, endpoint, db):
        return {category: [index] for category in wanted}, {}

    monkeypatch.setattr(location, "load_catalogue", catalogue)
    monkeypatch.setattr(location, "iter_records", lambda path: [(1, {"General": {"BacDive-ID": 2}})])
    monkeypatch.setattr(location, "record_projection", projection)
    prior = {"bacdive_id": 2, "subject": "location"}
    _, fields, _ = location.gather(tmp_path, tmp_path, {1: prior}, None)
    assert fields == {(2, "location"): [1]}
    quality = {"bacdive_id": 2, "subject": "strain", "object": "category"}
    _, fields, _ = location.gather(tmp_path, tmp_path, {1: quality}, None, FAMILY.category_column)
    assert fields == {(2, "category"): [1]}

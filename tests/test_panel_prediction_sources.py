"""Exercise literal accession equality, separate source denominators and incomplete tables."""

import importlib
from pathlib import Path

import pytest


def test_exact_source_pairs_and_unaligned_rows(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    compare = importlib.import_module("compare_panel_prediction_sources_20261210").compare
    panel = {
        "rows": [
            {"paper_accession": "A", "assembly": "GCA_11.1", "observed": False},
            {"paper_accession": "B", "observed": True},
        ]
    }

    def obs(method, record, value):
        return {
            "database_record": method,
            "record_name": record,
            "value": value,
            "trait": "X",
            "name": "Y",
        }

    source = {
        "recordsTotal": 20,
        "recordsFiltered": 3,
        "data": [
            obs("method-a", "GCA_11.1", "true"),
            obs("method-a", "GCA_11.2", "false"),
            obs("method-b", "GCA_11.1", "false"),
        ],
    }
    params = dict(sign_field="observed", taxon="Y", trait="X")
    result = compare(panel, source, **params)
    assert result["paper_accessions_without_assembly"] == ["B"]
    assert result["sources"]["method-a"]["paper_negative_source_positive"] == 1
    assert result["sources"]["method-a"]["source_accessions_without_aligned_paper"] == ["GCA_11.2"]
    assert result["sources"]["method-b"]["both_negative"] == 1
    for invalid in (2, True):
        with pytest.raises(ValueError, match="incomplete"):
            compare(panel, {**source, "recordsFiltered": invalid}, **params)
    with pytest.raises(ValueError, match="Repeated accession"):
        compare(panel, {**source, "data": [source["data"][0]] * 3}, **params)

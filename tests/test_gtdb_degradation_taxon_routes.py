import csv
import gzip
import importlib
import io
import json
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("check_gtdb_degradation_taxon_routes")


def test_diagnostic_witness_is_first_and_source_is_checked(tmp_path, audit):
    path = tmp_path / "diagnostics.jsonl"
    rows = [
        {"tax_name": "A", "resolved_taxon": taxon, "primary_knowledge_source": audit.SOURCE}
        for taxon in ("X", "X", "Y")
    ]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    assert audit.observed_routes(path) == {"A": {"X": 1, "Y": 3}}
    with path.open("a") as stream:
        stream.write(json.dumps(dict(rows[0], primary_knowledge_source="unrelated")))
    with pytest.raises(ValueError, match="Unexpected source"):
        audit.observed_routes(path)


def test_two_native_records_and_mapping_ambiguity(tmp_path, audit):
    path = tmp_path / "native.jsonl.gz"
    negative = {
        "name": "degradation: substrate",
        "is_discrete": True,
        "percentages": {"false": 100},
        "majority_label": "false: (100%)",
    }
    with gzip.open(path, "wt") as stream:
        for name in ("nominal", "split", "different split", "two taxa", "unmapped"):
            item = (
                dict(negative, majority_label="No robust majority")
                if name == "nominal"
                else negative
            )
            stream.write(json.dumps({"tax_name": name, "summaries": [item]}) + "\n")
    routes = {
        "nominal": {"X": 1},
        "split": {"X": 5},
        "different split": {"X": 8},
        "two taxa": {"X": 10, "unselected": 20},
    }
    targets = {("X", "chem"): [(33, 0), (47, 0)]}
    output = io.StringIO()
    counts, ambiguous, supported = audit.scan_native(
        path, routes, {"substrate": {"chem"}}, targets, csv.writer(output)
    )
    assert counts == {33: 3, 47: 3}
    assert ambiguous == {33: 1, 47: 1}
    assert supported == {33: {(2, 0), (3, 0)}, 47: {(2, 0), (3, 0)}}
    assert len(output.getvalue().splitlines()) == 8
    # A substrate spelling shared by two chemical IDs cannot resolve either one.
    ambiguous_labels = {"substrate": {"chem", "another"}}
    counts, ambiguous, supported = audit.scan_native(
        path, routes, ambiguous_labels, targets, csv.writer(io.StringIO())
    )
    assert counts == {} and supported == {}
    assert ambiguous == {33: 4, 47: 4}

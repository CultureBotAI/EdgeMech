"""Check physical incidences and exactly matched ontology keys for the September replay."""

import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from check_polymer_endpoint_tuples_20261210 import accepted_canary, classify  # noqa: E402


def test_physical_roles_multiplicity_overlap_and_exact_source_match():
    rows = (b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\n"
            b"A\tp\tB\tr\tont\nA\tp\tB\tr\tont\nA\tp\tB\tr\tother\nA\tp\tA\tr\tother\n"
            b"Bmore\tp\tCmore\tr\tont\n")
    result = classify(io.BytesIO(rows), {("A", "p", "B", "ont")}, ["A", "B", "C"])
    assert result["edge_rows"] == 5
    counts = result["counts"]
    assert counts["union"]["physical"] == dict(incident=4, subject=4, object=4, cross_target=3, self_loop=1)
    assert counts["union"]["eligible"]["incident"] == 2
    assert counts["A"]["excluded"]["subject"] == counts["B"]["excluded"]["object"] == 2
    assert set(counts["C"]["physical"].values()) == {0}


def test_rejects_missing_or_changed_canary(tmp_path):
    with pytest.raises(ValueError, match="requires"):
        accepted_canary(None)
    receipt = tmp_path / "one.json"
    receipt.write_bytes(b"{}\n")
    with pytest.raises(ValueError, match="Different"):
        accepted_canary(receipt)

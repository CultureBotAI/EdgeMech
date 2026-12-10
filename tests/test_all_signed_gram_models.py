"""Exercise signed Gram occurrence multiplicity, scope masks and cross-producer comparisons (2026-12-10)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import audit_all_signed_gram_models_20261210 as audit  # noqa: E402


def test_selected_rows_keep_each_source_and_exact_exclusions(tmp_path):
    header = b"subject\tpredicate\tobject\trelation\tprimary_knowledge_source\trest\n"
    body = [f"S\t{audit.PRED}\tMETPO:1000699\tRO:0002200\tsource:{src}\t\n".encode() for src in "abbc"]
    body.append(body[0].replace(b"METPO:1000699", b"METPO:1000700"))
    payload = header + b"".join(body)
    (tmp_path / audit.EDGE).write_bytes(payload)
    members = {audit.EDGE: {"sha256": audit.gram.sha(payload), "rows": 5, "bytes": len(payload)}}
    rows, excluded = audit.selected_edges(tmp_path, members, [True, True, True, False, True])
    assert [r["ordinal"] for r in rows] == [1, 2, 3]
    assert len({r["occurrence_id"] for r in rows}) == 3
    assert rows[1]["row_sha256"] == rows[2]["row_sha256"]
    assert [r["primary_knowledge_source"] for r in rows] == ["source:a", "source:b", "source:b"]
    assert excluded == {("source:c", "negative"): 1}
    assert audit.selected_edges(tmp_path, members, [True] * 5, 2) == ([rows[1]], {})


def test_cross_check_uses_individual_occurrence_and_model_result():
    old = {"signed_occurrences": 1, "occurrences": [
        {"occurrence_id": "urn:A", "model_result": "group-1", "signed": True},
        {"occurrence_id": "urn:B", "model_result": "group-2", "signed": False}]}
    rows = [{"occurrence_id": "urn:A", "model_result": "group-1", "primary_knowledge_source": "infores:bacdive"},
            {"occurrence_id": "urn:C", "model_result": "group-2", "primary_knowledge_source": "infores:elsewhere"}]
    audit.compare_bacdive(rows, old)
    for patch in ({"occurrence_id": "urn:C"}, {"model_result": "group-2"}):
        with pytest.raises(ValueError):
            audit.compare_bacdive([dict(rows[0], **patch)], old)

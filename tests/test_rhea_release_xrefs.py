"""Exercise occurrence-specific historical and native citation routes on a normalized pair."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import audit_rhea_release_xrefs_20261210 as xref  # noqa: E402


def test_record_offsets_require_single_physical_lines(tmp_path):
    data = b'key\tvalue\n1\t"line one\nline two"\n'
    file = tmp_path / "table.tsv"
    file.write_bytes(data)
    with pytest.raises(ValueError, match="multiple physical lines"):
        list(xref.table(file, xref.core.sha(data)))


def example():
    current = {
        "subject": "RHEA:1",
        "object": "GO:0000001",
        "predicate": xref.PREDICATE,
        "relation": xref.RELATION,
        "primary_knowledge_source": "infores:rhea",
        "original_object": "",
        "go_reference_context": "",
    }
    previous = "GO:0000002"
    context = [
        {"original_id": previous, "canonical_id": current["object"], "authority_sha256": xref.GO_DB}
    ]
    other = current | {"original_object": previous, "go_reference_context": json.dumps(context)}
    old = current["subject"], previous
    new = current["subject"], current["object"]
    producer = {xref.identity(current): [[4, "a"], [8, "a"]], xref.identity(other): [[6, "b"]]}
    sources = (
        {old: [["rhea2go.tsv", 12, "UN", "1"]]},
        {new: [[42, "enabled"]]},
        {(*old, new[1]): 5},
        {},
    )
    snapshots = {"141": {old: ["old-witness"]}, "142": {new: ["new-witness"]}}
    return current, other, producer, sources, snapshots


def test_duplicate_pair_preserves_its_two_source_histories():
    current, other, producer, sources, snapshots = example()
    a = xref.describe((12, "0" * 64, current), producer, sources, snapshots)
    b = xref.describe((13, "1" * 64, other), producer, sources, snapshots)
    assert a["occurrence_id"] != b["occurrence_id"]
    assert a["producer_rows"] == [[4, "a"], [8, "a"]]
    assert b["producer_rows"] == [[6, "b"]]
    assert a["pyobo_rows"] and not a["raw_mapping_rows"]
    assert b["raw_mapping_rows"] and not b["pyobo_rows"]
    assert b["native"]["142"] == {"original": None, "released": ["new-witness"]}
    assert b["native"]["141"] == {"original": ["old-witness"], "released": None}
    assert a["go_resolution_line"] is None and b["go_resolution_line"] == 5
    result = xref.report([a, b], {}, False)
    assert (result["selected"], result["distinct_released_pairs"]) == (2, 1)


def test_populated_nonidentity_columns_require_an_exact_producer_match():
    current, _, producer, sources, snapshots = example()
    with pytest.raises(ValueError, match="exact producer"):
        xref.describe(
            (12, "0" * 64, current | {"agent_type": "different"}), producer, sources, snapshots
        )
    assert xref.identity(current | {"publications": ""}) == xref.identity(current)


def test_replacement_requires_a_separately_bound_original_target():
    _, other, producer, sources, snapshots = example()
    with pytest.raises(ValueError, match="Unbound GO"):
        xref.describe((13, "1" * 64, other), producer, (*sources[:2], {}, sources[3]), snapshots)

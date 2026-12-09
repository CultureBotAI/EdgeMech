"""Exercise the #224 portable search and independent bitset accounting on a partial byte."""
import copy
import json
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import index_historical_review_evidence_20261209 as writer
import read_historical_evidence_partition_20261209 as reader
import verify_historical_evidence_partition_20261209 as verify
from verify_historical_evidence_partition_20261209 import masks, unique_fields


def fixture():
    bits = b"\x0e"  # local positions 1, 2, 3 eligible; 0 and 4 excluded
    blob = zlib.compress(bits)
    source = {"index": 0, "first": 11, "last": 15, "eligible": 3, "excluded": 2,
              "sha256": reader.sha(blob), "bitmap_sha256": reader.sha(bits)}
    rows = [{"ordinal": n, "eligible": e, "eligibility_bitmap_sha256": reader.sha(bits),
             "row_sha256": "row", "occurrence_id": f"id-{n}"} for n, e in [(11, False), (12, True)]]
    return source, blob, rows


def test_excluded_preserves_witness_and_all_other_labels_are_distinct():
    source, blob, rows = fixture()
    part = writer.partition(source, blob, rows)
    bits, by_n = reader.partition_lookup(part)
    labels = [reader.state(n, part, bits, by_n) for n in range(11, 16)]
    assert labels == [reader.EXCLUDED, reader.WITH, reader.WITHOUT, reader.WITHOUT, reader.EXCLUDED]
    assert part["counts"] == masks(0x0e, 0b11, 5)
    assert by_n[11] == rows[0]


def test_candidate_search_crosses_partition_and_can_skip_live_completions():
    source, blob, rows = fixture()
    part = writer.partition(source, blob, rows)
    first = copy.deepcopy(part)
    first.update(first=1, last=5, historical_rows=[])
    second = copy.deepcopy(part)
    second.update(first=6, last=10, historical_rows=[])
    index = {"covered_occurrences": 15, "partitions": [first, second, part]}
    assert reader.search(index, 9, 4, set()) == [13, 14]
    assert reader.search(index, 9, 4, {13}) == [14]
    assert reader.lookup(index, 13)["status"] == reader.WITHOUT
    assert reader.lookup(index, 12)["historical_witness"] == rows[1]
    assert reader.search(index, 15, 2, set()) == []
    with pytest.raises(ValueError):
        reader.lookup(index, 0)
    with pytest.raises(ValueError):
        reader.search(index, 3, 2, {16})


def test_wrong_bits_history_or_padding_rejected():
    source, blob, rows = fixture()
    with pytest.raises(ValueError, match="scope"):
        writer.partition(source, blob, [{**rows[1], "eligible": False}])
    with pytest.raises(ValueError, match="scope"):
        writer.partition(source, blob, [{**rows[1], "ordinal": 16}])
    with pytest.raises(ValueError, match="compressed"):
        writer.partition(source, zlib.compress(b"\x0d"), rows)
    with pytest.raises(ValueError):
        masks(0x8e, 3, 5)
    with pytest.raises(ValueError):
        json.loads('{"limits": {}, "limits": {}}', object_pairs_hook=unique_fields)


def test_pinned_query_refuses_even_a_readable_substitute(tmp_path, monkeypatch):
    payload = tmp_path / "index.gz"
    payload.write_bytes(writer.pack({"format": "substitute"}))
    args = ["reader", "lookup", "--index", str(payload), "--index-sha256", "0" * 64, "--ordinal", "1"]
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(ValueError, match="digest"):
        reader.main()


@pytest.mark.parametrize("location,value", [
    (("partitions", 0, "first"), 1.0),
    (("partitions", 0, "index"), False),
    (("partitions", 0, "historical_rows", 0, "eligible"), 1),
    (("covered_occurrences",), True),
    (("limits", "formal_queue_A_B_assigned"), 0),
    (("counts", reader.WITH), 1.0),
    (("source_groups", "example", "eligible"), True),
])
def test_readback_rejects_json_numeric_type_substitution(tmp_path, location, value):
    blob = zlib.compress(b"\x01")
    (tmp_path / "bits").write_bytes(blob)
    shard = {"index": 0, "first": 1, "last": 1, "file": "bits", "eligible": 1, "excluded": 0,
             "sha256": reader.sha(blob), "bitmap_sha256": reader.sha(b"\x01")}
    scope = {"partitions": [shard], "release_manifest_sha256": verify.SOURCE_SHA, "edge_member_sha256": verify.MEMBER_SHA}
    row_sha = reader.sha(b"row")
    oid = verify.occurrence_id(manifest_sha256=verify.SOURCE_SHA, member_sha256=verify.MEMBER_SHA,
                               member="merged-kg_edges.tsv", row_sha256=row_sha, row_number=1)
    witness = {"ordinal": 1, "eligible": True, "row_sha256": row_sha, "occurrence_id": oid,
               "eligibility_bitmap_sha256": shard["bitmap_sha256"]}
    groups = {"example": {"eligible": 1}}
    history = {"rows": [witness] + [{"ordinal": i} for i in range(2, 601)],
               "groups": groups, "historical_attestation": {"cutoff": writer.CUTOFF}}
    part = writer.partition(shard, blob, [witness])
    valid = {"phase": "canary", "cutoff": writer.CUTOFF, "format": "edgemech-precutoff-evidence-partition/v1",
             "limits": reader.LIMITS, "scope_sha256": writer.SCOPE, "historical_evidence_sha256": writer.HISTORY,
             "source_groups": groups, "partitions": [part], "counts": part["counts"], "covered_occurrences": 1,
             "release_manifest_sha256": verify.SOURCE_SHA, "edge_member_sha256": verify.MEMBER_SHA}
    assert verify.examine(valid, scope, history, tmp_path, "canary")["release_occurrences"] == 1
    candidate = copy.deepcopy(valid)
    parent = candidate
    for component in location[:-1]:
        parent = parent[component]
    parent[location[-1]] = value
    with pytest.raises(ValueError):
        verify.examine(candidate, scope, history, tmp_path, "canary")

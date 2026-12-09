"""Protect September MetaTraits file evidence and the species-only selection (#333/#342)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from attest_september_metatraits_inputs_20261209 import (
    configured_inputs,
    log_evidence,
    rank_evidence,
    verify_private_output,
)
from replay_bacdive_shape_pilot_20261209 import sha

NAME = "ncbi_species_summary.jsonl.gz"
ROWS = {"nodes": 23, "edges": 83}
START = "[transform] metatraits: starting"
DONE = "[transform] metatraits: done — nodes.tsv: 23 rows; edges.tsv: 83 rows"
COUNT = f"  Counting items in {NAME}..."
SPLIT = "  Splitting 10 items into 2 chunks (~5 items each)..."
LOG = [START, "  Using parallel chunked processing (splitting 1 file across auto workers)",
       COUNT, SPLIT, "  Merge complete.", DONE]


def read_log(lines):
    return log_evidence("\n".join(lines).encode(), "metatraits", NAME, ROWS)


def test_evidence_is_scoped_to_the_original_transform():
    other = ["[transform] other: starting", "  Counting items in other.jsonl...", SPLIT,
             "[transform] other: done"]
    assert read_log(other + LOG)["count_line"] == 7
    assert read_log(LOG)["nonblank_input_items"] == 10
    with pytest.raises(ValueError):
        read_log([COUNT, SPLIT, *[s for s in LOG if s not in (COUNT, SPLIT)]])


@pytest.mark.parametrize("replacement", [
    [COUNT, SPLIT, COUNT, SPLIT], ["  Counting items in ncbi_genus_summary.jsonl.gz...", SPLIT],
    [COUNT], [COUNT, SPLIT.replace("10 items", "0 items")],
])
def test_log_requires_one_species_count_and_its_own_split(replacement):
    with pytest.raises(ValueError):
        read_log([*LOG[:2], *replacement, *LOG[4:]])


def test_species_readback_is_required_but_guarded_other_ranks_are_only_inventory(tmp_path):
    base = tmp_path / "data/raw"
    base.mkdir(parents=True)
    original = Path("/historical/data/raw")
    (base / NAME).write_bytes(b"one historical source")
    snapshot = {}
    for rank in ("species", "genus", "family"):
        name = f"ncbi_{rank}_summary.jsonl.gz"
        snapshot[name] = {"resolved": str(original / name), "sha256": sha(b"one historical source"),
                          "bytes": 21}
    ranks = rank_evidence(tmp_path, original, snapshot, "ncbi", [NAME])
    assert [ranks[r]["extent"] for r in ("species", "genus", "family")] == [
        "logged_species_input", "raw_snapshot_only", "raw_snapshot_only"]
    (base / NAME).write_bytes(b"one different source!")
    with pytest.raises(ValueError, match="differs"):
        rank_evidence(tmp_path, original, snapshot, "ncbi", [NAME])


def test_comments_cannot_turn_rank_inventory_into_an_input():
    blob = b"FILES = ['gtdb_species_summary.jsonl.gz',\n#'gtdb_family_summary.jsonl.gz'\n]"
    assert configured_inputs(blob, "FILES") == ["gtdb_species_summary.jsonl.gz"]


def test_same_bytes_on_a_replaced_inode_fail_private_verification(tmp_path, monkeypatch):
    output, replacement = (tmp_path / name for name in ("proof", "replacement"))
    for path in (output, replacement):
        path.write_bytes(b"same")
        path.chmod(0o600)
    original_lstat = Path.lstat

    def swap_at_final_check(path):
        replacement.replace(output)
        return original_lstat(path)

    monkeypatch.setattr(Path, "lstat", swap_at_final_check)
    with pytest.raises(ValueError, match="changed during readback"):
        verify_private_output(output, b"same")


def test_readback_checks_private_mode_and_rejects_links(tmp_path):
    output = tmp_path / "proof"
    output.write_bytes(b"same")
    output.chmod(0o644)
    with pytest.raises(ValueError, match="0600"):
        verify_private_output(output, b"same")
    output.chmod(0o600)
    link = tmp_path / "link"
    link.symlink_to(output)
    with pytest.raises(OSError):
        verify_private_output(link, b"same")

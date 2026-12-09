"""Protect the September BacDive build's input and terminal admission interpretation."""
import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from verify_september_bacdive_build_input_20261209 import (
    RAW,
    RAW_BYTES,
    RAW_NAME,
    check_admission,
    input_guard,
)


def guards():
    snapshot = {"scientific": {RAW_NAME: {"bytes": RAW_BYTES, "sha256": RAW,
                                          "resolved": "/work/data/raw/" + RAW_NAME}}}
    command = {"cwd": "/work", "argv": ["poetry", "run", "kg", "transform", "-i", "data/raw", "-o",
                                        "data/transformed", "-s", "bacdive"], "exit_code": 0,
               "process_group_settled": True}
    run = {"commands": [command], "scientific_raw_and_code_unchanged": True}
    return snapshot, copy.deepcopy(snapshot), run, {"raw_input_directory": "/work/data/raw", "source": "bacdive"}


def test_reopened_raw_agrees_with_terminal_input_root():
    assert input_guard(*guards()) == Path("/work")


def test_success_marker_does_not_supersede_different_snapshot():
    before, after, run, final = guards()
    after["scientific"][RAW_NAME]["sha256"] = "x"
    with pytest.raises(ValueError, match="maps changed"):
        input_guard(before, after, run, final)


@pytest.mark.parametrize("replacement", ["data/other", "different-producer"])
def test_matching_hash_alone_cannot_supply_source_or_command_root(replacement):
    before, after, run, final = guards()
    argv = run["commands"][0]["argv"]
    argv[argv.index("data/raw" if replacement == "data/other" else "bacdive")] = replacement
    with pytest.raises(ValueError, match="Command"):
        input_guard(before, after, run, final)


@pytest.mark.parametrize("moment", ["admission_before", "admission_after"])
def test_merge_binds_each_terminal_member_at_both_boundaries(moment):
    identity = {"bytes": 14, "sha256": "test"}
    identities = {"/root/data/transformed/bacdive/edges.tsv": identity}
    envelope = {"guards_unchanged": True,
                "admission_before": {"identities": copy.deepcopy(identities)},
                "admission_after": {"identities": copy.deepcopy(identities)}}
    check_admission(envelope, Path("/root"), {"edges.tsv": identity})
    envelope[moment]["identities"]["/root/data/transformed/bacdive/edges.tsv"]["bytes"] += 1
    with pytest.raises(ValueError, match="Admission differs"):
        check_admission(envelope, Path("/root"), {"edges.tsv": identity})


def test_separate_freshness_diagnostic_is_not_the_transform_command():
    before, after, run, final = guards()
    run["commands"].append({"argv": ["poetry", "run", "python", "check-freshness.py"], "exit_code": 1})
    assert input_guard(before, after, run, final) == Path("/work")
    run["commands"].append(run["commands"][0])
    with pytest.raises(ValueError):
        input_guard(before, after, run, final)

"""Synthetic source-roster and serialized-receipt controls, 2026-12-12."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from enroll_one_public_ordinary_20261211 import (  # noqa: E402
    check_qualified_start,
    public_readback,
    qualified_file_roster,
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize("change", [None, "start_disagrees", "after_completion", "before_reservation"])
def test_start_is_the_same_observation_and_follows_reservation(change):
    prefix = "2026-01-01T00:00:"
    start, header = prefix + "05.450Z", prefix + "08.417Z"
    case = {"reservation_utc": prefix + "02Z", "scientific_startup_chronology": {
        "native_task_started_utc": start, "preacceptance_release_header_result_utc": header}}
    clocks = {"native_task_started_utc": start, "preacceptance_release_header_result_utc": header,
              "native_task_complete_utc": prefix + "10.234Z"}
    if change == "start_disagrees":
        case["scientific_startup_chronology"]["native_task_started_utc"] = prefix + "04.000Z"
    elif change == "after_completion":
        clocks["native_task_started_utc"] = case["scientific_startup_chronology"]["native_task_started_utc"] = prefix + "11Z"
    elif change == "before_reservation":
        case["reservation_utc"] = prefix + "06Z"
    if change:
        with pytest.raises(ValueError):
            check_qualified_start(case, clocks)
    else:
        check_qualified_start(case, clocks)


def test_embedded_readback_preserves_original_bytes():
    sample = {"value": "é", "parts": 1}
    encoded = '{\n  "value": "é",\n  "parts": 1\n}\n'.encode()
    receipt = {"sha256": digest(encoded), "bytes": len(encoded)}
    public_readback(sample, receipt)
    with pytest.raises(ValueError):
        public_readback(dict(reversed(sample.items())), receipt)
    with pytest.raises(ValueError):
        public_readback(sample, dict(receipt, bytes=float(len(encoded))))


@pytest.mark.parametrize("changed", [None, "runtime", "source", "manifest", "wrapper", "size"])
def test_both_reader_rosters_match_the_whole_source_manifest(changed):
    header, raw = b"id\n", b"5\n"
    token = digest(header + raw)
    item = {"sha256": token, "bytes": len(header + raw)}
    files = {"edge.tsv": item}
    case = {"neutral_manifest_sha256": digest(f"{token}  neutral/edge.tsv\n".encode()),
            "neutral_release_file_sha256": token}
    src = {"source_pins": [dict(item, basename="edge.tsv")]}
    runtime = {"input_sha256": {"edge.tsv": token}}
    if changed == "runtime":
        runtime["input_sha256"]["edge.tsv"] = "b" * 64
    elif changed == "source":
        src["source_pins"][0]["bytes"] += 1
    elif changed == "manifest":
        case["neutral_manifest_sha256"] = "b" * 64
    elif changed == "wrapper":
        raw = b"6\n"
    elif changed == "size":
        files["edge.tsv"]["bytes"] = float(len(header + raw))
    if changed:
        with pytest.raises(ValueError):
            qualified_file_roster(files, src, runtime, case, "edge.tsv", header, raw)
    else:
        assert qualified_file_roster(files, src, runtime, case, "edge.tsv", header, raw) == len(header + raw)

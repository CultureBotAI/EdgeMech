"""Synthetic source-roster and serialized-receipt controls, 2026-12-12."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from enroll_one_public_ordinary_20261211 import public_readback, qualified_file_roster  # noqa: E402


def digest(data):
    return hashlib.sha256(data).hexdigest()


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

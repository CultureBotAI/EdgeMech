"""Guard the physical identity keys for the Task105 source-coverage join."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from extend_source_coverage_730_20261211 import triples


def test_row_digest_collision_across_two_identifiers_refused():
    data = b"1\tu1\tsha1\tauthored\n2\tu2\tsha2\thistorical_only\n"
    assert triples(data)[("2", "u2", "sha2")] == "historical_only"
    with pytest.raises(ValueError, match="Duplicate identity"):
        triples(data.replace(b"sha2", b"sha1"))

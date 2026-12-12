"""Exercise source-only counting and pre-existing pilot validation for the residual family."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from count_residual_catalogue_source_citations_20261212 import (
    KNOWN_ITEM_FIELDS,
    item_schema,
    producer_matches,
    read_pilot,
    state,
)


def test_native_schema_counts_explicit_and_nested_fields():
    baseline = dict.fromkeys(KNOWN_ITEM_FIELDS)
    counts = item_schema([baseline, {**baseline, "reference": "fixture"}, {"notes": [{"id": 1}]}])
    assert counts == {
        "inspected": 3,
        "matches_six_declared_fields": 1,
        "with_citation_named_key": 1,
        "with_nested_container": 1,
    }


def test_producer_match_requires_exact_member_bytes_and_preserves_multiplicity(tmp_path):
    header = b"subject\tpredicate\tobject\n"
    line = b"one\tMETPO:2000517\tother\n"
    distinct = line.replace(b"other", b"alternative")
    member = header + line * 2 + distinct
    path = tmp_path / "member"
    path.write_bytes(member)
    wanted = {hashlib.sha256(x).digest() for x in (line, distinct)}
    matches = producer_matches(
        path, hashlib.sha256(member).hexdigest(), header.rstrip().split(b"\t"), wanted
    )
    assert sorted(state(x) for x in matches.values()) == ["multiple", "one"]
    assert matches[hashlib.sha256(line.rstrip()).digest()] == 0
    with pytest.raises(ValueError, match="Producer changed"):
        producer_matches(path, "0" * 64, header.rstrip().split(b"\t"), wanted)


def test_invalid_private_pilot_and_symlink_rejected(tmp_path):
    path = tmp_path / "pilot"
    path.write_bytes(b"{}")
    path.chmod(0o600)
    with pytest.raises(ValueError, match="bytes differ"):
        read_pilot(path)
    symlink = tmp_path / "link"
    symlink.symlink_to(path)
    with pytest.raises(OSError):
        read_pilot(symlink)

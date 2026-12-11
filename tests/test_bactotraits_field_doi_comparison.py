"""Reject a record-context-only classification when its source items contain a DOI."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from compare_bactotraits_field_dois_728_20261211 import project  # noqa: E402


def test_record_only_requires_empty_reference_item_dois():
    doi = "10.1234/example"
    row = dict(
        ordinal=1,
        scope_disposition="eligible",
        field_typed_keys=[],
        record_typed_keys=[doi],
        field_references=[{"typed_keys": [doi]}],
    )
    with pytest.raises(ValueError, match="Field links differ"):
        project({"rows": [row]}, {doi: {}}, {})

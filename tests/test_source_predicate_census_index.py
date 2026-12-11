"""Check that an index contributes at most one recognized enrollment per original."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from review_source_predicate_coverage_20261211 import enrollment  # noqa: E402


@pytest.mark.parametrize("roles", [["authored", "authored"], ["not_a_census_role"]])
def test_invalid_index_cannot_contribute_reviews(tmp_path, roles):
    path = tmp_path / "index.json"
    rows = [{"ordinal": 1, "census_role": role} for role in roles]
    data = json.dumps({"originals": rows}).encode()
    path.write_bytes(data)
    with pytest.raises(ValueError, match="enrollment|census role"):
        enrollment(path, hashlib.sha256(data).hexdigest())

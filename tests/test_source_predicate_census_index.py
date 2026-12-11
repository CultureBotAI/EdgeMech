"""Check that an index contributes at most one recognized enrollment per original."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from review_source_predicate_coverage_20261211 import enrollment  # noqa: E402


def load_index(tmp_path, document):
    path = tmp_path / "index.json"
    data = json.dumps(document).encode()
    path.write_bytes(data)
    return enrollment(path, hashlib.sha256(data).hexdigest())[0]


@pytest.mark.parametrize("roles", [["authored", "authored"], ["not_a_census_role"]])
def test_invalid_index_cannot_contribute_reviews(tmp_path, roles):
    rows = [{"ordinal": 1, "census_role": role} for role in roles]
    with pytest.raises(ValueError, match="enrollment|census role"):
        load_index(tmp_path, {"originals": rows})


@pytest.mark.parametrize("ordinal", [1.0, True, 0, -1])
def test_ordinals_are_positive_json_integers(tmp_path, ordinal):
    with pytest.raises(ValueError, match="positive integer ordinal"):
        load_index(tmp_path, {"originals": [{"ordinal": ordinal, "census_role": "authored"}]})


@pytest.mark.parametrize("key", ["addition", "additions"])
def test_additional_enrollment_agrees_with_original(tmp_path, key):
    row = {"ordinal": 4, "census_role": "authored"}
    addition = {"entry": row}
    document = {"originals": [row], key: [addition] if key == "additions" else addition}
    assert load_index(tmp_path, document)[4]["role"] == "authored"
    addition["entry"] = dict(row, census_role="historical_only")
    with pytest.raises(ValueError, match="Addition differs"):
        load_index(tmp_path, document)

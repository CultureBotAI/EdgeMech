"""Exercise duplicate identities both within Task93 and across the predecessor boundary."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from extend_ordinary_census_task93_20261211 import check_identities  # noqa: E402


@pytest.mark.parametrize("field", ["ordinal", "occurrence_id", "row_sha256"])
@pytest.mark.parametrize("crosses_boundary", [False, True])
def test_rejects_each_type_of_repeated_identity(field, crosses_boundary):
    old = dict(ordinal=1, occurrence_id="a", row_sha256="x")
    new = dict(ordinal=2, occurrence_id="b", row_sha256="y")
    duplicate = dict(ordinal=3, occurrence_id="c", row_sha256="z")
    check_identities([old], [new, duplicate])
    duplicate[field] = (old if crosses_boundary else new)[field]
    with pytest.raises(ValueError, match=f"Repeated census {field}"):
        check_identities([old], [new, duplicate])

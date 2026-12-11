"""The full two-case extension pins releases and checks uniqueness of all identity columns."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from append_task105_citation_indexes_20261211 import physical_roles


def test_distinct_occurrences_must_also_have_distinct_release_hashes():
    rows = [f"{i}\tocc-{i}\trow-{i}\tauthored\n" for i in range(730)]
    assert len(physical_roles("".join(rows).encode())) == 730
    rows[-1] = rows[-1].replace("row-729", "row-728")
    with pytest.raises(ValueError, match="uniqueness"):
        physical_roles("".join(rows).encode())

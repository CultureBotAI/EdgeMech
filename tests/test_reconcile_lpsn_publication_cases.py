"""Check that a shared work cannot stand in for a separate physical publication edge."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
from reconcile_lpsn_publication_cases_20261211 import digest, reconcile  # noqa: E402


def test_census_matches_all_three_identity_fields():
    raw = b"lpsn:9\tbiolink:close_match\tPMID:31339481\tskos:closeMatch\tinfores:lpsn\n"
    identity = {"ordinal": 41, "occurrence_id": "i", "row_sha256": digest(raw), "scope_disposition": "eligible"}
    assert reconcile(identity, raw, {})["census_role"] is None
    census = {41: ("i", digest(raw), "reported_only")}
    assert reconcile(identity, raw, census)["census_role"] == "reported_only"
    with pytest.raises(ValueError, match="Census identity conflict"):
        reconcile(identity, raw, {41: ("j", digest(raw), "authored")})
    with pytest.raises(ValueError, match="Physical source row digest"):
        reconcile(identity, raw.rstrip(), census)

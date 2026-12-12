"""Check the census identity used by the local selected-work comparison."""

import hashlib
import json
import runpy
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/adhoc/compare_bacdive_work_selection_20261212.py"


def test_groups_require_their_full_census(tmp_path):
    load_census = runpy.run_path(str(SCRIPT))["census_at_cutoff"]
    path = tmp_path / "census.json"
    row = {"ordinal": 1, "occurrence_id": "one", "row_sha256": "row", "census_role": "authored"}
    path.write_text(json.dumps({"originals": [row]}))
    coverage = {
        "phase": "full", "census_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "totals": {"documented_or_reported": 1},
    }
    assert load_census(path, coverage) == {1: ("one", "row", "authored")}
    with pytest.raises(ValueError, match="full, exact"):
        load_census(path, {**coverage, "phase": "pilot"})
    row["ordinal"] = 2
    path.write_text(json.dumps({"originals": [row]}))
    with pytest.raises(ValueError, match="full, exact"):
        load_census(path, coverage)

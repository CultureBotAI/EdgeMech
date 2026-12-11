"""Distinguish a dated field reference from another bibliography item on the same record."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import check_bacdive_2000002_references_20261211 as audit  # noqa: E402


def test_dated_doi_must_belong_to_the_resolved_field_item():
    ref, other = "/7/Reference/2", "/7/Reference/3"
    record = {"record_index": 7, "citation_items": {ref: {"dois": [["p", "doi:a", "doi:a"]]},
                                                    other: {"dois": [["q", "doi:b", "doi:b"]]}}}
    row = {"ordinal": 4, "row_sha256": "digest", "occurrence_id": "urn",
           "candidates": [{"source": "entry", "position": [1, 3, 2],
                           "reference_bindings": [{"reference_id": "9", "candidate_items": [ref]}]}]}
    field = "/7/Physiology and metabolism/metabolite utilization/3"
    prefix = ["4", "urn", "digest", "utilization", field, ref, "9"]
    audit.check_binding(record, row, prefix + ["doi:a", "doi:a"])
    with pytest.raises(ValueError, match="field, item or DOI"):
        audit.check_binding(record, row, prefix + ["doi:b", "doi:b"])

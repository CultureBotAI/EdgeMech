"""Exercise the residual citation intersection on neutral source metadata."""
import gzip
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
import intersect_activity_residual_dois_20261211 as audit  # noqa: E402


@pytest.mark.parametrize("second_has_key", [True, False])
def test_alternative_parents_and_independent_record_bibliography(second_has_key):
    key = "any-key"
    items = {
        "r": {"role": "reference_doi", "dois": [["r/doi", key, key]]},
        "b": {"role": "bibliography_doi", "dois": [["b/doi", key, key]]},
        "r2": {"role": "reference_doi", "dois": []},
    }
    binding = [{"candidate_items": ["r"]}]
    first = dict(source="entry", position=[0, 0, 2], doi=[key], reference_bindings=binding)
    second = dict(first, position=[0, 1, 2], doi=[key] if second_has_key else [],
                  reference_bindings=binding if second_has_key else [{"candidate_items": ["r2"]}])
    row = dict(ordinal=2, occurrence_id="case", row_sha256="row", source_class="multiple_entry",
               candidates=[first, second])
    record = dict(record_index=2, citation_items=items, originals=[row])
    control = dict(row, record_index=2, key=key, source=first["source"],
                   position=first["position"], reference_bindings=binding)
    data = gzip.compress(audit.encode(record))
    result = audit.measure(data, {key: "article"}, {2: ("case", "row")}, control, False)
    counts = result["per_key"][key]
    assert counts["bibliography_doi"] == counts["reference_doi"] == counts["multiple_any"] == 1
    assert counts["unique_candidate"] == counts["record_only"] == 0
    assert counts["multiple_all"] == int(second_has_key)
    assert counts["multiple_some"] == int(not second_has_key)
    assert result["totals"]["overlap_with_prior"] == 1
    assert len(result["originals"]) == 1


def test_unrelated_reference_cannot_supply_a_field_identifier():
    row = {"candidates": [{"doi": ["k"], "reference_bindings": [{"candidate_items": ["missing"]}]}]}
    items = {"sibling": {"role": "reference_doi", "dois": [["sibling/doi", "k", "k"]]}}
    assert audit.record_keys(items, {"k"})["reference_doi"] == {"k"}
    with pytest.raises(ValueError, match="own reference item"):
        audit.field_matches(row, items, {"k"})

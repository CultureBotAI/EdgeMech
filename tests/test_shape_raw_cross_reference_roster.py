"""The bibliography audit distinguishes citation keys, occurrences and evidence routes."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from verify_shape_raw_cross_reference_roster_20261209 import count


def test_keys_and_occurrence_pairs_use_distinct_denominators_and_typed_sources():
    def row(number, doi, raw=None, state="unique_target", role="reference_doi"):
        links = []
        if raw:
            links.append({"state": state, "targets": [{"doi_leads": [{"role": role, "normalized_doi": raw}]}]})
        return {"row_number": number, "computed_original_article_doi": doi, "raw_cross_references_by_compiler_owner": {"r": links}}

    rows = [row(1, "a"), row(2, None, "a"), row(3, None, "b"), row(4, None, "b"),
            row(5, None, "c"), row(6, None, "d", "ambiguous_target"), row(7, None, "e", role="record_doi")]
    direct = [{"row_number": 3, "normalized_doi": "b"}, {"row_number": 8, "normalized_doi": "a"}]
    counts, novel = count(rows, direct)
    assert counts["raw_only_occurrences"] == counts["raw_only_pairs"] == 4
    assert counts["raw_only_doi_keys"] == 3
    assert counts["absent_from_computed_dois"] == 2
    assert counts["absent_from_direct_dois"] == 1
    assert counts["extra_pairs_over_direct_pairs"] == 3
    assert counts["already_attached_directly_to_same_row"] == 1
    assert counts["union_of_all_three_doi_rosters"] == 3
    assert novel == [(5, "c")]

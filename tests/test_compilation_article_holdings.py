"""Check citation, bibliography and measured-library scope in the compilation join."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import compare_compilation_article_holdings_20261210 as join  # noqa: E402

DOI = "10.1234/example"
BODY = {"kind": "pdf", "size_bytes": 100, "record_sha256": "a" * 64, "object_sha256": "b" * 64}


def example():
    return {"ordinal": 1, "occurrence_id": join.OID_PREFIX + "f" * 64, "row_sha256": "a" * 64,
            "article_doi": DOI, "dataset_row": 5, "dataset_article_cell": "DOI: " + DOI.upper(),
            "field_pointers": ["/14/field"], "family": "shape", "tier": "strict", "bibliography": "present"}


def test_exact_physical_article_column_and_record_binding():
    rows = [example()]
    join.validate_rows(rows, {"shape": 1}, {5: "DOI: " + DOI.upper()})
    assert rows[0]["raw_record_index"] == 14
    with pytest.raises(ValueError, match="Native article"):
        join.validate_rows(rows, {"shape": 1}, {5: "10.1234/other"})
    rows[0]["field_pointers"].append("/15/field")
    with pytest.raises(ValueError, match="cross raw"):
        join.validate_rows(rows, {"shape": 1}, {5: "DOI: " + DOI.upper()})


def test_out_of_roster_differs_from_a_measured_empty_host():
    resources = {"resources": {DOI: {"m1": [BODY], "m5": [{"kind": "abstract"}]}}}
    assert join.match_holdings(DOI, set(), resources) == {"status": "outside_measured_roster", "body_records": None}
    assert join.match_holdings(DOI, {DOI}, resources) == {
        "status": "m1", "body_records": {"m1": [BODY], "m5": []}}
    assert join.match_holdings("unheld", {"unheld"}, resources)["status"] == "measured_no_body"


def test_independent_bibliography_is_keyed_by_the_original_record_and_exact_article():
    row = example() | {"raw_record_index": 14}
    with pytest.raises(ValueError, match="bibliography evidence"):
        join.result([row], {DOI}, {"resources": {}}, {(15, DOI): ["/15/bibliography"]}, {})
    result = join.result([row | {"bibliography": "unassessed"}], {DOI}, {"resources": {}},
                         {(14, DOI): ["/14/literature/DOI"]}, {})
    assert result["originals"][0]["bibliography_verified"] == "present"
    assert result["originals"][0]["availability"] == "measured_no_body"


def test_separate_source_tiers_do_not_promote_a_structure_to_a_strict_lead():
    rows = [example() | {"tier": tier, "availability": "m1", "bibliography_verified": "present"}
            for tier in ("strict", "named_movement_mode", "structure_only")]
    assert {tier: summary["originals"] for tier, summary in join.summarize(rows).items()} == {
        "strict": 1, "named_movement_mode": 1, "structure_only": 1}


def test_native_rows_follow_the_quoted_tabular_record_order():
    table = b'trait\tarticle doi\r"two\nlines"\t10.1234/first\rshape\t10.1234/second\r'
    assert join.native_article_cells(table) == {1: "10.1234/first", 2: "10.1234/second"}

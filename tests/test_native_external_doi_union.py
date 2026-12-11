"""Exercise DOI membership, separate citation counts, and external holdings scope."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import export_native_external_doi_union_20261211 as union  # noqa: E402


def native_item(source_role="bibliography", reported="10.1/x"):
    return {
        "pmid": "19",
        "med_status": "one_reported_doi",
        "source_role": source_role,
        "unambiguous_med_doi": "10.1/x",
        "med_results_by_page_sha256": {"page": {"reported_doi": reported}},
        "prior_external": [],
    }


def test_overlap_preserves_both_source_routes():
    pair = {"19": {"doi": "10.1/x", "attribution": "MED"}}
    counts, sources = union.attribution_rows([native_item(), native_item("reference")], pair)
    row = union.project("10.1/x", {"10.1/x": (3, 4)}, counts, sources, {})
    assert row[:10] == ("10.1/x", "both", 3, 4, 1, 1, "19", "MED", "one_reported_doi", "10.1/x")
    assert row[10:] == (0, 0, 0, 0, 0, 0)


def test_external_correction_and_unknown_host_coverage():
    pair = {"19": {"doi": "10.1/x", "attribution": "journal_header"}}
    item = native_item(reported="/x")
    item.update(med_status="malformed_reported_doi", unambiguous_med_doi=None)
    counts, sources = union.attribution_rows([item], pair)
    row = union.project("10.1/x", {}, counts, sources, {})
    assert row[:10] == (
        "10.1/x",
        "external_only",
        0,
        0,
        0,
        1,
        "19",
        "SciELO",
        "malformed_reported_doi",
        "/x",
    )
    assert row[10:] == (0, 0, 0, "NA", "NA", "NA")


def test_inconsistent_sources_cannot_share_a_work():
    pair = {"19": {"doi": "10.1/x", "attribution": "MED"}}
    items = [native_item(), native_item(reported="10.1/y")]
    with pytest.raises(ValueError, match="Conflicting work identities"):
        union.attribution_rows(items, pair)


def test_native_body_and_abstract_are_independent_flags():
    row = union.project(
        "a", {"a": (1, 0)}, {}, {}, {"a": {"m1": [{"kind": "abstract"}], "m5": [{"kind": "pdf"}]}}
    )
    assert row == ("a", "literal_only", 1, 0, 0, 0, "", "", "", "", 1, 1, 0, 1, 0, 1)

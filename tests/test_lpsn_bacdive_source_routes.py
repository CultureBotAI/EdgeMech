"""Check the many-to-many identifier join and the scope of literal matches."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts" / "adhoc"))
import lpsn_bacdive_source_routes_20261211 as routes  # noqa: E402


def test_literal_and_med_routes_keep_distinct_originals_and_exception_roles():
    citations = {
        "10.1/a": {"group": "historical_med_match", "raw_mention_counts": {"bibliography": 2},
                   "pairs": [{"pmid": "1", "status": "EXACT_ABSTRACT"}, {"pmid": "2", "status": "EXACT_NO_ABSTRACT"}]},
        "10.1/b": {"group": "historical_med_match", "raw_mention_counts": {"reference": 1},
                   "pairs": [{"pmid": "1", "status": "EXACT_NO_ABSTRACT"}]},
        "10.1/c": {"group": "historical_med_exception", "raw_mention_counts": {"bibliography": 1},
                   "exception": {"trusted_pmid": "3", "work": "10.1/d"}},
    }
    endpoints = ["DOI:10.1/A", "PMID:1", "pmid:2", "PMID:3", "doi:10.1/c", "doi:10.1/d"]
    originals = [{"ordinal": n, "occurrence_id": f"id{n}", "row_sha256": f"digest{n}", "taxon": "lpsn:t",
                  "publication": endpoint} for n, endpoint in enumerate(endpoints, start=1)]
    result = routes.report(originals, citations, routes.index_pmids(citations))
    assert result["summary"]["by_route"] == {
        "literal_doi": 2, "matched_med_pair": 2, "no_matched_med_pair": 1, "no_literal_doi_match": 1}
    assert result["summary"]["multiple_key_originals"] == 1
    assert result["summary"]["distinct_matched_literal_doi_keys"] == 3
    papers = result["originals"][1]["bindings"]
    assert [(p["literal_doi"], p["med_pair_status"]) for p in papers] == [
        ("10.1/a", "EXACT_ABSTRACT"), ("10.1/b", "EXACT_NO_ABSTRACT")]
    assert result["originals"][0]["ordinal"] != result["originals"][1]["ordinal"]

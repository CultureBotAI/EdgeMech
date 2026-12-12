import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from append_publisher_issue_doi_v10_20261212 import (  # noqa: E402
    DOI,
    PMID,
    POINTERS,
    WORK,
    chosen_rows,
    new_work,
    validate_observation,
)


def rows():
    return [{"pmid": PMID, "record_pointer": "/" + p.split("/")[1], "item_pointer": p,
             "native_role": "bibliography", "pubmed_response_sha256": "c" * 64, "v9_confirmed_doi": "",
             "pubmed_status": "no_typed_doi", "med_status": "med_without_reported_doi",
             "openalex_status": "no_doi", "disposition": "no_doi"} for p in POINTERS]


def test_only_the_exact_unresolved_four_bibliography_positions_are_bound():
    assert set(chosen_rows(rows(), "c" * 64)) == set(POINTERS)
    for change in ({"record_pointer": "/55"}, {"native_role": "reference"},
                   {"pubmed_response_sha256": "e" * 64}, {"v9_confirmed_doi": DOI}):
        original = rows()
        original[2].update(change)
        with pytest.raises(ValueError):
            chosen_rows(original, "c" * 64)
    with pytest.raises(ValueError):
        chosen_rows(rows()[:-1], "c" * 64)


def test_new_work_preserves_distinct_externally_confirmed_and_resident_fields():
    row = dict(zip(WORK, new_work("a" * 64, "2026-12-12T02:36:02Z"), strict=True))
    assert row["doi"] == DOI and row["journal_issue_pmid"] == PMID
    assert row["literal_bibliography_mentions"] == "0" and row["journal_issue_bibliography_items"] == "4"
    assert row["m1_held"] == "0" and row["m5_held"] == "NA"


def test_crossref_candidate_alone_is_insufficient_for_a_new_publisher_decision():
    with pytest.raises(ValueError):
        validate_observation({"schema": "crossref-candidate"}, [], {})


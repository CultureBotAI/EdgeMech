"""Check that independent serial identity evidence can only extend its own unresolved native row."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from append_serial_corroborated_article_20261211 import V7_WORK, extend_item, new_work  # noqa: E402

DECISION = {"pmid": "123", "doi": "10.1000/example", "spelling": "10.1000/EXAMPLE", "nlm_id": "007",
            "role": "primary_article", "pubmed_sha256": "a" * 64, "crossref_sha256": "b" * 64,
            "openalex_sha256": "e" * 64, "openalex_work": "https://openalex.org/W1"}
PTR = "/2/External links/literature/0"
ITEM = {"record_pointer": "/2", "item_pointer": PTR, "pmid": "123", "native_role": "bibliography",
        "med_status": "med_without_reported_doi", "pubmed_status": "no_typed_doi",
        "pubmed_response_sha256": "a" * 64, "evidence_sha256": "b" * 64, "openalex_status": "same_work_doi",
        "openalex_page_sha256": "e" * 64, "openalex_work": "https://openalex.org/W1",
        "openalex_candidate_doi": DECISION["doi"], "disposition": "unresolved_bibliographic_discrepancy",
        "v7_confirmed_doi": ""}


@pytest.mark.parametrize("changed", [{"pmid": "124"}, {"record_pointer": "/3"}, {"native_role": "reference"},
                                     {"v7_confirmed_doi": "prior"}, {"evidence_sha256": "c" * 64}])
def test_assignment_requires_the_exact_native_owner_and_source(changed):
    row = extend_item(ITEM, DECISION, PTR, "d" * 64)
    assert row[-4:] == ["10.1000/EXAMPLE", "007", "d" * 64, DECISION["doi"]]
    with pytest.raises(ValueError):
        extend_item(ITEM | changed, DECISION, PTR, "d" * 64)


def test_two_item_work_grows_only_in_count():
    pilot = new_work(DECISION, 1, set())
    full = new_work(DECISION, 2, set())
    assert pilot[:-1] == full[:-1]
    assert [pilot[-1], full[-1]] == ["1", "2"]
    assert full[V7_WORK.index("m1_held")] == "0" and full[V7_WORK.index("m5_held")] == "NA"
    with pytest.raises(ValueError):
        new_work(DECISION, 2, {"pmid:123"})

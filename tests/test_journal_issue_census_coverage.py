import json
import sys
from hashlib import sha256
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from join_portable_doi_census_20261211 import journal_issue_assignments  # noqa: E402


def test_journal_observation_distinguishes_one_work_from_four_owned_positions():
    pmid, doi = "40", "10.1000/issue"
    pointers = [f"/{i}/External links/literature/0" for i in range(4)]
    note = {"pmid": pmid, "doi": doi, "schema": "edgemech-bibliographic-identity-observation/v1",
            "disposition": "confirmed_external_bibliography_work_identity", "native_role": "bibliography",
            "pubmed": {"pmid": pmid, "member_sha256": "a" * 64, "typed_doi": []}, "publisher": {"doi": doi},
            "crossref": {"doi": doi, "member_sha256": "b" * 64}, "native_item_pointers": pointers}
    raw = json.dumps(note).encode()
    pin = sha256(raw).hexdigest()
    item = {"v9_confirmed_doi": "", "v10_confirmed_doi": doi, "pmid": pmid, "native_role": "bibliography",
            "journal_issue_registered_doi": doi, "journal_issue_role": "externally_attributed_journal_article_doi",
            "journal_issue_source_sha256": pin, "journal_issue_crossref_response_sha256": "b" * 64}
    work = {"journal_issue_pmid": pmid, "doi": doi, "journal_issue_source_sha256": pin,
            "journal_issue_bibliography_items": "4"}
    items = {p: dict(item) for p in pointers}
    assert journal_issue_assignments(raw, items, [work], pin) == dict.fromkeys(pointers, doi)
    with pytest.raises(ValueError):
        journal_issue_assignments(raw, items, [dict(work, journal_issue_bibliography_items="1")], pin)
    with pytest.raises(ValueError):
        journal_issue_assignments(raw + b" ", items, [work], pin)
    for pubmed in ({"pmid": pmid, "member_sha256": "a" * 64},
                   dict(note["pubmed"], typed_doi=["10.1000/other"])):
        other = json.dumps(dict(note, pubmed=pubmed)).encode()
        other_sha = sha256(other).hexdigest()
        rebound = {p: dict(row, journal_issue_source_sha256=other_sha) for p, row in items.items()}
        with pytest.raises(ValueError):
            journal_issue_assignments(other, rebound, [dict(work, journal_issue_source_sha256=other_sha)], other_sha)
    items[pointers[0]]["native_role"] = "reference"
    with pytest.raises(ValueError):
        journal_issue_assignments(raw, items, [work], pin)


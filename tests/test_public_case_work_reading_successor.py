"""Synthetic same-case reading and work identity checks for the 2026-12-11 ledger."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from extend_public_case_work_reading_20261211 import new_access  # noqa: E402


def fixture():
    sha = "a" * 64
    note = {
        "source": "receipt",
        "case": "/unit",
        "ordinal_pointer": "/ordinal",
        "ordinal": 4,
        "doi": "10.9999/work",
        "body": {"pointer": "/personal_article_bodies", "expected": 1},
        "abstract": None,
        "work_evidence": {"pdf_pointer": "/pdf"},
        "work_role": "article",
        "assessor_extent": "Selected page",
        "preparer_extent": "Unknown",
        "m1_extent": "Unknown",
    }
    docs = {"receipt": {"unit": {"ordinal": 4, "personal_article_bodies": 1, "pdf": sha}}}
    holdings = {"resources": {note["doi"]: {"m5": [{"kind": "pdf", "object_sha256": sha}]}}}
    return note, docs, holdings


def test_positive_body_requires_case_pdf_and_retains_unknown_abstract():
    note, docs, holdings = fixture()
    row = new_access(note, docs, holdings)
    assert row["personal_body"] == "CONFIRMED_SELECTED_TEXT"
    assert row["personal_complete_abstract"] == "UNKNOWN"
    holdings["resources"][note["doi"]]["m5"][0]["kind"] = "abstract"
    with pytest.raises(ValueError, match="Case PDF"):
        new_access(note, docs, holdings)


def test_positive_body_requires_typed_personal_extent():
    note, docs, holdings = fixture()
    docs["receipt"]["unit"]["personal_article_bodies"] = True
    with pytest.raises(ValueError, match="observation differs"):
        new_access(note, docs, holdings)


@pytest.mark.parametrize(
    ("leaf", "status"),
    [
        ("article_abstracts_read", "READ_COMPLETENESS_UNESTABLISHED"),
        ("personal_complete_abstracts", "CONFIRMED_COMPLETE"),
    ],
)
def test_abstract_completeness_follows_the_public_source_field(leaf, status):
    note, docs, holdings = fixture()
    note["abstract"] = {"pointer": "/" + leaf, "expected": 1}
    docs["receipt"]["unit"][leaf] = 1
    assert new_access(note, docs, holdings)["personal_complete_abstract"] == status


def test_negative_narrative_cannot_be_a_positive_body_witness():
    note, docs, holdings = fixture()
    note["body"] = {
        "pointer": "/assessor/actual_reading/publication",
        "expected": "No paper was read.",
    }
    docs["receipt"]["unit"]["assessor"] = {"actual_reading": {"publication": "No paper was read."}}
    with pytest.raises(ValueError, match="Unsupported personal reading observation"):
        new_access(note, docs, holdings)

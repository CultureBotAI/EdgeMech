"""Protect the separation of later-study citations, type papers and unresolved cells."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from report_incremental_figshare_citation_reach import HELD, cited_key, evidence  # noqa: E402


def test_later_work_and_decorated_token_have_different_source_roles():
    row = {"relationship": "later_taxonomic_study_of_same_taxon",
           "reported_doi": "later", "type_publication_doi": "original"}
    assert cited_key(row) == "later"
    row.update(relationship="same_doi_token_in_decorated_cell", reported_doi="")
    assert cited_key(row) == "original"


@pytest.mark.parametrize("relationship", sorted(HELD))
def test_unresolved_cell_cannot_inherit_the_type_or_previous_work(relationship):
    row = {"relationship": relationship, "type_publication_doi": "known_type", "reported_doi": "other"}
    assert cited_key(row) == ""
    assert evidence(cited_key(row), True, True) == "source_cell_unresolved"


@pytest.mark.parametrize(("native", "previous", "expected"), [
    (True, True, "already_native_and_compiler"), (True, False, "already_native_only"),
    (False, True, "already_compiler_only"), (False, False, "additional_to_native_and_compiler"),
])
def test_each_resolved_pair_has_one_reach_class(native, previous, expected):
    assert evidence("cited", native, previous) == expected

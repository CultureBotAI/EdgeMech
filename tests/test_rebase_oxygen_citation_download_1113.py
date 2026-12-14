"""Synthetic coverage checks for a single physical cohort admission, December 2026."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("rebase_oxygen_citation_download_1113_20261214")


def test_only_matching_signature_and_current_mixed_membership_increment(reader):
    o, occ, digest = reader.CASE
    row = {"ordinal": str(o), "occurrence_id": occ, "row_sha256": digest, "doi": reader.PILOT_DOI,
           "route": "keyword+structured", "reference_status": "same_doi_on_all_references",
           "prior_signed_layers": "", "prior_li_role": "", "mixed": "0", "public_m5": "0", "registered_m5": "0"}
    roles = [(reader.PILOT_DOI, "keyword+structured", "same_doi_on_all_references", "", "")]
    old, new = reader.score([row], set(), {("combined", *reader.CASE)}, roles)
    first, second = old[reader.PILOT_DOI], new[reader.PILOT_DOI]
    assert first[:5] == second[:5] == [0, 0, 1, 1, 1]
    assert first[5:10] == [0] * 5
    assert second[5:10] == [0, 0, 1, 1, 1]
    assert first[10:] == second[10:] == [0] * 10
    with pytest.raises(ValueError, match="source ownership"):
        reader.score([dict(row, row_sha256="different")], set(), {("combined", *reader.CASE)}, roles)
    with pytest.raises(ValueError, match="source membership"):
        reader.score([dict(row, public_m5="1")], set(), {("combined", *reader.CASE)}, roles)


def test_other_oxygen_layer_adds_its_own_counts_to_current_prefix(reader):
    prefix = {}
    for name in reader.GROUPS:
        prefix[f"aerobe_signed_union_{name}"] = "8"
        prefix[f"aerobe_union_with_li_candidates_{name}"] = "10"
    counts = [0] * 20
    counts[:5] = [0, 0, 1, 1, 0]
    out = reader.layer_cells(prefix, counts, "anaerobe")
    assert out["anaerobe_signed_union_eligible"] == "9"
    assert out["anaerobe_union_with_li_candidates_eligible"] == "10"
    assert out["anaerobe_keyword_and_structured_mixed"] == "0"
    assert out["anaerobe_signed_union_mixed"] == "8"


def test_facultative_aerobe_uses_the_anaerobe_union_and_its_own_roles(reader):
    prefix = {}
    for i, group in enumerate(reader.GROUPS):
        prefix[f"anaerobe_signed_union_{group}"] = str(9 - i)
        prefix[f"anaerobe_union_with_li_candidates_{group}"] = str(11 - i)
    counts = [0] * 20
    counts[:5] = [0, 5, 2, 7, 6]
    out = reader.layer_cells(prefix, counts, "facultative_aerobe")
    assert out["facultative_aerobe_signed_union_eligible"] == "16"
    assert out["facultative_aerobe_union_with_li_candidates_eligible"] == "17"
    assert out["facultative_aerobe_structured_only_mixed"] == "0"
    assert out["facultative_aerobe_signed_union_mixed"] == "8"
    assert out["facultative_aerobe_signed_union_registered_m5"] == "6"

"""Test explicit assembly pairing and the three independent identifier fields."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
    return importlib.import_module("corroborate_residual_gtdb_strain_identifiers_20261209")


@pytest.fixture
def case():
    return {
        "ordinal": 1,
        "occurrence_id": "original",
        "row_sha256": "frozen",
        "native_row": 1,
        "native_assembly_cell": "GB_GCA_000000003.2",
        "assembly": "GCF_000000123.1",
        "native_strain_cell": "ABC 1; alias",
        "native_bacdive_id": "4",
        "held_in_join_policy": False,
        "native_lpsn": "10",
        "released_lpsn": "20",
        "gss_route": "unresolved",
        "raw_record_candidates": [
            {
                "raw_index": 3,
                "shared_deposit_tokens": ["ABC 1"],
                "shared_designation_tokens": ["alias"],
            }
        ],
    }


def compare(audit, case, strain, primary="RS_GCF_000000123.1", gb="GCA_000000003.2", repeats=1):
    owner = {
        3: {
            "bacdive_id": 4,
            "deposits": {"field": ["ABC 1", "DEF 2"]},
            "designations": {"name": ["alias"]},
        }
    }
    index = {}
    for number in range(repeats):
        row = {
            "source": "test",
            "data_ordinal": number,
            "accession": primary,
            "ncbi_genbank_assembly_accession": gb,
            "ncbi_strain_identifiers": strain,
        }
        for key in {audit.accession(primary), audit.accession(gb)}:
            index.setdefault(key, []).append(row)
    return audit.project(case, owner, index)


@pytest.mark.parametrize(
    "strain,outcome",
    [
        ("ABC 1", "literal_deposit_in_all_three"),
        ("alias", "designation_only_in_all_three"),
        ("aliasx; DEF 2", "no_confirming_three_source_token"),
        ("alias; DEF 2", "designation_only_in_all_three"),
        ("abc 1", "no_confirming_three_source_token"),
        ("not provided", "no_confirming_three_source_token"),
    ],
)
def test_distinct_deposit_and_designation_fields(audit, case, strain, outcome):
    row = compare(audit, case, strain)
    assert row["assembly_status"] == "paired_versions_on_same_metadata_row"
    assert row["strain_status"] == outcome


def test_versions_prefix_and_duplicate_records(audit, case):
    assert audit.accession("RS_GCA_000000003.2") is None
    assert audit.accession("GCA_000000003") is None
    assert compare(audit, case, "ABC 1", repeats=2)["strain_status"] == "assembly_unresolved"
    case["native_assembly_cell"] = "GCA_000000003.3"
    assert compare(audit, case, "ABC 1")["strain_status"] == "assembly_unresolved"
    case["assembly"] = "GCA_000000003.2"
    key = compare(audit, case, "ABC 1", primary="GB_GCA_000000003.3")
    assert key["assembly_status"] == "not_an_explicit_genbank_refseq_pair"


def test_native_and_raw_overlap_need_not_match_same_gtdb_token(audit, case):
    case["native_strain_cell"] += "; Third alias"
    row = compare(audit, case, "Third alias; DEF 2")
    assert row["strain_status"] == "different_gtdb_tokens_bind_native_and_deposit"
    assert not row["token_comparisons"][0]["three_source_deposits"]


def test_existing_policy_hold_and_empty_raw_owner(audit, case):
    case["held_in_join_policy"] = True
    assert compare(audit, case, "ABC 1")["strain_status"] == "existing_policy_hold"
    case["held_in_join_policy"] = False
    case["raw_record_candidates"] = []
    assert compare(audit, case, "ABC 1")["strain_status"] == "no_raw_record_owner"

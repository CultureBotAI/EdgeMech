"""Identity grades for the local Figshare v3 source-record comparison, EdgeMech #321."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
from match_barberan_record_identities_20261212 import CompactCompilation, record_result


def record(strain, deposits, extra_row=False, collision=False, species="Example species"):
    fields = {"Genus name": "Example", "species name": "species", "strain name": "CODE1",
              "culture collection codes": "DSM=123|ATCC=456", "article doi": ""}
    table = CompactCompilation([(1, fields), (2, fields)] if extra_row else [(1, fields)])
    taxon_index = {"example species": list(table.rows)}
    source = {"raw_identity": [{"owner_pointer": "/7/name", "species": species, "strain_designation": strain}],
              "raw_collection_fields": [{"pointer": "/7/deposits", "literal": deposits}],
              "raw_record_indices": [7], "type_status": []}
    owners = {("DSM", "123"): {7, 8} if collision else {7}, ("ATCC", "456"): {7}}
    return record_result(table, taxon_index, 7, 20, 3, source, owners, {})


def test_strain_match_preserves_both_row_number_conventions():
    row = record("CODE1", "DSM 123, ATCC 456")
    assert (row["grade"], row["supported_data_row"], row["supported_record_including_header"]) == (
        "strain_supported", 1, 2)
    assert row["outside_originals"] == 3


def test_single_same_taxon_row_without_strain_evidence_is_not_promoted():
    row = record("OTHER", "")
    assert row["same_taxon_data_rows"] == [1]
    assert row["grade"] == "needs_adjudication"
    assert row["supported_data_row"] is None


def test_raw_deposit_owner_or_competing_dataset_rows_withhold_assignment():
    for row in (record("CODE1", "DSM 123", collision=True), record("CODE1", "DSM 123", extra_row=True)):
        assert row["grade"] == "needs_adjudication"
        assert row["supported_record_including_header"] is None


def test_absent_taxon_and_identity_candidates_are_unmatched():
    row = record("OTHER", "", species="Outside example")
    assert row["grade"] == "unmatched"
    assert row["same_taxon_data_rows"] == []

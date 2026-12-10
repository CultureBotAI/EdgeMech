"""Checks for the finite provenance join, borrower IDs and distinct acquisition counts."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts/adhoc"))
import authored_microbedecoder_record_citations_20261210 as audit  # noqa: E402


def test_uses_csv_data_records_including_embedded_newlines():
    cells = audit.source_ids(b'Name,BacDive_ID\r\n"one\r\nline",18\r\nsecond,9\r\n')
    assert cells == {1: "18", 2: "9"}
    with pytest.raises(ValueError, match="one BacDive_ID"):
        audit.source_ids(b"Name,BacDive_ID,BacDive_ID\nx,4,5\n")


def test_exact_locator_and_no_guessed_native_id():
    prefix = f"sha256:{audit.CSV_SHA}#record="
    cells = {1: "NA", 2: "4, 5", 3: "4"}
    assert audit.native_route(prefix + "3", cells) == ("single_native_id", 3, "4")
    assert audit.native_route(prefix + "1", cells)[0] == "absent_native_id"
    assert audit.native_route(prefix + "2", cells)[0] == "unparsed_native_id"
    assert audit.native_route(prefix + "03", cells)[0] == "malformed_pinned_csv_locator"
    assert audit.native_route("sha256:" + "f"*64 + "#record=3", cells)[0] == "no_pinned_csv_locator"
    with pytest.raises(ValueError, match="outside"):
        audit.native_route(prefix + "4", cells)


def test_reported_ids_are_kept_separate_from_corrected_and_withheld_owners():
    evidence = {3: dict(bacdive_id=7, citation_record_basis="reviewed_strain_correction",
                        citation_record_indices=[33], ordinal=20)}
    assert audit.select_owner(3, 7, [22], evidence, {(3, 7)}) == ("reviewed_strain_correction", [33], 20)
    assert audit.select_owner(3, 7, [22], {}, {(3, 7)}) == ("withheld_by_existing_join_policy", [], None)
    with pytest.raises(ValueError, match="disagrees"):
        audit.select_owner(3, 8, [33], evidence, set())


def test_raw_record_multiplicity():
    assert audit.select_owner(1, 2, [], {}, set())[0] == "missing_catalog_record"
    assert audit.select_owner(1, 2, [0, 9], {}, set()) == ("ambiguous_catalog_records", [], None)
    assert audit.select_owner(1, 2, [0], {}, set()) == ("reported_native_id", [0], None)


def test_deduplicates_across_originals_and_preserves_roles():
    row = {"disposition": "reported_native_id", "citation_records": [
        {"record_index": 1, "doi_occurrences": [
            {"identity": {"acquisition_doi": "a"}}, {"identity": {"acquisition_doi": "a"}},
            {"identity": {"dataset_doi": "d"}}, {"normalized_doi": "release-version"}
        ]}
    ]}
    counts = audit.count_cases([row, row], {"old"})
    assert counts["original_acquisition_pairs"] == 2
    assert counts["distinct_raw_citation_records"] == counts["distinct_straininfo_dataset_keys"] == 1
    assert counts["acquisition_keys_outside_711"] == ["a"]
    assert audit.count_cases([], set())["originals_with_acquisition_keys"] == 0

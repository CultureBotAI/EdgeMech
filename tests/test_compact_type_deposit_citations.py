"""#493 regression tests for a conditional type marker and independent deposits."""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from match_compact_type_deposits_20261209 import (  # noqa: E402
    CompactCompilation,
    bank_token,
    designation_key,
)
from recover_compact_shape_citations_20261209 import publish_private  # noqa: E402


def candidate():
    return {"Genus name": "Example", "species name": "sample", "strain name": "AB123T",
            "culture collection codes": "LMG234T|HAMBI305T", "cell shape": "rod", "article doi": "10.1234/a"}


def row():
    return {"raw_identity": [{"species": "Example sample", "strain_designation": None, "owner_pointer": "/9/name"}],
            "raw_collection_fields": [{"literal": "LMG 234, HAMBI 305, AB 123", "pointer": "/9/deposits"}],
            "raw_record_indices": [9], "compilation_row_candidates": [], "object": "METPO:1000681",
            "retained_shape_by_pointer": {"/9/shape": "rod-shaped"}}


def check(record=None, rows=None, owners=None, status="yes", aliases=None):
    dataset = CompactCompilation([(i, r) for i, r in enumerate(rows or [candidate()], 1)])
    return dataset.match_row(record or row(), owners if owners is not None else {("LMG", "234"): {9}, ("HAMBI", "305"): {9}},
                             [{"value": status, "pointer": "/9/name/type strain"}],
                             aliases if aliases is not None else {designation_key("AB 123"): {9}})


def test_two_distinct_collections_and_third_designation_are_preserved():
    result, lead = check()
    assert result == "qualified_compact_deposit_bibliography"
    assert [w["dataset_code"] for w in lead["collection_witnesses"]] == ["305T", "234T"]
    assert [w["raw_code"] for w in lead["collection_witnesses"]] == ["305", "234"]
    assert lead["designation_witnesses"] == [{"raw_literal": "AB 123", "pointer": "/9/deposits",
                                              "interpreted_terminal_type_marker": True}]
    assert lead["doi"] == "10.1234/a"


@pytest.mark.parametrize("literal", ["ZZ999T", "HAMBI3.05T", "LMG23TT", "LMG123t", "HAMBI3T5", "LMG234 T"])
def test_compact_spelling_has_a_bounded_grammar(literal):
    assert bank_token(literal) is None


@pytest.mark.parametrize(("values", "reason"), [
    ({"status": "no"}, "type_marker_without_positive_raw_type_status"),
    ({"owners": {("LMG", "234"): {9}, ("HAMBI", "305"): {9, 10}}}, "raw_deposit_owner_collision"),
    ({"owners": {("LMG", "234"): {9}, ("HAMBI", "305"): {9}, ("HAMBI", "305T"): {10}}},
     "literal_T_accession_present_in_raw"),
    ({"aliases": {designation_key("AB123"): {9, 10}}}, "raw_designation_owner_collision"),
    ({"aliases": {designation_key("AB123"): {9}, designation_key("AB123T"): {10}}},
     "literal_T_designation_present_in_raw"),
])
def test_record_and_literal_conflicts_are_held(values, reason):
    assert check(**values) == (reason, None)


@pytest.mark.parametrize("second", [dict(candidate(), **{"culture collection codes": "HAMBI305T",
                                                         "Genus name": "Different"}),
                                    dict(candidate(), **{"culture collection codes": "LMG999T"})])
def test_competing_deposit_or_renormalized_strain_candidate_blocks(second):
    assert check(rows=[candidate(), second]) == ("competing_compilation_rows", None)


def test_raw_designation_wins_over_a_disagreeing_collection_alias():
    original = row()
    original["raw_identity"][0]["strain_designation"] = "ZZ 77"
    assert check(record=original) == ("unconfirmed_strain_designation", None)


def test_collection_conflicts_and_shape_holds():
    data = candidate()
    data["culture collection codes"] += "|LMG239T"
    assert check(rows=[data]) == ("competing_codes_in_shared_collection", None)
    data = candidate()
    data["cell shape"] = "spiral"
    assert check(rows=[data]) == ("incompatible_cell_shape", None)


def test_one_agreeing_collection_and_designation_are_insufficient():
    data = candidate()
    data["culture collection codes"] = "LMG234T"
    assert check(rows=[data]) == ("fewer_than_two_independent_collections_or_no_new_spelling", None)


def test_atomic_private_publication_refuses_competing_identical_file(tmp_path, monkeypatch):
    output = tmp_path / "private.json"
    link = os.link

    def competing_writer(source, path):
        path.write_bytes(b"same")
        path.chmod(0o644)
        return link(source, path)

    with monkeypatch.context() as m:
        m.setattr(os, "link", competing_writer)
        with pytest.raises(FileExistsError):
            publish_private(output, b"same")
    assert output.read_bytes() == b"same" and output.stat().st_mode & 0o777 == 0o644
    clean = tmp_path / "fresh.json"
    publish_private(clean, b"new")
    assert clean.read_bytes() == b"new" and clean.stat().st_mode & 0o777 == 0o600

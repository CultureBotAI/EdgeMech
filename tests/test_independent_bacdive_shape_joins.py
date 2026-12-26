"""Guard the independent field-reference audit against overinterpreting an absent DOI link."""

import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/adhoc"))
from count_bacdive_shape_field_joins_20261209 import cohort, shape_values, uncatalogued_owner
from replay_bacdive_shape_pilot_20261209 import pinned, row_at, sha, verified_tsv


def test_pilot_verifies_tail_after_selected_row(tmp_path):
    path = tmp_path / "edges.tsv"
    data = b"subject\tobject\none\ttwo\nthree\tfour\n"
    path.write_bytes(data)
    row, digest = row_at(path, sha(data), 1)
    assert row == {"subject": "one", "object": "two"}
    assert digest == sha(b"one\ttwo\n")
    path.write_bytes(data + b"changed\ttail\n")
    with pytest.raises(ValueError, match="Input changed"):
        row_at(path, sha(data), 1)


def test_producer_columns_and_rows_survive_path_replacement(tmp_path):
    path = tmp_path / "producer.tsv"
    data = (b"object\tsubject\tpredicate\trelation\tprimary_knowledge_source\n"
            b"shape\tkgmicrobe.strain:bacdive_1\tbiolink:has_phenotype\trel\tinfores:bacdive\n")
    path.write_bytes(data)
    with verified_tsv(path, sha(data)) as (header, rows):
        other = tmp_path / "other.tsv"
        other.write_bytes(data.replace(b"shape", b"other"))
        other.replace(path)
        columns = header.rstrip().split(b"\t")
        found = list(cohort(columns, rows, {b"shape"}, columns))
    assert found == [(1, 1, "shape", b"rel", tuple(data.splitlines()[1].split(b"\t")))]
    with pytest.raises(ValueError, match="Input changed"):
        with verified_tsv(path, sha(data)) as (_, rows):
            list(rows)


def test_pinned_manifest_returns_the_verified_bytes(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_bytes(b"{}")
    verified = pinned(path, sha(b"{}"))
    path.write_bytes(b"[]")
    assert verified == b"{}"
    with pytest.raises(ValueError, match="Input changed"):
        pinned(path, sha(b"{}"))


def test_omitted_catalogue_anchor_can_have_one_real_reference():
    ids = Counter({"7": 1, "8": 2})
    assert uncatalogued_owner({"@ref": 7}, ids) == {"unique_raw_reference_without_literal_bibliographic_doi"}
    assert uncatalogued_owner({"@ref": ["008", 9, False]}, ids) == {
        "raw_ambiguous_reference", "raw_missing_reference", "raw_invalid_reference"
    }
    assert uncatalogued_owner({"@ref": []}, ids) == {"raw_empty_reference_list"}
    assert uncatalogued_owner({}, ids) == {"raw_owner_has_no_at_ref"}


def test_leaf_keeps_its_actual_reference_owning_object():
    inner = {"cell shape": "B", "@ref": 22}
    outer = {"cell shape": ["A", inner], "@ref": 11}
    assert list(shape_values(outer["cell shape"], "/owner", "/owner/cell shape", outer)) == [
        ("A", "/owner", outer), ("B", "/owner/cell shape/1", inner)
    ]

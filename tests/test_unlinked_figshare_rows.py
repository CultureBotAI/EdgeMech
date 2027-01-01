"""Regressions for alternative taxonomy names, competing strains and field polarity."""

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import reconcile_unlinked_figshare_rows as reader  # noqa: E402
from reconcile_unlinked_figshare_rows import compare, native_field, row_identity  # noqa: E402


def test_unique_collection_witness_and_explicit_conflict():
    a, b = ("DSM", "12"), ("JCM", "34")
    known = {a, b}
    row = dict(name="earlier name", deposits=known, designations={"R-1"}, type_suffix_collision=False, authorities=[])
    source = {"Name and taxonomic classification": {"species": "later name", "strain designation": "R-1"}}
    owners = {a: {5}, b: {5}}
    lookup = {a: {4}, b: {4}}
    assert row_identity(5, source, known, owners, {4: row}, lookup, {}, {4})[0] == 4
    assert row_identity(5, source, known, owners, {4: row, 8: row}, {a: {4, 8}, b: {4, 8}}, {}, set())[0] is None
    row["designations"] = {"R-2"}
    assert row_identity(5, source, known, owners, {4: row}, lookup, {}, {4})[:2] == (None, "unreconciled_designations")
    row["designations"] = {"R-1"}
    owners[a] = {5, 6}
    assert row_identity(5, source, known, owners, {4: row}, lookup, {}, {4})[0] is None


def test_field_roles_and_polarity():
    record = {"Morphology": {"field": {"value": "no", "@ref": 40}}, "Reference": [
        {"@id": 40, "doi/url": "10.1128/mSphere.00237-17"}, {"@id": 41, "doi/url": "10.9999/secondary"},
    ]}
    assert native_field(record, 3, "/3/Morphology/field/value") == ("no", ["/3/Reference/0"])
    record["Reference"].append({"@id": 40, "doi/url": "10.9999/other"})
    assert native_field(record, 3, "/3/Morphology/field/value") == ("no", [])
    assert compare("motility", ["no"], "non-motile") == "agrees"
    assert compare("motility", ["no"], "gliding") == "named_movement_only"
    assert compare("motility", ["no"], "flagella") == "structure_only"
    assert compare("gram", ["negative"], "positive") == "opposite_sign"
    assert compare("shape", ["rod-shaped"], "rod") == "agrees"


def test_terminal_t_is_held_if_both_native_accessions_exist(tmp_path, monkeypatch):
    path = tmp_path / "source.tsv"
    path.write_text("Genus name\tspecies name\tstrain name\tculture collection codes\n"
                    "Sample\tname\tX1\tDSM1T|JCM2T\n")
    monkeypatch.setattr(reader, "DATA", hashlib.sha256(path.read_bytes()).hexdigest())
    owners = {("DSM", "1"): {5}, ("DSM", "1T"): {8}, ("JCM", "2"): {5}}
    dataset, lookup, types = reader.read_dataset(path, {}, owners)
    assert dataset[1]["type_suffix_collision"]
    source = {"Name and taxonomic classification": {"species": "Sample name", "strain designation": "X1"}}
    result = row_identity(5, source, {("DSM", "1"), ("JCM", "2")}, owners, dataset, lookup, types, {1})
    assert result[0] is None


def test_held_candidates_include_conflicting_designation_and_prior_peer():
    keys = {("DSM", "12"), ("JCM", "34")}
    owners = {k: {5} for k in keys}
    accepted = dict(name="sample species", deposits=keys, designations={"X1"},
                    type_suffix_collision=False, authorities=[])
    conflicting = dict(accepted, designations={"X2"})
    record = {"Name and taxonomic classification": {"species": "Sample species", "strain designation": "X1"}}
    result = row_identity(5, record, keys, owners, {4: accepted, 8: conflicting},
                          {k: {4, 8} for k in keys}, {}, set())
    assert (result[1], result[-1]) == ("competing_rows", [4, 8])
    prior = dict(accepted, deposits=set(), designations=set())
    result = row_identity(5, record, keys, owners, {4: accepted, 8: prior}, {k: {4} for k in keys}, {}, {8})
    assert (result[1], result[-1]) == ("differs_from_prior_record_row", [4, 8])

"""Regression checks for source/predicate coverage across registered, public and local ledgers."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts/adhoc"))
    return importlib.import_module("compare_census_origin_groups_20261213")


def make_ledgers(directory):
    first = "1\tid1\th1\tauthored_and_historical\n"
    second = "2\tid2\th2\tauthored\n"
    third = "3\tid3\th3\tm1_only_six_axis\n"
    paths = {k: directory / k for k in ("registered", "public_origin", "combined")}
    for key, data in zip(paths, (first, first + second, first + second + third), strict=True):
        paths[key].write_text(data)
    return paths


def test_later_field_evidence_and_aliases(audit, tmp_path):
    roles, ids = audit.ledgers(make_ledgers(tmp_path))
    data = tmp_path / "citations"
    data.write_text("1\tA\tW\tid1\th1\tfield\tmatched_unique_position\t1\n"
                    "1\tB\tW\tid1\th1\tfield\tmatched_unique_position\t1\n"
                    "2\tA\tW\tid2\th2\tfield\tsome_matching_fields\t0\n"
                    "3\tA\tW\tid3\th3\tfield\tsingle_matching_field\t1\n")
    works = audit.strict_works(data, ids)
    assert audit.counts(ids, roles["public_origin"], works) == {
        "documented": 2, "authored": 2, "strict_pairs": 1, "strict_works": 1}
    assert audit.counts(ids, roles["combined"], works) == {
        "documented": 3, "authored": 3, "strict_pairs": 2, "strict_works": 1}
    data.write_text("1\tA\tW\tid1\tchanged\tfield\tmatched_unique_position\t1\n")
    with pytest.raises(ValueError, match="Citation identity"):
        audit.strict_works(data, ids)


@pytest.mark.parametrize(("before", "after"), [
    ("id2", "other-id"), ("h2", "other-hash"), ("\tauthored\n", "\thistorical_only\n"),
    ("m1_only_six_axis", "authored"),
])
def test_rejects_inconsistent_ledger_origin(audit, tmp_path, before, after):
    paths = make_ledgers(tmp_path)
    last = paths["combined"]
    last.write_text(last.read_text().replace(before, after))
    with pytest.raises(ValueError, match="predecessor|M1-only"):
        audit.ledgers(paths)


@pytest.mark.parametrize(("qualification", "flag", "message"), [
    ("some_matching_fields", "1", "Strict flag"),
    ("matched_some_alternative_positions", "1", "Strict flag"),
    ("matched_all_alternative_positions", "0", "Strict flag"),
    ("unreviewed_category", "1", "Invalid citation classification"),
])
def test_rejects_inconsistent_qualification(audit, tmp_path, qualification, flag, message):
    table = tmp_path / "citations.tsv"
    table.write_text(f"1\tA\tW\tid1\th1\tfield\t{qualification}\t{flag}\n")
    with pytest.raises(ValueError, match=message):
        audit.strict_works(table, {1: ("id1", "h1")})


def test_literal_work_identity_applies_to_partial_rows(audit, tmp_path):
    table = tmp_path / "citations.tsv"
    table.write_text("1\tA\tW\tid1\th1\tfield\tmatched_unique_position\t1\n"
                     "2\tA\tOTHER\tid2\th2\tfield\tsome_matching_fields\t0\n")
    with pytest.raises(ValueError, match="different indexed works"):
        audit.strict_works(table, {1: ("id1", "h1"), 2: ("id2", "h2")})


def test_rejects_valid_predecessor_table_with_a_missing_case(audit, tmp_path):
    paths = make_ledgers(tmp_path)
    for name in ("release_manifest", "eligibility"):
        paths[name] = tmp_path / name
        paths[name].write_text("{}")
    old = "1\tA\tW\tid1\th1\tfield\tmatched_unique_position\t1\n"
    new = old + "3\tB\tV\tid3\th3\tfield\tmatched_unique_position\t1\n"
    table = paths["direct_classification"] = tmp_path / "citations.tsv"
    table.write_text(new)
    handoff = paths["combined_handoff"] = tmp_path / "HANDOFF.sha256"
    handoff.write_text(f"{audit.file_hash(paths['combined'])}  combined\n"
                       f"{audit.file_hash(table)}  citations.tsv\n")
    table.write_text(old)
    specs = {k: {"file": p.name, "sha256": audit.file_hash(p)} for k, p in paths.items()}
    manifest = tmp_path / "inputs.json"
    manifest.write_text(json.dumps(specs))
    output = tmp_path / "output"
    with pytest.raises(ValueError, match="direct_classification path or digest"):
        audit.run(tmp_path, manifest, audit.file_hash(manifest), "example", None, output)
    assert not output.exists()


@pytest.mark.parametrize("wrong_member", ["combined", "direct_classification"])
def test_combined_handoff_requires_both_exact_paths(audit, tmp_path, wrong_member):
    checkpoint = tmp_path / "current"
    checkpoint.mkdir()
    paths = {name: checkpoint / name for name in ("combined", "direct_classification")}
    for path in paths.values():
        path.write_text(path.name)
    specs = {name: {"sha256": audit.file_hash(path)} for name, path in paths.items()}
    handoff = checkpoint / "HANDOFF.sha256"
    handoff.write_text("".join(f"{specs[name]['sha256']}  {path.name}\n" for name, path in paths.items()))
    paths["combined_handoff"] = handoff
    audit.check_combined_handoff(paths, specs)
    other = tmp_path / "old"
    other.write_bytes(paths[wrong_member].read_bytes())
    paths[wrong_member] = other
    with pytest.raises(ValueError, match="outside the combined handoff"):
        audit.check_combined_handoff(paths, specs)

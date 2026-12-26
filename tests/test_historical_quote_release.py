"""Verify exact historical row bindings against raw release bytes."""

import hashlib
import importlib
from pathlib import Path

import pytest


def test_member_binds_row_index_and_source_bytes(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    helper = importlib.import_module("verify_historical_quote_release_20261209")
    header = b"subject\tpredicate\tobject\treference\n"
    rows = [b"a\trelated\tb\tfirst\n", b"a\trelated\tb\tsecond\n"]
    member = tmp_path / "member.tsv"
    member.write_bytes(header + b"".join(rows))
    digest = hashlib.sha256(member.read_bytes()).hexdigest()
    helper.check_member(member, {2: rows[1]}, digest, 2, header)
    with pytest.raises(ValueError, match="Different release bytes"):
        helper.check_member(member, {1: rows[1]}, digest, 2, header)
    with pytest.raises(ValueError, match="SHA or row count"):
        helper.check_member(member, {2: rows[1]}, "0" * 64, 2, header)
    with pytest.raises(ValueError, match="locator missing"):
        helper.check_member(member, {3: rows[1]}, digest, 2, header)


def test_projection_identity_and_transform_multiplicity(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    helper = importlib.import_module("reconcile_historical_candidate_origins_20261209")
    member = tmp_path / "edges.tsv"
    first, second = b"a\tr\tb\tcite-1\n", b"a\tr\tb\tcite-2\n"
    member.write_bytes(b"subject\tpredicate\tobject\tref\n" + first + second + first)
    member_sha = hashlib.sha256(member.read_bytes()).hexdigest()
    monkeypatch.setattr(helper, "MEMBER_SHA", member_sha)
    row_sha = hashlib.sha256(first).hexdigest()
    def identity(position):
        return helper.occurrence_id(manifest_sha256=helper.SOURCE_SHA, member=member.name, member_sha256=member_sha,
                                    row_number=position, row_sha256=row_sha)
    aliases = {"projection": (first, 116, 1, row_sha)}
    match, = helper.trace_projections(aliases, {116: {identity(3)}}, member, 3, "full")
    assert match["classification"] == "unique_exact_row_and_authoritative_wave"
    assert match["release_candidates"] == [{"occurrence_id": identity(3), "row_number": 3}]
    ambiguous, = helper.trace_projections(aliases, {116: {identity(1), identity(3)}}, member, 3, "full")
    assert ambiguous["classification"] == "ambiguous"
    aliases["duplicate"] = aliases["projection"]
    assert all(row["classification"] == "ambiguous"
               for row in helper.trace_projections(aliases, {116: {identity(3)}}, member, 3, "full"))
    weak, = helper.trace_transforms({"t": ((b"a", b"r", b"b"), 4, 1, "transform/edges.tsv")}, member, 3, "canary")
    assert weak["same_triple_release_rows"] == 3
    assert weak["triple_matches_at_transform_number"] and not weak["triple_matches_at_global_number"]
    assert weak["classification"] == "transform_lineage_only"


@pytest.mark.parametrize("data", [
    b"id\tsubject\tpredicate\tobject\tref\n9\ta\tr\tb\tx\n",
    b"subject\tpredicate\tobject\r\na\tr\tb\r\n",
])
def test_named_transform_keys(monkeypatch, tmp_path, data):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts/adhoc"))
    helper = importlib.import_module("reconcile_historical_candidate_origins_20261209")
    member = tmp_path / "edges.tsv"
    member.write_bytes(data)
    monkeypatch.setattr(helper, "MEMBER_SHA", hashlib.sha256(data).hexdigest())
    transforms = {"id": ((b"a", b"r", b"b"), 1, 1, "file")}
    assert helper.trace_transforms(transforms, member, 1, "full")[0]["same_triple_release_rows"] == 1
    member.write_bytes(data.rstrip(b"\r\n") + b"\textra\n")
    with pytest.raises(ValueError, match="row width"):
        helper.trace_transforms(transforms, member, 1, "full")


def test_transform_identity_recipe_on_frozen_cohorts(monkeypatch):
    repo = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(repo / "scripts" / "adhoc"))
    helper = importlib.import_module("reconcile_historical_candidate_origins_20261209")
    assert len(helper.transform_rows(repo)) == 100


def test_projection_queries_the_hashed_ledger_bytes(monkeypatch, tmp_path):
    import json
    import sqlite3

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    helper = importlib.import_module("reconcile_historical_candidate_origins_20261209")
    files = tmp_path / "wave"
    files.mkdir()

    def write_json(name, document):
        raw = json.dumps(document).encode()
        (files / name).write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()

    row = "source row\n"
    row_sha = hashlib.sha256(row.encode()).hexdigest()
    ledger = files / "consolidated-ledger-1.sqlite"
    with sqlite3.connect(ledger) as db:
        db.execute("CREATE TABLE occurrences(occurrence_id,row_number,row_sha256,source_row)")
        db.execute("INSERT INTO occurrences VALUES (?,?,?,?)", ("projected", 1, row_sha, row))
    receipt = {"consolidated_ledger_sha256": hashlib.sha256(ledger.read_bytes()).hexdigest()}
    for key, filename, oid in (("authoritative_full", "authoritative-full-snapshot", "original"),
                               ("storage_projection", "storage-projection", "projected")):
        receipt[key + "_bundle_sha256"] = write_json(
            f"{filename}-bundle-1.json", {"decisions": [{"occurrence_id": oid}]})
    wave_sha = write_json("campaign-verification-receipt.json",receipt)
    monkeypatch.setattr(helper,"WAVES",{1:("wave",wave_sha)})
    pinned = helper.pinned

    def replace_after_hash(path, expected):
        raw = pinned(path, expected)
        if path == ledger:
            replacement = files / "replacement.sqlite"
            replacement.write_bytes(b"replacement after hash")
            replacement.replace(ledger)
        return raw

    monkeypatch.setattr(helper, "pinned", replace_after_hash)
    aliases, originals = helper.waves(tmp_path)
    assert ledger.read_bytes() == b"replacement after hash"
    assert aliases == {"projected": (row.encode(), 1, 1, row_sha)}
    assert originals == {1: {"original"}}

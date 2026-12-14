"""Prove identity, scope and role handling for the dated ordinal coverage download."""

import csv
import hashlib
import importlib
import io
import json
import sqlite3
import zlib
from pathlib import Path
from zipfile import ZipFile

import pytest
from kg_microbe_curation.identity import occurrence_id


def digest(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
    reader = importlib.import_module("index_non_subclass_review_coverage")
    edge = tmp_path / "edges.tsv"
    raw = [
        f"s{i}\t{p}\tx\n".encode()
        for i, p in enumerate(["a", "biolink:subclass_of", "a", "a", "a", "b"], 1)
    ]
    edge.write_bytes(b"subject\tpredicate\tprimary_knowledge_source\n" + b"".join(raw))
    bits = bytes([0b111110])
    shard = tmp_path / "part.zlib"
    shard.write_bytes(zlib.compress(bits))
    manifest = {
        "format": "edgemech-release-eligibility/v1",
        "occurrences": 6,
        "eligible": 5,
        "excluded": 1,
        "release_manifest_sha256": "a" * 64,
        "edge_member_sha256": digest(edge.read_bytes()),
        "partitions": [
            {
                "first": 1,
                "last": 6,
                "index": 0,
                "eligible": 5,
                "excluded": 1,
                "file": shard.name,
                "sha256": digest(shard.read_bytes()),
                "bitmap_sha256": digest(bits),
            }
        ],
    }
    scope = tmp_path / "scope.json"
    scope.write_text(json.dumps(manifest))
    cohort = tmp_path / "cohort.sqlite"
    db = sqlite3.connect(cohort)
    db.executescript(
        "CREATE TABLE ph(o,occ,h,role,pred,src); CREATE TABLE pub(o,occ,h,role);"
        "CREATE TABLE reg(o,occ,h,role);"
    )
    for ordinal, role in [(4, "m1_only_six_axis"), (5, "historical_only"), (6, "authored")]:
        sha = digest(raw[ordinal - 1])
        occ = occurrence_id(
            manifest_sha256=manifest["release_manifest_sha256"],
            member=edge.name,
            member_sha256=manifest["edge_member_sha256"],
            row_number=ordinal,
            row_sha256=sha,
        )
        row = (ordinal, occ, sha, role)
        db.execute("insert into ph values(?,?,?,?,?,?)", (*row, "b" if ordinal == 6 else "a", "x"))
        if ordinal >= 5:
            db.execute("insert into pub values(?,?,?,?)", row)
        if ordinal == 6:
            db.execute("insert into reg values(?,?,?,?)", row)
    db.commit()
    db.close()
    return reader, edge, scope, cohort


def render(files, out, ordinal=None):
    reader, edge, scope, cohort = files
    reader.run(
        edge, scope, digest(scope.read_bytes()), cohort, digest(cohort.read_bytes()), out, ordinal
    )


def test_index_preserves_scope_host_and_historical_roles(files, tmp_path):
    out = tmp_path / "all.zip"
    render(files, out)
    with ZipFile(out) as z:
        flags = z.read("status.bin")
        assert list(flags) == [0, 1, 3, 15, 23, 255]
        assert json.loads(z.read("manifest.json"))["status_sha256"] == digest(flags)
        rows = list(csv.DictReader(io.StringIO(z.read("groups.tsv").decode()), delimiter="\t"))
    assert [r["predicate"] for r in rows] == ["a", "b"]
    assert (
        rows[0]["eligible_non_subclass"],
        rows[0]["combined_without_authored"],
        rows[0]["public_m5_outside_documented"],
    ) == ("3", "2", "2")
    pilot = tmp_path / "pilot.zip"
    render(files, pilot, 4)
    with ZipFile(pilot) as z:
        assert z.read("status.bin") == flags[3:4]
        assert json.loads(z.read("manifest.json"))["first_ordinal"] == 4
    replay = tmp_path / "replay.zip"
    render(files, replay)
    assert replay.read_bytes() == out.read_bytes()


def test_unrelated_ordinal_still_checks_pinned_physical_memberships(files, tmp_path):
    db = sqlite3.connect(files[3])
    db.execute("UPDATE ph SET pred='different' WHERE o=4")
    db.commit()
    db.close()
    target = tmp_path / "failed.zip"
    with pytest.raises(ValueError, match="identity mismatch"):
        render(files, target, 3)
    assert not target.exists()


def test_refuses_unlinked_public_role_and_overwrite(files, tmp_path):
    target = tmp_path / "out.zip"
    target.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        render(files, target)
    assert target.read_bytes() == b"existing"
    db = sqlite3.connect(files[3])
    db.execute("UPDATE pub SET role='authored' WHERE o=5")
    db.commit()
    db.close()
    with pytest.raises(ValueError, match="Conflicting pub"):
        render(files, tmp_path / "failed.zip")


def test_m1_only_cannot_also_have_an_m5_public_role(files, tmp_path):
    db = sqlite3.connect(files[3])
    db.execute("INSERT INTO pub SELECT o,occ,h,'authored' FROM ph WHERE role='m1_only_six_axis'")
    db.commit()
    db.close()
    with pytest.raises(ValueError, match="Conflicting pub"):
        render(files, tmp_path / "failed.zip")

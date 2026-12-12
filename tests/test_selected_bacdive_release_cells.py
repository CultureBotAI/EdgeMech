"""Check dated roster roles, ordinal multiplicity and publication readback, #321, 2026-12-12."""

import hashlib
import io
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import verify_selected_bacdive_release_cells_20261212 as audit  # noqa: E402

HEADER = b"doi\tordinal\toccurrence_id\trow_sha256\tpredicate"
LITERAL = HEADER + b"\n10.1000/one\t1\turn1\tsha1\tpredicate\n"
FIELD = HEADER + b"\trelease_doi\n10.1000/two\t2\turn2\tsha2\tpredicate\t\n"


def test_literal_and_field_roles_include_headerless_empty_pilot():
    rows = audit.selection(LITERAL, FIELD)
    assert rows[1] == ((1, "urn1", "sha1", "predicate", "10.1000/one"), "literal", "10.1000/one")
    assert rows[2] == ((2, "urn2", "sha2", "predicate", None), "field", "10.1000/two")
    assert audit.selection(b"", FIELD) == {2: rows[2]}


@pytest.mark.parametrize(
    ("field", "error"),
    [
        (FIELD.replace(b"\t2\t", b"\t1\t"), "repeated ordinal"),
        (FIELD.rstrip(b"\n") + b"10.1000/two\n", "roles overlap"),
        (FIELD.replace(b"\trelease_doi", b"\tpredicate"), "header"),
        (FIELD.replace(b"sha2\t", b""), "width"),
        (FIELD.replace(b"10.1000/two", b"https://doi.org/10.1000/two"), "Unnormalized"),
    ],
)
def test_changed_selection_is_rejected(field, error):
    with pytest.raises(ValueError, match=error):
        audit.selection(LITERAL, field)


def test_observer_gets_validated_exact_publication_cell():
    cell = "https://bacdive.dsmz.de/strain/7|DOI:10.1000/AbC|PMID:8"
    row = f"test:p\tinfores:bacdive\t{cell}\n".encode()
    raw = b"predicate\tprimary_knowledge_source\tpublications\n" + row
    digest = hashlib.sha256(row).hexdigest()
    phy = audit.physical
    urn = phy.occurrence_id(
        manifest_sha256=phy.RELEASE,
        member=phy.MEMBER_NAME,
        member_sha256=phy.MEMBER,
        row_number=1,
        row_sha256=digest,
    )
    original = (1, urn, digest, "test:p", "10.1000/abc")
    member = dict(sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw), rows=1)
    bits = ([1], [(1, b"\x01")])
    observed = []
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE TABLE originals(ordinal, occurrence_id, row_sha256, predicate, release_doi)"
        )
        db.execute("INSERT INTO originals VALUES (?,?,?,?,?)", original)
        phy.compare(io.BytesIO(raw), member, db, bits, on_verified=lambda *r: observed.append(r))
        assert observed == [(original, cell)]
        db.execute("UPDATE originals SET release_doi=NULL")
        with pytest.raises(ValueError, match="DOI set"):
            phy.compare(
                io.BytesIO(raw), member, db, bits, on_verified=lambda *r: observed.append(r)
            )
        assert len(observed) == 1


@pytest.mark.parametrize("file_kind", ["private", "world_readable", "symlink"])
def test_full_command_requires_an_existing_private_pilot(tmp_path, monkeypatch, file_kind):
    out = tmp_path / "out"
    out.mkdir()
    pilot = {"mode": "pilot", "rows": [{"ordinal": audit.CONTROL}]}
    pilot_path = out / "physical-pilot.json"
    original_path = out / "original" if file_kind == "symlink" else pilot_path
    original_path.write_bytes(audit.encoded(pilot))
    original_path.chmod(0o644 if file_kind == "world_readable" else 0o600)
    if file_kind == "symlink":
        pilot_path.symlink_to(original_path)
    monkeypatch.setattr(audit, "inspect", lambda mode, *args: {**pilot, "mode": mode})
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "verify",
            "full",
            "--out",
            str(out),
            "--scope",
            str(tmp_path / "scope"),
            "--release",
            str(tmp_path / "release"),
            "--selections",
            str(tmp_path / "selections"),
        ],
    )
    if file_kind == "private":
        audit.main()
        assert (out / "physical-full.json").is_file()
    else:
        with pytest.raises((OSError, ValueError)):
            audit.main()
        assert not (out / "physical-full.json").exists()

"""Exercise physical identity, exact publication sets and scope bits, EdgeMech #321, 2026-12-12."""

import hashlib
import io
import sqlite3
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "adhoc"))
import verify_bacdive_field_doi_physical_20261212 as audit  # noqa: E402

HEADER = b"predicate\tprimary_knowledge_source\tpublications\n"
ROW = b"example:predicate\tinfores:bacdive\tPMID:8|DOI:10.1000/AbC|https://doi.org/10.1000/abc\n"


def original(line=ROW, doi="10.1000/abc"):
    digest = hashlib.sha256(line).hexdigest()
    urn = audit.occurrence_id(
        manifest_sha256=audit.RELEASE,
        member=audit.MEMBER_NAME,
        member_sha256=audit.MEMBER,
        row_number=1,
        row_sha256=digest,
    )
    return (1, urn, digest, "example:predicate", doi)


def test_bibliographic_cell_and_typed_absence():
    bits = [1], [(1, b"\x01")]
    audit.check_row(1, ROW, original(), (3, 0, 1, 2), bits)
    empty = ROW.split(b"PMID:")[0] + b"PMID:8\n"
    audit.check_row(1, empty, original(empty, None), (3, 0, 1, 2), bits)
    with pytest.raises(ValueError, match="DOI set"):
        audit.check_row(1, ROW, original(doi=None), (3, 0, 1, 2), bits)
    with pytest.raises(ValueError, match="DOI set"):
        audit.check_row(1, empty, original(empty, "10.1000/abc"), (3, 0, 1, 2), bits)
    multiple = ROW.rstrip() + b"|10.1000/extra\n"
    with pytest.raises(ValueError, match="DOI set"):
        audit.check_row(1, multiple, original(multiple), (3, 0, 1, 2), bits)
    with pytest.raises(ValueError, match="embedded"):
        audit.release_keys(b"http://example.org/work/10.1000/abc")


def test_occurrence_row_hash_predicate_source_and_bit_are_independent():
    bits = [1], [(1, b"\x01")]
    fields = list(original())
    for index in (1, 2, 3):
        bad = fields.copy()
        bad[index] += "x"
        with pytest.raises(ValueError):
            audit.check_row(1, ROW, bad, (3, 0, 1, 2), bits)
    other = ROW.replace(b"infores:bacdive", b"infores:other")
    with pytest.raises(ValueError, match="Producer or predicate"):
        audit.check_row(1, other, original(other), (3, 0, 1, 2), bits)
    with pytest.raises(ValueError, match="Excluded ordinal"):
        audit.check_row(1, ROW, fields, (3, 0, 1, 2), ([1], [(1, b"\x02")]))


def test_nonindexed_bytes_remain_bound_to_the_physical_release():
    raw = HEADER + ROW + b"example:other\tinfores:other\t\n"
    member = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "rows": 2}
    db = sqlite3.connect(":memory:")
    try:
        db.execute(
            "CREATE TABLE originals (ordinal, occurrence_id, row_sha256, predicate, release_doi)"
        )
        db.execute("INSERT INTO originals VALUES (?, ?, ?, ?, ?)", original())
        bits = [2], [(1, b"\x01")]
        assert audit.compare(io.BytesIO(raw), member, db, bits) == (1, 1, None)
        with pytest.raises(ValueError, match="Release member"):
            audit.compare(io.BytesIO(raw[:-2] + b"x\n"), member, db, bits)
    finally:
        db.close()


@pytest.mark.parametrize(
    "ordinal,key", [(1, "10.1000/ABC"), (1, "10.1000/abc"), (2, "10.1000/another")]
)
def test_work_keys_must_be_canonical_and_outside_their_own_release_cell(ordinal, key):
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE originals (ordinal, release_doi)")
        db.execute("CREATE TABLE works (ordinal, doi)")
        db.execute("INSERT INTO originals VALUES (1,'10.1000/abc')")
        db.execute("INSERT INTO works VALUES (?,?)", (ordinal, key))
        with pytest.raises(ValueError):
            audit.verify_distinct_field_keys(db)
    finally:
        db.close()


def test_authenticated_bitmap_with_nonzero_padding_fails(tmp_path):
    raw = b"\x81"
    packed = zlib.compress(raw)
    (tmp_path / "bits").write_bytes(packed)
    part = dict(
        index=0,
        first=1,
        last=2,
        eligible=1,
        excluded=1,
        file="bits",
        sha256=audit.digest(packed),
        bitmap_sha256=audit.digest(raw),
    )
    scope = dict(
        phase="full",
        rule=audit.RULE,
        release_manifest_sha256=audit.RELEASE,
        edge_member_sha256=audit.MEMBER,
        occurrences=2,
        eligible=1,
        excluded=1,
        partitions=[part],
    )
    with pytest.raises(ValueError, match="padding"):
        audit.bitmaps(tmp_path, scope)

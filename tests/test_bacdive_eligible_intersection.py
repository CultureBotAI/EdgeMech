"""Verify occurrence-level union while preserving token counts across the selected scope."""

import hashlib
import importlib.util
import json
import sqlite3
import zlib
from collections import Counter
from contextlib import closing
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

SCRIPT = Path(__file__).parents[1] / "scripts/adhoc/intersect_bacdive_review_scope_20261209.py"
spec = importlib.util.spec_from_file_location("intersect_release_scope", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_duplicate_roles_mixed_records_and_disjoint_masks():
    mask = np.array([True, False, True, False])
    flags = np.zeros(4, dtype=np.uint8)
    tokens = {key: Counter() for key in ("eligible", "excluded")}
    ids = np.array([11, 13])
    raw = np.array(
        [
            mod.EXPLICIT | mod.RAW | mod.DOI_BITS["record_doi"],
            mod.EXPLICIT | mod.RAW | mod.DOI_BITS["reference_doi"],
        ]
    )
    mod.classify_batch(
        np.array([101, 101, 101, 102]),
        np.array([11, 11, 13, 12]),
        np.array(["subject", "publications", "object", "publications"]),
        101,
        mask,
        flags,
        ids,
        raw,
        tokens,
    )
    e, x = mod.coverage(flags[mask]), mod.coverage(flags[~mask])
    assert (
        e["any_explicit_locator"],
        e["any_bibliographic_locator"],
        e["no_explicit_locator"],
    ) == (1, 1, 1)
    assert (
        x["any_explicit_locator"],
        x["explicit_locator_no_raw_record"],
        x["no_explicit_locator"],
    ) == (1, 1, 1)
    assert (sum(tokens["eligible"].values()), sum(tokens["excluded"].values())) == (3, 1)


def pin(monkeypatch, key, path):
    monkeypatch.setattr(mod, key, hashlib.sha256(path.read_bytes()).hexdigest())


def write_scope(directory, monkeypatch, parts, **fields):
    path = directory / "selected-scope-manifest.json"
    path.write_text(json.dumps(dict(partitions=parts, **fields)))
    pin(monkeypatch, "SCOPE", path)
    replay = directory / "verification-receipt.json"
    replay.write_text(
        json.dumps(
            {"compared_every_ordinal_to_source": True, "selected_manifest_sha256": mod.SCOPE}
        )
    )
    pin(monkeypatch, "SCOPE_REPLAY", replay)


def test_verified_little_endian_bitmap_and_zero_padding(tmp_path, monkeypatch):
    # The ten ordinal positions cross a byte boundary. The final six positions are padding.
    raw = bytes([0b10001001, 0b00000001])
    compressed = zlib.compress(raw)
    part = tmp_path / "eligibility-0000.bits.zlib"
    part.write_bytes(compressed)
    descriptor = {
        "first": 101,
        "last": 110,
        "file": part.name,
        "eligible": 4,
        "sha256": hashlib.sha256(compressed).hexdigest(),
        "bitmap_sha256": hashlib.sha256(raw).hexdigest(),
    }
    write_scope(tmp_path, monkeypatch, [descriptor])
    mask, first, last, _ = mod.eligibility(tmp_path, 0)
    assert (first, last) == (101, 110)
    assert (np.flatnonzero(mask) + first).tolist() == [101, 104, 108, 109]
    with pytest.raises(ValueError, match="one-based"):
        mod.eligibility(tmp_path, None)
    # Move the fourth set bit into padding, keeping the total unchanged.
    invalid = bytes([0b10001001, 0b10000000])
    part.write_bytes(zlib.compress(invalid))
    with pytest.raises(ValueError, match="Digest mismatch"):
        mod.eligibility(tmp_path, 0)
    descriptor.update(
        sha256=hashlib.sha256(part.read_bytes()).hexdigest(),
        bitmap_sha256=hashlib.sha256(invalid).hexdigest(),
    )
    write_scope(tmp_path, monkeypatch, [descriptor])
    with pytest.raises(ValueError, match="padding"):
        mod.eligibility(tmp_path, 0)


def fixture_inputs(tmp_path, monkeypatch, *, change=None, mismatch=False):
    parts = []
    for first in (1, 3):
        path = tmp_path / f"{first}.zlib"
        raw = bytes([1])
        path.write_bytes(zlib.compress(raw))
        parts.append(
            dict(
                file=path.name,
                first=first,
                last=first + 1,
                eligible=1,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                bitmap_sha256=hashlib.sha256(raw).hexdigest(),
            )
        )
    identity = dict(release_manifest_sha256="release", edge_member_sha256="edges")
    write_scope(tmp_path, monkeypatch, parts, eligible=2, excluded=2, **identity)
    catalog = tmp_path / "catalog.sqlite"
    with closing(sqlite3.connect(catalog)) as db:
        db.executescript("""
            CREATE TABLE records(record_index INTEGER,bacdive_id INTEGER);
            CREATE TABLE doi_occurrences(record_index INTEGER,role TEXT);
            INSERT INTO records VALUES(0,11),(1,13);
            INSERT INTO doi_occurrences VALUES(0,'record_doi'),(1,'reference_doi');
        """)
    pin(monkeypatch, "CATALOG", catalog)
    bridge = tmp_path / "bridge.parquet"
    # Different column order, a duplicate locator, a missing ID and an unmatched ordinal.
    columns = dict(
        locator_role=["object", "object", "subject", "publications"],
        bacdive_id=[11, 11, 12, 13],
        row_number=[1, 1, 2, 3],
    )
    if change:
        change(columns)
    pq.write_table(pa.table(columns), bridge, row_group_size=2)
    pin(monkeypatch, "BRIDGE", bridge)
    gross = tmp_path / "gross.json"
    totals = dict(
        input_rows=4,
        any_explicit_locator=3,
        any_raw_record=2,
        any_bibliographic_locator=1,
        any_doi_locator=2,
        any_record_doi=1,
        any_reference_doi=1,
        any_bibliography_doi=0,
        any_text_candidate=0,
        no_explicit_locator=1,
        explicit_locator_no_raw_record=1,
    )
    if mismatch:
        identity["edge_member_sha256"] = "other"
    gross.write_text(
        json.dumps(
            dict(
                source_identity=identity,
                graph_occurrences=totals,
                catalog_sha256=mod.CATALOG,
                locator_sha256=mod.BRIDGE,
            )
        )
    )
    pin(monkeypatch, "GROSS_JOIN", gross)
    return tmp_path, bridge, catalog, gross, tmp_path / "summary.json"


@pytest.mark.parametrize("partition", [None, 0, 1])
def test_persisted_intersection(tmp_path, monkeypatch, partition):
    inputs = fixture_inputs(tmp_path, monkeypatch)
    out = inputs[-1]
    summary = mod.run(*inputs, partition=partition)
    assert summary == json.loads(out.read_bytes())
    assert out.stat().st_mode & 0o777 == 0o600
    assert summary["scientific_review_credit"] == 0
    assert summary["edge_member_sha256"] == "edges"
    assert summary["release_manifest_sha256"] == "release"
    counts = summary["graph_occurrences"]
    assert counts["gross"]["input_rows"] == (4 if partition is None else 2)
    assert counts["eligible"]["any_bibliographic_locator"] == (0 if partition == 0 else 1)
    assert counts["excluded"]["explicit_locator_no_raw_record"] == (0 if partition == 1 else 1)
    tokens = summary["locator_tokens"]
    assert tokens["eligible"]["object"] == (0 if partition == 1 else 2)
    assert tokens["eligible"]["publications"] == (0 if partition == 0 else 1)
    assert tokens["excluded"]["subject"] == (0 if partition == 1 else 1)
    out.write_bytes(b"previous")
    with pytest.raises(FileExistsError):
        mod.run(*inputs, partition=partition)
    assert out.read_bytes() == b"previous"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda c: c["locator_role"].__setitem__(0, "unknown"), "role"),
        (lambda c: c["locator_role"].__setitem__(0, None), "null"),
        (lambda c: c["bacdive_id"].__setitem__(0, None), "null"),
        (lambda c: c["row_number"].__setitem__(0, None), "null"),
        (lambda c: c.pop("row_number"), "row_number"),
        (lambda c: c.update(row_number=[1.0, 1.0, 2.0, 3.0]), "integer"),
    ],
)
def test_bad_pilot_bridge(tmp_path, monkeypatch, change, message):
    inputs = fixture_inputs(tmp_path, monkeypatch, change=change)
    with pytest.raises(ValueError, match=message):
        mod.run(*inputs, partition=0)
    assert not inputs[-1].exists()


@pytest.mark.parametrize("partition", [None, 1])
def test_missing_token_blocks_publication(tmp_path, monkeypatch, partition):
    inputs = fixture_inputs(tmp_path, monkeypatch)
    classify = mod.classify_batch

    def drop_token(*args):
        classify(*args)
        if args[0].size:
            args[-1]["eligible"]["publications"] -= 1

    monkeypatch.setattr(mod, "classify_batch", drop_token)
    with pytest.raises(ValueError, match="exhaust selected rows"):
        mod.run(*inputs, partition=partition)
    assert not inputs[-1].exists()


def test_mismatched_release_binding(tmp_path, monkeypatch):
    inputs = fixture_inputs(tmp_path, monkeypatch, mismatch=True)
    with pytest.raises(ValueError, match="release bindings"):
        mod.run(*inputs)
    assert not inputs[-1].exists()


@pytest.mark.parametrize("ordinal", [0, 3])
def test_batch_rejects_out_of_range_ordinal(ordinal):
    flags = np.zeros(2, dtype=np.uint8)
    with pytest.raises(ValueError, match="ordinal"):
        mod.classify_batch(
            np.array([ordinal]),
            np.array([11]),
            np.array(["object"]),
            1,
            np.array([True, False]),
            flags,
            np.array([11]),
            np.array([3]),
            {},
        )
    assert not flags.any()


@pytest.mark.parametrize("bad_ids", [[], ["10", "2"]])
def test_invalid_catalogue_ids(tmp_path, monkeypatch, bad_ids):
    catalog = tmp_path / "bad.sqlite"
    with closing(sqlite3.connect(catalog)) as db:
        db.executescript("""
            CREATE TABLE records(record_index INTEGER,bacdive_id TEXT);
            CREATE TABLE doi_occurrences(record_index INTEGER,role TEXT);
        """)
        db.executemany("INSERT INTO records VALUES (?,?)", enumerate(bad_ids))
        db.commit()
    pin(monkeypatch, "CATALOG", catalog)
    with pytest.raises(ValueError, match="catalogue"):
        mod.raw_flags(catalog)

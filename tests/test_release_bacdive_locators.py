"""Exercise the frozen-release locator bridge, including malformed tokens and identity pins."""

import importlib.util
import json
import sqlite3
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from kg_microbe_curation.identity import occurrence_id

SCRIPT = Path(__file__).parents[1] / "scripts/adhoc/bridge_release_bacdive_locators_20261209.py"
spec = importlib.util.spec_from_file_location("release_locators", SCRIPT)
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)
URL = "https://bacdive.dsmz.de/strain/"
PREFIX = "kgmicrobe.strain:bacdive_"


def inventory(tmp, corrupt_id=False):
    source = dict(
        manifest_sha256="a" * 64,
        edge_member="e.tsv",
        edge_member_sha256="b" * 64,
        source_rows=4,
        complete_export=True,
    )
    examples = [
        (PREFIX + "22", PREFIX + "23", "|".join([URL + "22", URL + "22", URL + "24"])),
        ("x", "y", URL + "0|" + URL + "23/?bad|doi:10.1234/a"),
        (PREFIX + "9223372036854775808", "x", " " + URL + "25 |http://bacdive.dsmz.de/strain/7"),
        ("x", "y", ""),
    ]
    rows = []
    for n, (subject, obj, publications) in enumerate(examples, 1):
        row_sha = f"{n:064x}"
        key = occurrence_id(
            manifest_sha256=source["manifest_sha256"],
            member=source["edge_member"],
            member_sha256=source["edge_member_sha256"],
            row_number=n,
            row_sha256=row_sha,
        )
        rows.append(
            dict(
                occurrence_id="bad" if corrupt_id and n == 2 else key,
                row_number=n,
                row_sha256=row_sha,
                subject=subject,
                object=obj,
                publications=publications,
            )
        )
    part = tmp / "part.parquet"
    pq.write_table(pa.Table.from_pylist(rows), part)
    manifest = tmp / "inventory.json"
    manifest.write_text(
        json.dumps(
            dict(
                source=source,
                rows=4,
                complete_population=True,
                partitions=[
                    dict(
                        path=part.name,
                        bytes=part.stat().st_size,
                        sha256=bridge.digest(part),
                        rows=4,
                    )
                ],
            )
        )
    )
    return manifest, rows


def test_occurrences_token_boundaries_multiset_and_join(tmp_path):
    manifest, rows = inventory(tmp_path)
    out = tmp_path / "out"
    summary = bridge.run(manifest, out, 0, bridge.digest(manifest))
    assert summary["counts"] == dict(
        input_rows=4,
        matched_rows=2,
        unmatched_rows=2,
        multiple_strain_rows=1,
        both_rows=1,
        endpoint_only_rows=0,
        publication_only_rows=1,
        locator_rows=6,
        distinct_bacdive_ids=4,
        subject_locators=1,
        object_locators=1,
        publications_locators=4,
        subject_rejected_tokens=1,
        object_rejected_tokens=0,
        publications_rejected_tokens=3,
    )
    locs = pq.read_table(out / "locators.parquet")
    assert locs.schema == bridge.SCHEMA
    keys = [(r["row_number"], r["bacdive_id"], r["locator_role"]) for r in locs.to_pylist()]
    assert keys == [
        (1, 23, "object"),
        (1, 22, "publications"),
        (1, 22, "publications"),
        (1, 24, "publications"),
        (1, 22, "subject"),
        (3, 25, "publications"),
    ]
    assert bridge.digest(out / "locators.parquet") == summary["sha256"]

    with sqlite3.connect(":memory:") as conn:
        conn.executescript("""CREATE TABLE locators(occurrence_id, row_number, bacdive_id, locator_role);
            CREATE TABLE records(record_index, bacdive_id);
            CREATE TABLE doi_occurrences(record_index, pointer, normalized_doi);
            INSERT INTO records VALUES (0,22),(1,22),(2,23);
            INSERT INTO doi_occurrences VALUES (0,'/a','10.0000/a'),(1,'/b','10.0000/b');""")
        conn.executemany(
            "INSERT INTO locators VALUES (?,?,?,?)",
            [tuple(r[name] for name in bridge.SCHEMA.names) for r in locs.to_pylist()],
        )
        linked = conn.execute(bridge.JOIN, [rows[0]["occurrence_id"]]).fetchall()
        assert len(linked) == 8
        assert {(r[3], r[4], r[6]) for r in linked} == {
            (22, 0, "10.0000/a"),
            (22, 1, "10.0000/b"),
            (23, 2, None),
            (24, None, None),
        }


def test_reject_changed_partition_and_inconsistent_identity(tmp_path):
    manifest, _ = inventory(tmp_path, corrupt_id=True)
    out = tmp_path / "out"
    with pytest.raises(ValueError, match="identity"):
        bridge.run(manifest, out, expected=bridge.digest(manifest))
    assert not out.exists()
    with (tmp_path / "part.parquet").open("ab") as f:
        f.write(b"extra")
    with pytest.raises(ValueError, match="Partition size"):
        bridge.run(manifest, out, expected=bridge.digest(manifest))
    assert not out.exists()


def test_join_aggregate_preserves_missing_and_ambiguous_raw_strains(tmp_path):
    path = SCRIPT.with_name("summarize_bacdive_locator_join_20261209.py")
    module_spec = importlib.util.spec_from_file_location("release_locator_aggregate", path)
    agg = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(agg)
    manifest, _ = inventory(tmp_path)
    bridge.run(manifest, tmp_path / "bridge", expected=bridge.digest(manifest))
    dbpath = tmp_path / "catalog.db"
    with sqlite3.connect(dbpath) as db:
        db.executescript("""CREATE TABLE records(record_index INTEGER PRIMARY KEY,bacdive_id);
            CREATE TABLE doi_occurrences(record_index, role, normalized_doi);
            CREATE TABLE metadata(key,value);
            INSERT INTO records VALUES (0,22),(1,22),(2,23);
            INSERT INTO doi_occurrences VALUES (0,'reference_doi','10.0000/a'),
                (1,'reference_doi','10.0000/a'),(1,'record_doi','10.0000/b');""")
        db.executemany(
            "INSERT INTO metadata VALUES (?,?)",
            [("schema_version", "1"), ("phase", "full"), ("raw_sha256", agg.RAW)],
        )
    receipt = tmp_path / "receipt.json"
    receipt.write_text(
        json.dumps(
            dict(
                verification="passed",
                phase="full",
                raw_sha256=agg.RAW,
                catalog_sha256=agg.file_hash(dbpath),
            )
        )
    )
    result = agg.summarize(tmp_path / "bridge", dbpath, receipt, tmp_path / "counts.json")
    assert result["strain_ids"] == dict(
        graph_strain_ids=4, missing_ids=2, unique_record_ids=1, duplicate_record_ids=1
    )
    graph = result["graph_occurrences"]
    assert (
        graph["any_raw_record"],
        graph["mixed_found_and_missing_ids"],
        graph["any_nonunique_raw_id"],
        graph["no_explicit_locator"],
        graph["no_raw_record_via_explicit_locator"],
    ) == (1, 1, 1, 2, 3)
    raw = result["catalog_reachable_from_explicit_ids"]
    assert (
        raw["raw_record_indices"],
        raw["raw_doi_occurrences"],
        raw["distinct_doi_keys"],
        raw["distinct_bibliographic_doi_keys"],
    ) == (3, 3, 2, 1)

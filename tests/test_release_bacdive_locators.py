"""Exercise the frozen-release locator bridge, including malformed tokens and identity pins."""

import importlib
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


def test_native_release_parity_and_independent_role_check(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    native = importlib.import_module("derive_bacdive_bridge_from_release_20261209")
    check = importlib.import_module("check_release_bacdive_bridge_20261209")
    manifest, rows = inventory(tmp_path)
    out = tmp_path / "out"
    pin = bridge.digest(manifest)
    monkeypatch.setattr(check, "PIN", pin)
    summary = bridge.run(manifest, out, 0, pin)
    assert check.verify(manifest, out, 0)["checked_locator_multiset_equal"]
    member = tmp_path / "merged-kg_edges.tsv"
    fields = ["subject", "object", "publications"]
    member.write_text("\t".join(fields) + "\n" + "".join(
        "\t".join(row[k] for k in fields) + "\n" for row in rows))
    descriptor = dict(rows=len(rows), bytes=member.stat().st_size, sha256=bridge.digest(member))
    release = tmp_path / "manifest.json"
    release.write_text(json.dumps(dict(members={member.name: descriptor})))
    monkeypatch.setattr(native, "RELEASE", bridge.digest(release))
    monkeypatch.setattr(native, "EDGE", descriptor["sha256"])
    monkeypatch.setattr(native, "TOTAL", len(rows))
    derived = tmp_path / "native"
    result = native.run(tmp_path, derived, 0)
    assert result["counts"] == summary["counts"]
    columns = ["row_number", "bacdive_id", "locator_role"]
    saved = out / "locators.parquet"
    assert pq.read_table(saved, columns=columns).equals(
        pq.read_table(derived / "locators.parquet", columns=columns))
    # An unrecognized role outside the replay shard must still fail the global check.
    table = pq.read_table(saved)
    extra = dict(table.to_pylist()[0], row_number=5, locator_role="unknown")
    pq.write_table(pa.concat_tables([table, pa.Table.from_pylist([extra], schema=table.schema)]), saved)
    summary.update(sha256=bridge.digest(saved), bytes=saved.stat().st_size)
    summary["counts"]["locator_rows"] += 1
    (out / "manifest.json").write_text(json.dumps(summary))
    with pytest.raises(ValueError, match="role counts"):
        check.verify(manifest, out, 0)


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


@pytest.fixture
def join_inputs(tmp_path, monkeypatch):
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
    folder = tmp_path / "bridge"
    monkeypatch.setattr(agg, "RELEASE", "a" * 64)
    monkeypatch.setattr(agg, "MEMBER", "b" * 64)
    monkeypatch.setattr(agg, "RELEASE_ROWS", 4)
    monkeypatch.setattr(agg, "INVENTORY", bridge.digest(manifest))
    monkeypatch.setattr(agg, "CATALOG", bridge.digest(dbpath))
    monkeypatch.setattr(agg, "CATALOG_READBACK", bridge.digest(receipt))
    monkeypatch.setitem(
        agg.PHASES,
        "canary",
        dict(
            partition_index=0,
            partition_count=1,
            first_row=1,
            last_row=4,
            parquet=bridge.digest(folder / "locators.parquet"),
            manifests=(bridge.digest(folder / "manifest.json"),),
        ),
    )
    return agg, folder, dbpath, receipt, tmp_path / "counts.json"


def test_join_aggregate_preserves_missing_and_ambiguous_raw_strains(join_inputs):
    agg, folder, dbpath, receipt, out = join_inputs
    result = agg.summarize(folder, dbpath, receipt, out, "canary")
    assert result["phase"] == "canary"
    assert result["source_identity"]["partition_index"] == 0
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


def test_reject_pilot_as_full(join_inputs):
    agg, folder, dbpath, receipt, out = join_inputs
    with pytest.raises(ValueError, match="Unaccepted full bridge"):
        agg.summarize(folder, dbpath, receipt, out, "full")
    assert not out.exists()


def test_reject_same_size_bridge_and_self_declared_hash(join_inputs):
    agg, folder, dbpath, receipt, out = join_inputs
    data = folder / "locators.parquet"
    blob = bytearray(data.read_bytes())
    blob[len(blob) // 2] ^= 1
    data.write_bytes(blob)
    with pytest.raises(ValueError, match="Input readback or SHA"):
        agg.summarize(folder, dbpath, receipt, out, "canary")
    metadata = folder / "manifest.json"
    changed = json.loads(metadata.read_bytes())
    changed["sha256"] = bridge.digest(data)
    metadata.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match="Unaccepted canary bridge"):
        agg.summarize(folder, dbpath, receipt, out, "canary")
    assert not out.exists()


def test_refuse_duplicate_occurrence_identity_even_with_fixture_pin(join_inputs):
    agg, folder, dbpath, receipt, out = join_inputs
    data = folder / "locators.parquet"
    rows = pq.read_table(data).to_pylist()
    rows[-1]["occurrence_id"] = rows[0]["occurrence_id"]
    pq.write_table(pa.Table.from_pylist(rows, schema=bridge.SCHEMA), data)
    metadata = folder / "manifest.json"
    changed = json.loads(metadata.read_bytes())
    changed["sha256"] = bridge.digest(data)
    metadata.write_text(json.dumps(changed))
    agg.PHASES["canary"].update(manifests=(bridge.digest(metadata),), parquet=bridge.digest(data))
    with pytest.raises(ValueError, match="not one-to-one"):
        agg.summarize(folder, dbpath, receipt, out, "canary")
    assert not out.exists()


def test_join_queries_verified_copies_if_source_paths_are_replaced(join_inputs, monkeypatch):
    agg, folder, dbpath, receipt, out = join_inputs
    originals = {dbpath, folder / "locators.parquet"}
    replaced = set()
    copy = agg.shutil.copyfile

    def copy_then_replace(source, destination):
        copy(source, destination)
        replacement = source.with_suffix(".replacement")
        replacement.write_bytes(b"other source revision")
        replacement.replace(source)
        replaced.add(source)

    monkeypatch.setattr(agg.shutil, "copyfile", copy_then_replace)
    result = agg.summarize(folder, dbpath, receipt, out, "canary")
    assert replaced == originals
    assert all(path.read_bytes() == b"other source revision" for path in replaced)
    assert result["catalog_reachable_from_explicit_ids"]["raw_doi_occurrences"] == 3
    assert json.loads(out.read_bytes()) == result

"""Synthetic comparison and input-integrity checks for the field-group alternatives audit."""

import csv
import gzip
import hashlib
import importlib.util
import json
import sqlite3
import zlib
from pathlib import Path

import pytest
from kg_microbe_curation.identity import occurrence_id

from edgemech.storage.parquet import file_hash

SCRIPT = Path(__file__).parents[1] / "scripts/adhoc/compare_field_witness_groups_20261213.py"
spec = importlib.util.spec_from_file_location("field_groups", SCRIPT)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
KEY_A, KEY_B = "test-work-A", "test-work-B"


def write_json(path, data):
    path.write_text(json.dumps(data))


def tabular(path, headings, records):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "wt", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(headings.split())
        writer.writerows(records)


def pin(path):
    return {"file": path.name, "sha256": file_hash(path)}


def fixture(root, fault=None):
    release = root / "edges.tsv"
    physical = [b"p\ts\n", b"q\ts\n", b"p\ts\n", b"q\tu\n"]
    release.write_bytes(b"predicate\tprimary_knowledge_source\n" + b"".join(physical))
    manifest = root / "release.json"
    write_json(manifest, {"members": {release.name: {"rows": 4, "bytes": release.stat().st_size,
                                                     "sha256": file_hash(release)}}})
    identities = {}
    for ordinal, raw in enumerate(physical, 1):
        row_hash = hashlib.sha256(raw).hexdigest()
        oid = occurrence_id(manifest_sha256=file_hash(manifest), member=release.name,
                            member_sha256=file_hash(release), row_number=ordinal, row_sha256=row_hash)
        identities[ordinal] = (ordinal, oid, row_hash)
    bits = b"\x05" if fault == "ineligible" else b"\x07"
    shard = root / "bits.z"
    shard.write_bytes(zlib.compress(bits))
    eligible = bits[0].bit_count()
    scope = root / "scope.json"
    write_json(scope, {"format": "v2" if fault == "format" else "edgemech-release-eligibility/v1",
                       "encoding": "MSB-first" if fault == "encoding" else audit.BITMAP_ENCODING,
                       "edge_member_sha256": file_hash(release),
                       "release_manifest_sha256": file_hash(manifest), "occurrences": 4,
                       "eligible": eligible, "excluded": 4 - eligible, "partitions": [{
                           **pin(shard), "first": 1, "last": 4, "eligible": eligible,
                           "excluded": 4 - eligible, "bitmap_sha256": hashlib.sha256(bits).hexdigest()
                       }]})
    ids = dict(identities)
    if fault == "row":
        ids[2] = (2, ids[2][1], "f" * 64)
    if fault == "occurrence":
        ids[2] = (2, ids[1][1], ids[2][2])
    lookup = root / "lookup.sqlite"
    represented = (3, ids[1][1], ids[3][2]) if fault == "represented" else ids[3]
    with sqlite3.connect(lookup) as db:
        db.execute("CREATE TABLE lookup(ordinal,occurrence_id,row_sha256,doi,sole_or_all)")
        db.executemany("INSERT INTO lookup VALUES (?,?,?,?,?)",
                       [(*ids[1], KEY_A, 1), (*ids[2], KEY_A, 1),
                        (*ids[1], KEY_B, 1), (*ids[4], KEY_B, 0),
                        (*represented, "test-reviewed", 1)])
    supplement = root / "extra.tsv"
    tabular(supplement, "ordinal occurrence_id row_sha256 doi attribution",
            [(*ids[1 if fault == "duplicate" else 2], KEY_B, "unique_source_field")])
    census = root / "census.tsv"
    census.write_text("\t".join(map(str, [*ids[3], "authored"])) + "\n")
    field = root / "field.json"
    write_json(field, {"map": pin(lookup), "supplement": pin(supplement), "census": pin(census)})
    chosen = root / "chosen.tsv"
    tabular(chosen, "doi ordinal occurrence_id row_sha256",
            [(KEY_A, *ids[3 if fault == "chosen" else 1]), (KEY_B, *ids[1])])
    witnesses = root / "witnesses.tsv.gz"
    tabular(witnesses, "scope doi indexed_pairs sole_or_all_pairs already_enrolled_pairs "
            "witness_ordinal occurrence_id row_sha256 witness_in_census",
            [("all_keys", KEY_A, 2, 1 if fault == "count" else 2, 0, *ids[1], 0),
             ("all_keys", KEY_B, 3, 2, 0, *ids[2], 0),
             ("all_keys", "test-reviewed", 1, 1, 1, *ids[3], 1)])
    groups = root / "groups.tsv"
    tabular(groups, "source predicate eligible authored historical authored_and_historical "
            "public_report_only documented_or_reported outside_documented_or_reported",
            [("s", "p", 2, int(fault != "group"), 0, 0, 0, 1, 1),
             ("s", "q", 1, 0, 0, 0, 0, 0, 1)])
    inputs = root / "inputs.json"
    write_json(inputs, {k: pin(path) for k, path in dict(chosen=chosen, witnesses=witnesses,
                        groups=groups, field_inputs=field, release_manifest=manifest,
                        eligibility=scope).items()})
    return inputs


def test_unchosen_group_and_shared_ordinals(tmp_path):
    inputs = fixture(tmp_path)
    for mode in (KEY_A, None):
        output = tmp_path / ("full" if mode is None else "pilot")
        audit.run(tmp_path, inputs, file_hash(inputs), "edges.tsv", mode, output)
        summary = json.loads((output / "summary.json").read_text())
        count = 2 if mode is None else 1
        assert summary["zero_authored_chosen_groups"] == 0
        assert summary["zero_authored_all_strict_groups"] == 1
        assert summary["dois_spanning_multiple_groups"] == count
        assert summary["distinct_strict_originals"] == 2
        assert summary["strict_original_doi_pairs"] == 2 * count
        assert summary["zero_authored_distinct_all_strict_dois"] == count
        assert summary["zero_authored_distinct_all_strict_originals"] == 1
        assert summary["dois_reaching_zero_authored_groups_only_via_unchosen"] == count
        with (output / "groups.tsv").open() as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        assert rows[1]["chosen_dois"] == "0"
        assert rows[1]["all_strict_dois"] == str(count)
        assert rows[1]["all_strict_originals"] == "1"


@pytest.mark.parametrize(("fault", "error"), [
    ("row", "Physical identity mismatch"), ("occurrence", "Physical identity mismatch"),
    ("ineligible", "Excluded physical witness"), ("duplicate", "Duplicate field pair"),
    ("count", "Field count mismatch"), ("chosen", "not a strict candidate"),
    ("group", "Group census mismatch"), ("represented", "Contradictory field identity"),
    ("format", "Unsupported eligibility bitmap format"),
    ("encoding", "Unsupported eligibility bitmap format"),
])
def test_failure_never_publishes_partial_results(tmp_path, fault, error):
    inputs = fixture(tmp_path, fault)
    with pytest.raises(ValueError, match=error):
        audit.run(tmp_path, inputs, file_hash(inputs), "edges.tsv", None, tmp_path / "result")
    assert not (tmp_path / "result").exists()


def test_rejects_changed_source_after_pinning(tmp_path):
    inputs = fixture(tmp_path)
    (tmp_path / "chosen.tsv").write_text("changed")
    with pytest.raises(ValueError, match="Wrong input hash"):
        audit.run(tmp_path, inputs, file_hash(inputs), "edges.tsv", KEY_A, tmp_path / "result")

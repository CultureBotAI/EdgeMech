"""Exercise provenance guards for held DOI queries, EdgeMech #321, 2026-12-12."""

import gzip
import json
import zlib
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import pytest
from kg_microbe_curation.identity import occurrence_id

SCRIPT = (
    Path(__file__).resolve().parents[1] / "scripts/adhoc/check_held_doi_field_coverage_20261212.py"
)
SPEC = spec_from_file_location("held_doi_field", SCRIPT)
audit = module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


def test_census_cannot_label_enrolled_original_outside(tmp_path):
    path = tmp_path / "census.tsv"
    path.write_text("1\tocc\trow\toutside\n")
    with pytest.raises(ValueError, match="census record"):
        audit.read_census(path)


def test_holdings_scope_and_false_payload(tmp_path):
    holdings = tmp_path / "holdings.tsv.gz"
    table = (
        "doi\tmeasurement\tm1_body\tm1_bytes\tm5_body\tm5_bytes\tfield_coverage\n"
        "a\tnative\t1\t1\t0\t0\tretained\n"
        "b\texternal\t1\t1\t0\t0\tother\n"
        "c\tunmeasured\t\t\t\t\tother\n"
    )
    with gzip.open(holdings, "wt") as stream:
        stream.write(table)
    assert list(audit.body_rows(holdings, None)) == ["a"]
    with gzip.open(holdings, "wt") as stream:
        stream.write(table.replace("a\tnative\t1\t1", "a\tnative\t1\t0"))
    with pytest.raises(ValueError, match="flags"):
        audit.body_rows(holdings, None)


def test_exact_occurrence_and_scope_required(tmp_path):
    def save(name, value):
        path = tmp_path / name
        path.write_text(json.dumps(value))
        return path

    member = "merged-kg_edges.tsv"
    first = b"1\tp\t2\r\n"
    release = b"s\tp\to\r\n" + first + b"2\tp\t3\n"
    (tmp_path / member).write_bytes(release)
    data_sha = audit.digest(release)
    manifest = save("release.json", {"members": {member: {"sha256": data_sha, "rows": 2}}})
    manifest_sha = audit.digest(manifest.read_bytes())
    compressed = zlib.compress(b"\x01")
    (tmp_path / "part").write_bytes(compressed)
    scope = save(
        "scope.json",
        {
            "phase": "full",
            "edge_member_sha256": data_sha,
            "release_manifest_sha256": manifest_sha,
            "partitions": [
                {
                    "first": 1,
                    "last": 2,
                    "file": "part",
                    "sha256": audit.digest(compressed),
                    "bitmap_sha256": audit.digest(b"\x01"),
                }
            ],
        },
    )
    receipt = save(
        "receipt.json",
        {
            "selected_manifest_sha256": audit.digest(scope.read_bytes()),
            "compared_every_ordinal_to_source": True,
            "disjoint_and_exhaustive": True,
        },
    )
    args = SimpleNamespace(
        scope=scope,
        release_manifest=manifest,
        receipt=receipt,
        receipt_sha256=audit.digest(receipt.read_bytes()),
    )
    exact_hash = audit.digest(first)
    occ = occurrence_id(
        manifest_sha256=manifest_sha,
        member=member,
        member_sha256=data_sha,
        row_number=1,
        row_sha256=exact_hash,
    )
    assert audit.verify_physical(args, {1: (occ, exact_hash)})["count"] == 1
    with pytest.raises(ValueError, match="Excluded"):
        audit.verify_physical(args, {2: (occ, exact_hash)})
    with pytest.raises(ValueError, match="Wrong physical identity"):
        audit.verify_physical(args, {1: (occ, audit.digest(first.rstrip()))})

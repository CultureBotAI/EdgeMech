"""Exercise the offline field-work selector with small synthetic ledgers and release rows."""

import csv
import gzip
import hashlib
import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/adhoc/select_unreviewed_m5_field_works_20261213.py"
FIELD_HEADER = "ordinal\toccurrence_id\trow_sha256\tdoi\n"
COVERAGE_HEADER = (
    "doi\tqualified_field\tqualified_field_in_census\tqualified_field_in_census_public_m5"
    "\tstrict_reviewed_pair_public_m5\n"
)


@pytest.fixture
def source_files(tmp_path):
    groups = ["a", "b", "c", "a", "b", "c", "c", "biolink:subclass_of", "d"]
    release_rows = [f"producer\t{group}\trow-{n}\n" for n, group in enumerate(groups, 1)]
    identities = {
        n: f"{n}\tsynthetic-occurrence-{n}\t{hashlib.sha256(row.encode()).hexdigest()}"
        for n, row in enumerate(release_rows, 1)
    }
    contents = {
        "release": "primary_knowledge_source\tpredicate\tvalue\n" + "".join(release_rows),
        "coverage": COVERAGE_HEADER + "alpha\t5\t1\t1\t0\nbeta\t2\t0\t0\t0\n"
        "enrolled\t1\t1\t1\t0\nreviewed\t1\t1\t1\t1\n",
        "mixed": f"{identities[1]}\tauthored\n{identities[2]}\tm1_only_six_axis\n"
        f"{identities[3]}\thistorical_only\n",
        "public": f"{identities[1]}\tauthored\n{identities[3]}\thistorical_only\n",
        "seven": FIELD_HEADER + "".join(
            f"{identities[n]}\t{doi}\n" for doi, ordinals in
            [("alpha", [1, 4, 5, 6, 8]), ("beta", [4, 5]), ("enrolled", [1])]
            for n in ordinals
        ),
        "catalogue": FIELD_HEADER.rstrip("\n") + "\tattribution\n"
        + f"{identities[6]}\talpha\tunique_source_field\n"
        + f"{identities[7]}\talpha\tunique_source_field\n"
        + f"{identities[9]}\talpha\talternative_fields_different_numbered_sources\n",
    }
    paths = {}
    for name, content in contents.items():
        path = tmp_path / (name + (".tsv.gz" if name == "seven" else ".tsv"))
        if name == "seven":
            path.write_bytes(gzip.compress(content.encode()))
        else:
            path.write_text(content, encoding="utf-8")
        paths[name] = path
    return paths


def pin(paths):
    manifest = paths["release"].with_name("inputs.json")
    manifest.write_text(json.dumps({
        name: {"path": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        for name, path in paths.items()
    }), encoding="utf-8")
    return manifest


def run(manifest, output, *args, check=True):
    return subprocess.run([sys.executable, str(SCRIPT), "--manifest", str(manifest),
                           "--output", str(output), *args], check=check, capture_output=True,
                          text=True)


def test_pilot_and_full_rank_only_outside_non_subclass_witnesses(source_files, tmp_path):
    manifest = pin(source_files)
    pilot, full = tmp_path / "pilot.tsv", tmp_path / "full.tsv"
    run(manifest, pilot, "--doi", "alpha")
    run(manifest, full)
    with full.open() as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    assert [row["doi"] for row in rows] == ["alpha", "beta", "enrolled"]
    assert pilot.read_bytes().splitlines() == full.read_bytes().splitlines()[:2]
    assert [row["ordinal"] for row in rows] == ["6", "5", ""]
    assert [row["outside_mixed"] for row in rows] == ["4", "2", "0"]
    assert [row["group_has_public_m5_authored"] for row in rows] == ["0", "0", ""]
    assert [row["group_has_mixed_authored"] for row in rows] == ["0", "1", ""]
    assert rows[0]["occurrence_id"] == "synthetic-occurrence-6"
    assert rows[0]["row_sha256"] == hashlib.sha256(b"producer\tc\trow-6\n").hexdigest()
    before = full.read_bytes()
    assert run(manifest, full, check=False).returncode != 0
    assert full.read_bytes() == before


@pytest.mark.parametrize(("input_name", "old", "new", "error"), [
    ("coverage", "alpha\t5", "alpha\t4", "Field/census totals differ"),
    ("coverage", "reviewed\t1", "reviewed\t-1", "Invalid coverage counts"),
    ("coverage", "reviewed\t1", "alpha\t1", "Repeated or empty work"),
    ("catalogue", "synthetic-occurrence-6", "different-occurrence", "Conflicting field identities"),
    ("catalogue", "unique_source_field", "unknown_attribution", "Unknown catalogue attribution"),
    ("mixed", "m1_only_six_axis", "typo", "Unknown case role"),
    ("mixed", "\tauthored", "\thistorical_only", "Public authored role missing"),
    ("public", "historical_only", "m1_only_six_axis", "M1-only role in public"),
    ("public", "synthetic-occurrence-1", "another-occurrence-1", "Public census mismatch"),
    ("release", "row-6", "changed row-6", "Physical row hash mismatch"),
])
def test_inconsistent_pinned_data_cannot_publish(source_files, tmp_path, input_name, old, new, error):
    path = source_files[input_name]
    path.write_text(path.read_text().replace(old, new), encoding="utf-8")
    output = tmp_path / "out.tsv"
    result = run(pin(source_files), output, check=False)
    assert result.returncode != 0 and error in result.stderr
    assert not output.exists()


@pytest.mark.parametrize("input_name", ["coverage", "release"])
def test_rejects_changed_file_digest(source_files, tmp_path, input_name):
    manifest = pin(source_files)
    with source_files[input_name].open("ab") as stream:
        stream.write(b"unbound extra row\n")
    output = tmp_path / "out.tsv"
    result = run(manifest, output, check=False)
    assert result.returncode != 0 and "digest" in result.stderr
    assert not output.exists()


@pytest.mark.parametrize(("table", "header"), [
    ("coverage", "unknown\n"),
    ("coverage", COVERAGE_HEADER.rstrip("\n") + "\tdoi\n"),
    ("catalogue", FIELD_HEADER),
    ("seven", "ordinal\tdoi\n"),
])
def test_validate_headers_even_for_empty_tables(source_files, tmp_path, table, header):
    data = header.encode()
    source_files[table].write_bytes(gzip.compress(data) if table == "seven" else data)
    output = tmp_path / "out.tsv"
    result = run(pin(source_files), output, check=False)
    assert result.returncode != 0 and "Invalid TSV header" in result.stderr
    assert not output.exists()


def test_valid_empty_coverage_produces_a_header(source_files, tmp_path):
    source_files["coverage"].write_text(COVERAGE_HEADER, encoding="utf-8")
    output = tmp_path / "out.tsv"
    run(pin(source_files), output)
    assert output.read_text().splitlines() == [
        "doi\tqualified\tin_mixed\tin_public_m5\toutside_mixed\tordinal\toccurrence_id\t"
        "row_sha256\tsource\tpredicate\tgroup_has_public_m5_authored\tgroup_has_mixed_authored"
    ]


@pytest.mark.parametrize("compressed", [False, True])
def test_verified_stream_survives_replacement_of_its_source(tmp_path, compressed):
    pinned_text = runpy.run_path(str(SCRIPT))["pinned_text"]
    content = b"original\n"
    source = tmp_path / ("ledger.tsv.gz" if compressed else "ledger.tsv")
    original = gzip.compress(content) if compressed else content
    source.write_bytes(original)
    with pinned_text(source, hashlib.sha256(original).hexdigest()) as stream:
        replacement = tmp_path / "new-data"
        replacement.write_bytes(b"replacement\n")
        replacement.replace(source)
        assert stream.read() == content.decode()

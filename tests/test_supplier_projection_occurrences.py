"""Independent synthetic checks of supplier projections and alternate physical release rows."""

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[1] / "scripts/adhoc/check_supplier_projection_occurrences.py"
)
KEYS = ["subject", "predicate", "object", "primary_knowledge_source"]


def setup_tables(root, duplicate=False):
    source = root / "supplier.tsv"
    source.write_text("\t".join(KEYS + ["value"]) + "\na\tp\tb\ttest\tx\n")
    ontology = root / "ontology.tsv"
    ontology.write_text(source.read_text())
    positions = root / "positions.tsv"
    positions.write_text(
        "\t".join(["source", "line", *KEYS, "ontology_occurrences"])
        + "\nsupplier.tsv\t2\ta\tp\tb\ttest\t1\n"
    )
    release = root / "release.tsv"
    release.write_text(
        "object\tsubject\tvalue\tprimary_knowledge_source\tpredicate\n"
        + "b\ta\tx\ttest\tp\n"
        + "b\ta\t"
        + ("x" if duplicate else "y")
        + "\ttest\tp\n"
    )
    flags = root / "flags.bin"
    flags.write_bytes(bytes((0, 3)))
    manifest = root / "scope.json"
    manifest.write_text(
        json.dumps(
            dict(
                release_member=release.name,
                first_ordinal=1,
                bits={"eligible": 1},
                release_sha256=hashlib.sha256(release.read_bytes()).hexdigest(),
                status_bytes=2,
                status_sha256=hashlib.sha256(flags.read_bytes()).hexdigest(),
            )
        )
    )
    return [
        sys.executable,
        str(SCRIPT),
        "--producers",
        str(root),
        "--ontology",
        str(ontology),
        "--positions",
        str(positions),
        "--release",
        str(release),
        "--flags",
        str(flags),
        "--scope",
        str(manifest),
        "--release-manifest-sha256",
        "a" * 64,
        "--out",
        str(root / "result"),
    ]


def test_same_key_and_distinct_values(tmp_path):
    call = setup_tables(tmp_path)
    subprocess.run(call, check=True)
    output = tmp_path / "result"
    with (output / "source-to-exact-target.tsv").open() as stream:
        records = list(csv.DictReader(stream, delimiter="\t"))
    assert len(records) == 1
    assert (records[0]["september_ordinal"], records[0]["eligibility_bit"]) == ("1", "0")
    summary = json.loads((output / "summary.json").read_text())
    assert summary["all_matching_release_ordinals"] == 2
    assert summary["eligible_candidate_ordinals"] == 1
    assert summary["difference_sets"]["supplier.tsv value"] == 1
    assert subprocess.run(call, capture_output=True).returncode != 0
    assert json.loads((output / "summary.json").read_text()) == summary


def test_ambiguous_exact_target_keeps_output_absent(tmp_path):
    result = subprocess.run(setup_tables(tmp_path, duplicate=True), capture_output=True, text=True)
    assert result.returncode and "expected one exact target" in result.stderr
    assert not (tmp_path / "result").exists()


def test_two_source_rows_in_one_supplier(tmp_path):
    call = setup_tables(tmp_path)
    with (tmp_path / "positions.tsv").open("a") as stream:
        stream.write("supplier.tsv\t3\ta\tp\tb\ttest\t1\n")
    with (tmp_path / "supplier.tsv").open("a") as stream:
        stream.write("a\tp\tb\ttest\ty\n")
    subprocess.run(call, check=True)
    result = json.loads((tmp_path / "result/summary.json").read_text())
    assert result["keys_in_multiple_suppliers"] == 0
    assert result["source_rows_per_key_distribution"] == {"2": 1}
    assert result["supplier_rows_by_key_multiplicities"] == {"1supplier/2release": 2}


def test_duplicate_release_column_cannot_prove_equality(tmp_path):
    call = setup_tables(tmp_path)
    release = tmp_path / "release.tsv"
    lines = release.read_text().splitlines()
    release.write_text(
        "\n".join(["value\t" + lines[0], *["other\t" + line for line in lines[1:]]]) + "\n"
    )
    scope = tmp_path / "scope.json"
    manifest = json.loads(scope.read_text())
    manifest["release_sha256"] = hashlib.sha256(release.read_bytes()).hexdigest()
    scope.write_text(json.dumps(manifest))
    result = subprocess.run(call, capture_output=True, text=True)
    assert result.returncode and "duplicate column name" in result.stderr
    assert not (tmp_path / "result").exists()

"""Exercise the zero-new-work citation CLI on synthetic September-format inputs."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

CLI = Path(__file__).parents[1] / "scripts/adhoc/append_local_no_work_citation.py"
HEADER = (
    "subject predicate object relation primary_knowledge_source knowledge_level agent_type "
    "description g_l go_reference_context has_percentage mmol_l original_object original_subject "
    "prego_channel prego_direct_flag prego_evidence prego_evidence_class prego_evidence_url "
    "prego_score prego_source publications source_assertion_id source_citation source_citation_base64 "
    "source_column source_record unit value value_encoding"
).split()
INDEX_COLUMNS = (
    "ordinal occurrence_id row_sha256 primary_knowledge_source census_role report_group "
    "record_resolution report_path report_sha256"
).split()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tsv(fields):
    return "\t".join(map(str, fields)) + "\n"


def write_json(path, value):
    path.write_text(json.dumps(value) + "\n")


def seal(directory):
    files = sorted(path for path in directory.rglob("*") if path.is_file())
    manifest = directory / "HANDOFF.sha256"
    manifest.write_text(
        "".join(
            f"{sha(path.read_bytes())}  {path.relative_to(directory)}\n"
            for path in files
            if path != manifest
        )
    )
    return sha(manifest.read_bytes())


def prepare(root, release_fields=None):
    previous, output = root / "previous", root / "output"
    previous.mkdir()
    (output / "lookups").mkdir(parents=True)
    old_report = previous / "case-1.json"
    write_json(old_report, {"ordinal": 1})
    old_hash = sha(old_report.read_bytes())
    old_identity = (1, "occurrence-1", sha(b"previous-row\n"))
    old_case = {
        **dict(zip(INDEX_COLUMNS[:3], old_identity, strict=True)),
        "primary_knowledge_source": "infores:metatraits",
        "census_role": "authored",
        "report_group": "prior",
        "record_resolution": "no_explicit_locator",
        "report_path": "previous/case-1.json",
        "report_sha256": old_hash,
    }
    old_index = {"originals": [old_case], "all_1": {}, "authored_1": {}}
    write_json(previous / "index-1.json", old_index)
    (previous / "index-1.tsv").write_text(
        tsv(INDEX_COLUMNS) + tsv(old_case[k] for k in INDEX_COLUMNS)
    )
    (previous / "reports-1.sha256").write_text(f"{old_hash}  previous/case-1.json\n")
    (previous / "resolved-1-relative.sha256").write_text(f"{old_hash}  case-1.json\n")
    (previous / "case-index-1.tsv").write_text(
        tsv(("ordinal", "occurrence_id", "row_sha256", "path_base", "path", "sha256"))
        + tsv((*old_identity, "B", "previous/case-1.json", old_hash))
    )
    (previous / "case-to-work.tsv").write_bytes(b"")
    (previous / "direct-counts.tsv").write_text(
        tsv(("direct_originals", "field_bindings", "literal_doi_keys", "acquisition_works"))
        + tsv((0, 0, 0, 0))
    )

    fields = dict.fromkeys(HEADER, "")
    fields.update(
        subject="NCBITaxon:2",
        predicate="biolink:has_attribute",
        object="METPO:1001101",
        primary_knowledge_source="infores:metatraits",
    )
    fields.update(release_fields or {})
    data = tsv(fields[key] for key in HEADER)
    (root / "release.tsv").write_text(tsv(HEADER) + data)
    identity = {"ordinal": 2, "occurrence_id": "occurrence-2", "row_sha256": sha(data.encode())}
    report = output / "lookups/case-2.json"
    write_json(
        report,
        {
            **identity,
            "scope_disposition": "eligible",
            "record_resolution": "no_explicit_locator",
            "release_locators": [],
            "unresolved_release_inputs": [],
            "strains": [],
        },
    )
    write_json(
        root / "source.json",
        {
            **identity,
            "task": 210,
            "primary_knowledge_source": "infores:metatraits",
            "new_direct_bindings": 0,
            "new_doi_keys": 0,
            "lookup_sha256": sha(report.read_bytes()),
        },
    )
    for suffix, role in (("exact", ("authored",)), ("authored", ())):
        old_line = tsv((*old_identity, *role))
        (root / f"old-{suffix}.tsv").write_text(old_line)
        (root / f"new-{suffix}.tsv").write_text(
            old_line + tsv((2, identity["occurrence_id"], identity["row_sha256"], *role))
        )


def invoke(root):
    previous = root / "previous"
    return subprocess.run(
        [
            sys.executable,
            "-B",
            CLI,
            "--root",
            root,
            "--previous",
            previous,
            "--output",
            root / "output",
            "--old",
            root / "old-exact.tsv",
            root / "old-authored.tsv",
            "--new",
            root / "new-exact.tsv",
            root / "new-authored.tsv",
            "--release",
            root / "release.tsv",
            "--source-note",
            root / "source.json",
            "--predecessor-sha256",
            seal(previous),
        ],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    ("cell", "literal"),
    [
        ("publications", "doi:10.1099/00207713-41-1-74"),
        ("publications", "PMID:27549662"),
        ("object", "doi:10.1099/00207713-41-1-74"),
        ("prego_evidence", "PMID:27549662"),
        ("source_citation", "Printed catalogue, p. 12"),
    ],
)
def test_reject_release_identifier_or_citation_without_bacdive_locator(tmp_path, cell, literal):
    prepare(tmp_path, {cell: literal})
    result = invoke(tmp_path)
    assert result.returncode != 0
    assert "Release contains citation data or a work identifier" in result.stderr
    assert not (tmp_path / "output/HANDOFF.sha256").exists()


@pytest.mark.parametrize("change", ["reordered-header", "missing-terminal-LF"])
def test_bind_full_release_header_and_physical_row_bytes(tmp_path, change):
    prepare(tmp_path)
    release = tmp_path / "release.tsv"
    header, row = release.read_bytes().splitlines(keepends=True)
    if change == "reordered-header":
        header = header.replace(b"subject\tpredicate\t", b"predicate\tsubject\t", 1)
    else:
        row = row.removesuffix(b"\n")
    release.write_bytes(header + row)
    result = invoke(tmp_path)
    assert result.returncode != 0
    assert "Release header or physical row differs" in result.stderr


def test_bind_source_note_to_physical_release_source(tmp_path):
    prepare(tmp_path)
    source = tmp_path / "source.json"
    note = json.loads(source.read_text())
    note["primary_knowledge_source"] = "infores:other"
    write_json(source, note)
    result = invoke(tmp_path)
    assert result.returncode != 0
    assert "Release source differs" in result.stderr


@pytest.mark.parametrize("column", [1, 2], ids=["occurrence-id", "row-hash"])
def test_reject_mismatched_authored_identity_even_with_correct_report_pin(tmp_path, column):
    prepare(tmp_path)
    index = tmp_path / "previous/case-index-1.tsv"
    header, row = index.read_text().splitlines()
    fields = row.split("\t")
    fields[column] = "different-identity" if column == 1 else sha(b"different-row\n")
    index.write_text(header + "\n" + tsv(fields))
    result = invoke(tmp_path)
    assert result.returncode != 0
    assert "Authored report identity or bytes differ" in result.stderr
    assert not (tmp_path / "output/HANDOFF.sha256").exists()


def test_failed_ledger_verification_leaves_only_lookup_and_allows_retry(tmp_path):
    prepare(tmp_path)
    new_ledger = tmp_path / "new-exact.tsv"
    valid = new_ledger.read_bytes()
    new_ledger.write_bytes(valid.replace(b"occurrence-2", b"wrong-identity"))
    result = invoke(tmp_path)
    assert result.returncode != 0
    output = tmp_path / "output"
    assert {p.relative_to(output).as_posix() for p in output.rglob("*") if p.is_file()} == {
        "lookups/case-2.json"
    }

    new_ledger.write_bytes(valid)
    retried = invoke(tmp_path)
    assert retried.returncode == 0, retried.stderr
    assert json.loads(retried.stdout)["reports_verified"] == 2
    index = json.loads((output / "index-2.json").read_text())
    assert [entry["ordinal"] for entry in index["originals"]] == [1, 2]
    assert index["originals"][1]["release_literal_identifiers"] == []
    for line in (output / "HANDOFF.sha256").read_text().splitlines():
        digest, name = line.split("  ", 1)
        assert sha((output / name).read_bytes()) == digest

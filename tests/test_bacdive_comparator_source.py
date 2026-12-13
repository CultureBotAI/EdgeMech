"""Exercise the single-case comparator reader with a synthetic released edge."""

import csv
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest
from kg_microbe_curation.identity import occurrence_id

SCRIPT = (
    Path(__file__).resolve().parents[1] / "scripts/adhoc/read_bacdive_comparator_case_20261213.py"
)
spec = importlib.util.spec_from_file_location("comparator_case", SCRIPT)
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)


def write_table(path, rows):
    with path.open("w", newline="") as handle:
        csv.writer(handle, delimiter="\t", lineterminator="\n").writerows(rows)


def write_comparison(root, entry):
    write_table(root / "paper-and-field.tsv", [entry.keys(), entry.values()])
    write_table(root / "source-comparison.tsv", [entry.values()])


@pytest.fixture
def case(tmp_path):
    subject = "kgmicrobe.strain:bacdive_1"
    citation = "10.1234/example"
    columns = sorted(reader.PRODUCER_COLUMNS)
    row = dict.fromkeys(columns, "")
    row.update(
        subject=subject, predicate="METPO:1", object="CHEBI:2", publications=f"doi:{citation}"
    )
    raw_row = "\t".join(row[key] for key in columns) + "\n"
    for name, line in [("release", 2), ("producer", 19)]:
        write_table(tmp_path / f"{name}-header.tsv", [columns])
        (tmp_path / f"{name}-numbered.tsv").write_text(f"{line}:{raw_row}")
    snapshot = dict(member="edges.tsv", manifest_sha256="1" * 64, member_sha256="2" * 64)
    (tmp_path / "edge-member.json").write_text(json.dumps(snapshot))
    digest = hashlib.sha256(raw_row.encode()).hexdigest()
    entry = dict(
        ordinal="1",
        lf_row_sha256=digest,
        physical_release_line="2",
        occurrence_id=occurrence_id(**snapshot, row_number=1, row_sha256=digest),
        release_predicate=row["predicate"],
        release_object=row["object"],
        release_publications=row["publications"],
        doi_producer_line_for_paired_case="19",
        native_item="4",
        native_ref="8",
        native_substrate="test compound",
        native_assay="test assay",
        native_activity="+",
        comparator_result="-",
    )
    write_comparison(tmp_path, entry)
    item = {
        "@ref": 8,
        "metabolite": "test compound",
        "Chebi-ID": 2,
        "kind of utilization tested": "test assay",
        "utilization activity": "+",
    }
    archive = {
        "record": 1,
        "ref": {"@id": 8, "doi/url": citation},
        "fields": [{"i": 4, "item": item}, {"i": 5, "item": {**item, "@ref": 9}}],
    }
    (tmp_path / "native.json").write_text(json.dumps(archive))
    (tmp_path / "strain.json").write_text('{"record": 1}')
    (tmp_path / "node-header.tsv").write_text("id\n")
    (tmp_path / "nodes-numbered.tsv").write_text(f"10:{subject}\n20:CHEBI:2\n")
    write_table(tmp_path / "metpo.tsv", [("ID", "assay outcome"), ("METPO:1", "+")])
    (tmp_path / "census.tsv").write_text("")
    return tmp_path, entry


def read(root):
    return reader.read_case(root, root, 1, root / "census.tsv")


def test_retains_disagreement_and_separates_sibling(case):
    root, entry = case
    result = read(root)
    assert result["occurrence_id"] == entry["occurrence_id"]
    assert result["producer_line"] == 19
    assert result["native"]["@ref"] == 8
    assert result["same_model_sign"] and not result["same_activity_symbol"]


@pytest.mark.parametrize(
    "mutation,error",
    [
        ("occurrence", "Occurrence identifier"),
        ("enrolled", "already present"),
        ("row", "Original release identity"),
        ("header", "Unexpected columns"),
        ("paired", "Case comparison differs"),
        ("alternate", "Native item or reference"),
    ],
)
def test_rejects_unbound_evidence(case, mutation, error):
    root, entry = case
    if mutation == "occurrence":
        write_comparison(root, {**entry, "occurrence_id": "other"})
    elif mutation == "enrolled":
        write_table(root / "census.tsv", [(1, entry["occurrence_id"])])
    elif mutation == "row":
        write_comparison(root, {**entry, "lf_row_sha256": "3" * 64})
    elif mutation == "header":
        write_table(root / "producer-header.tsv", [("subject", "predicate", "object")])
    elif mutation == "paired":
        write_table(root / "source-comparison.tsv", [("unrelated",)])
    elif mutation == "alternate":
        write_comparison(root, {**entry, "native_item": "5"})
    with pytest.raises(ValueError, match=error):
        read(root)

"""Synthetic record-level tests for the PubMed data-bank comparison."""

import csv
import hashlib
import importlib.util
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import duckdb
import pytest

PROGRAM = (
    Path(__file__).resolve().parents[1] / "scripts/adhoc/compare_pubmed_databank_identifiers.py"
)
spec = importlib.util.spec_from_file_location("compare_databank", PROGRAM)
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)


def test_match_uses_both_namespaces_and_preserves_versions():
    record = {
        "Sequence information": {
            "16S sequences": [
                {"accession": "TEST001", "database": "nuccore", "@ref": 7},
                {"accession": "TEST002", "database": "other"},
            ],
            "Genome sequences": {"accession": "TEST003", "database": "nuccore"},
        }
    }
    entries = reader.native_accessions(record, 3)
    assert entries == [("TEST001", "/3/Sequence information/16S sequences/0/accession", 7)]
    assert not reader.match_ids(entries, {("OTHER", "TEST001", 0, 0, "article")})
    assert (
        reader.match_ids(entries, {("GENBANK", "TEST001.1", 0, 0, "article")})[0][0]
        == "one_version_unspecified"
    )
    assert not reader.match_ids(
        [("TEST001.1", "pointer", 7)], {("GENBANK", "TEST001.2", 0, 0, "article")}
    )


def pinned(path):
    return {"path": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


@pytest.fixture
def archive(tmp_path):
    native = tmp_path / "raw.json"
    records = []
    for number in (1, 2):
        records.append(
            {
                "General": {"BacDive-ID": number},
                "External links": {"literature": {"Pubmed-ID": "1", "DOI": "example-pii"}},
                "Sequence information": {
                    "16S sequences": {
                        "database": "nuccore",
                        "accession": f"TEST00{number}",
                        "@ref": 8,
                    }
                },
                "Reference": [{"@id": 8, "doi/url": "https://example.invalid/catalog"}],
            }
        )
    native.write_text(json.dumps(records))

    xml = b"""<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>1</PMID><Article>
      <DataBankList><DataBank><DataBankName>GENBANK</DataBankName><AccessionNumberList>
      <AccessionNumber>TEST001</AccessionNumber></AccessionNumberList></DataBank></DataBankList>
      </Article></MedlineCitation></PubmedArticle></PubmedArticleSet>"""
    bundle = tmp_path / "pages.zip"
    with zipfile.ZipFile(bundle, "w") as z:
        z.writestr("responses/example.xml", xml)
    med = tmp_path / "med.json"
    med.write_text(
        json.dumps({"resultList": {"result": [{"source": "MED", "pmid": "1", "id": "1"}]}})
    )
    xml_witness = [
        {
            "member": "responses/example.xml",
            "sha256": hashlib.sha256(xml).hexdigest(),
            "article_index": 0,
        }
    ]
    med_witness = [{"member": med.name, "sha256": pinned(med)["sha256"], "result_index": 0}]
    observations = tmp_path / "observations.tsv"
    rows = []
    for i in (0, 1):
        rows.append(
            {
                "bacdive_id": str(i + 1),
                "item_pointer": f"/{i}/External links/literature",
                "native_role": "bibliography",
                "pmid": "1",
                "native_data_line": str(i + 3),
                "pubmed_xml_observations": json.dumps(xml_witness),
                "med_observations": json.dumps(med_witness),
            }
        )
    with observations.open("w") as s:
        output = csv.DictWriter(s, list(rows[0]), delimiter="\t")
        output.writeheader()
        output.writerows(rows)
    lookup = tmp_path / "lookup.duckdb"
    with duckdb.connect(str(lookup)) as db:
        db.execute(
            "create table native_positions (bacdive_id int, raw_index int, pointer varchar, native_role varchar, pmid varchar, data_line int, doi varchar)"
        )
        db.execute(
            "create table unresolved_source_reports (bacdive_id varchar, item_pointer varchar, native_role varchar, pmid varchar, native_data_line varchar)"
        )
        for i, row in enumerate(rows):
            db.execute(
                "insert into native_positions values (?,?,?,?,?,?,null)",
                [i + 1, i, row["item_pointer"], "bibliography", "1", i + 3],
            )
            db.execute(
                "insert into unresolved_source_reports values (?,?,?,?,?)",
                [str(i + 1), row["item_pointer"], "bibliography", "1", str(i + 3)],
            )
    return {
        "expected_positions": 2,
        "expected_pmids": 1,
        "files": dict(
            lookup=pinned(lookup),
            native=pinned(native),
            observations=pinned(observations),
            pubmed_archive=pinned(bundle),
        ),
    }


def invoke(tmp_path, manifest):
    mf = tmp_path / "manifest.json"
    mf.write_text(json.dumps(manifest))
    return subprocess.run(
        [
            sys.executable,
            str(PROGRAM),
            "--manifest",
            str(mf),
            "--evidence",
            str(tmp_path),
            "--out",
            str(tmp_path / "out"),
        ],
        capture_output=True,
        text=True,
    )


def test_cli_keeps_citations_and_same_record_nonmatches(tmp_path, archive):
    result = invoke(tmp_path, archive)
    assert result.returncode == 0, result.stderr
    with (tmp_path / "out/native-positions.tsv").open() as s:
        rows = list(csv.DictReader(s, delimiter="\t"))
    assert [(r["bacdive_id"], r["accession_comparison"]) for r in rows] == [
        ("1", "exact"),
        ("2", "no_shared_accession"),
    ]
    assert all(
        r["native_item_doi_cell"] == "example-pii" and not r["source_article_doi"] for r in rows
    )
    with (tmp_path / "out/matched-accessions.tsv").open() as s:
        (match,) = csv.DictReader(s, delimiter="\t")
    assert json.loads(match["numbered_owners"])[0]["doi_url"] == "https://example.invalid/catalog"
    assert match["pubmed_xml_source"].startswith("responses/example.xml#0@")


def test_cli_rejects_stale_input_with_repeated_native_line(tmp_path, archive):
    lookup = tmp_path / "lookup.duckdb"
    with duckdb.connect(str(lookup)) as db:
        db.execute(
            "update unresolved_source_reports set native_data_line='3',bacdive_id='1',item_pointer='/0/External links/literature' where native_data_line='4'"
        )
    archive["files"]["lookup"] = pinned(lookup)
    outcome = invoke(tmp_path, archive)
    assert outcome.returncode != 0 and "Source data lines differ" in outcome.stderr
    assert not (tmp_path / "out").exists()


def test_rejects_negative_witness_indices():
    with pytest.raises(ValueError, match="coordinate"):
        reader.indexed_witness(["a", "b"], -1)

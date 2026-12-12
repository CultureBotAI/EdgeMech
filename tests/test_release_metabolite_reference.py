"""Test the frozen physical identity and the two native field-to-reference joins."""

import json
from hashlib import sha256
from pathlib import Path

import duckdb
import pytest

QUERY = (
    Path(__file__).resolve().parents[1]
    / "scripts/adhoc/project_release_metabolite_reference_20261212.sql"
).read_text()


@pytest.mark.parametrize(
    "change",
    ["unchanged", "wrong_item", "wrong_strain", "missing_row", "changed_cell", "extra_node"],
)
def test_native_field_and_exact_ordinal(change):
    doi = "10.1234/example"
    row = [""] * 30
    row[:3] = ["kgmicrobe.strain:bacdive_8", "example:predicate", "CHEBI:9"]
    row[4], row[21] = "infores:bacdive", "doi:" + doi
    raw = ("\t".join(row) + "\n").encode()
    digest = sha256(raw).hexdigest()
    strain = {
        "General": {"BacDive-ID": 7 if change == "wrong_strain" else 8},
        "Physiology and metabolism": {
            "metabolite utilization": [
                {
                    "@ref": 13,
                    "Chebi-ID": 9,
                    "metabolite": "compound",
                    "kind of utilization tested": "test",
                    "utilization activity": "+",
                }
            ]
        },
        "Reference": [{"@id": 12 if change == "wrong_item" else 13, "doi/url": doi, "pubmed": 11}],
    }
    with duckdb.connect() as db:
        db.execute(
            "CREATE TABLE physical(row_number BIGINT, occurrence_id VARCHAR, row_sha256 VARCHAR, source_row BLOB)"
        )
        if change != "missing_row":
            db.execute("INSERT INTO physical VALUES(1, 'urn:example', ?, ?)", [digest, raw])
        db.execute("CREATE TABLE native(json JSON)")
        db.execute("INSERT INTO native VALUES (?)", [json.dumps(strain)])
        db.execute(
            """CREATE TABLE owners AS SELECT 1 AS ordinal, 'urn:example' AS occurrence_id,
                   ? AS row_sha256, ? AS doi, ? AS complete_cell_sha256, [[1,2]] AS producer_lines,
                   [{'position':[4,0,3],'item':'/0/Reference/0','ref':'13'}] AS matched""",
            [
                digest,
                doi,
                "bad" if change == "changed_cell" else sha256(row[21].encode()).hexdigest(),
            ],
        )
        db.execute("CREATE TABLE labels(id VARCHAR, name VARCHAR)")
        db.executemany(
            "INSERT INTO labels VALUES (?, ?)",
            list(zip(row[:3], ["strain", "predicate", "compound"])),
        )
        if change == "extra_node":
            db.execute("INSERT INTO labels VALUES ('CHEBI:9','second label')")
        db.execute("CREATE VIEW expected AS SELECT 1 AS n")
        if change != "unchanged":
            with pytest.raises(duckdb.Error, match="Physical identity"):
                db.execute(QUERY).fetchall()
            return
        result = db.execute(QUERY)
        (record,) = result.fetchall()
        fields = dict(zip((column[0] for column in result.description), record, strict=True))
        assert fields["native_usage"] == "test"
        assert fields["native_activity"] == "+"
        assert fields["numbered_item_pointer"] == "/0/Reference/0"
        assert fields["reference_pmid"] == "11"

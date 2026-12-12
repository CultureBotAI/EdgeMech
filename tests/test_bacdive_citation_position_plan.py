import csv
import json
import runpy
from pathlib import Path

import duckdb
import pytest

EXPORT = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/adhoc/plan_bacdive_citation_positions.py")
)["export"]


@pytest.fixture
def sources(tmp_path):
    paths = {}
    for name, contents in {
        "ledger": "",
        "case_records": "ordinal\toccurrence_id\trow_sha256\tbacdive_id\n",
        "chosen": "doi\tordinal\toccurrence_id\trow_sha256\nwork\t21\tocc21\thash21\n",
        "deposits": "doi\tordinal\toccurrence_id\trow_sha256\tbacdive_id\titem_pointer\t"
        "native_doi_path\towner_ref\nwork\t21\tocc21\thash21\t7\t/4/Reference/2\t"
        "/4/Reference/2/doi~1url\t99\n",
        "other": "rank\tdoi\tordinal\toccurrence_id\trow_sha256\tnumbered\n",
        "pmid_items": "item_pointer\tv11_bacdive_id\tnative_role\tv11_effective_doi\tpmid\n"
        "/5/External links/literature/0\t8\tbibliography\t\t12345\n",
        "roster": "doi\tliteral_numbered_reference_mentions\tliteral_bibliography_mentions\t"
        "v11_pmid_only_numbered_reference_items\tv11_pmid_only_bibliography_items\t"
        "numbered_title_items\nwork\t1\t0\t0\t0\t0\n",
    }.items():
        paths[name] = tmp_path / (name + ".tsv")
        paths[name].write_text(contents)
    with duckdb.connect() as db:
        for name, query in {
            "witnesses": """SELECT * FROM (VALUES (4,7,40,'occ40','hash40'),
                         (5,8,41,'occ41','hash41'),(6,9,42,'occ42','hash42'))
                         v(record_index,bacdive_id,release_ordinal,occurrence_id,row_sha256)""",
            "mentions": """SELECT 4 record_index, 7 bacdive_id, '/4/Reference/2/doi~1url' pointer,
                         0 start_char, 4 end_char, 'reference_doi' role, 'work' normalized_doi,
                         'Work' raw_token, '99' reference_id""",
        }.items():
            paths[name] = tmp_path / (name + ".parquet")
            db.sql(query).write_parquet(str(paths[name]))
    return paths


def test_export_keeps_unresolved_item_and_skips_unreferenced_record(sources, tmp_path):
    EXPORT(sources, tmp_path, None)
    with (tmp_path / "records.tsv").open() as stream:
        records = list(csv.DictReader(stream, delimiter="\t"))
    assert [(r["raw_index"], r["route"], r["representative_ordinal"]) for r in records] == [
        ("4", "planned_field_record", "21"),
        ("5", "additional_record_witness", "41"),
    ]
    assert records[1]["pmid_unresolved"] == "1"
    assert json.loads((tmp_path / "summary.json").read_text())["positions"] == 2


def test_distinguishes_wrong_numbered_item_on_the_right_record(sources, tmp_path):
    path = sources["deposits"]
    path.write_text(path.read_text().replace("Reference/2", "Reference/7"))
    with pytest.raises(ValueError, match="numbered pointer"):
        EXPORT(sources, tmp_path, None)

"""Exercise literal strain-field to species-summary joins using synthetic records."""

import json
from pathlib import Path

import duckdb
import pytest

QUERY = (Path(__file__).parents[1] / "scripts/adhoc/compare_tolumonas_species_summaries_20261212.sql"
         ).read_text()


def summary(label, majority="true: (100%)", percentages=None):
    return {"name": label, "is_discrete": True, "majority_label": majority,
            "percentages": percentages or {"true": 100},
            "num_observations": 1, "unique_databases": 1}


@pytest.fixture
def db():
    with duckdb.connect() as con:
        con.execute("""CREATE TABLE native_observations AS SELECT
                    11 AS bacdive_id, 'Example species' AS species, 'A' AS designation,
                    'yes' AS type_strain, 'Example 1' AS culture_collection,
                    '/0/utilization/0' AS field_pointer, 'activity' AS condition,
                    'compound' AS substrate, '+' AS activity, '1' AS chebi_raw,
                    '[1]' AS reference_ids, 'bound' AS status,
                    '[{"ordinal":9}]' AS release_witnesses, 0 AS record_index, 0 AS field_index""")
        con.execute("CREATE TABLE expected_native AS SELECT 1 AS n")
        con.execute("CREATE TABLE species_summaries(view_name VARCHAR, physical_line BIGINT, doc JSON)")
        for view, items in [
            ("GTDB", [summary("activity: compound"), summary("activity: compound", "false: (100%)",
                                                            {"false": 100})]),
            ("NCBI", [summary("other activity: compound"), summary("activity: Compound")]),
        ]:
            con.execute("INSERT INTO species_summaries VALUES (?, 5, ?)", [
                view, json.dumps({"tax_name": "Example species", "summaries": items})])
        yield con


def test_exact_label_each_position_and_unmatched_view(db):
    rows = db.execute(QUERY).fetchall()
    columns = [c[0] for c in db.description]
    result = [dict(zip(columns, row, strict=True)) for row in rows]
    assert [(r["view_name"], r["summary_index"], r["comparison"]) for r in result] == [
        ("GTDB", 0, "same_sign"), ("GTDB", 1, "opposite_sign"), ("NCBI", None, "no_exact_label")]
    assert all(r["field_pointer"] == "/0/utilization/0" for r in result)


def test_tied_summary_stays_undetermined(db):
    item = summary("activity: compound", "No robust majority", {"true": 50, "false": 50})
    db.execute("UPDATE species_summaries SET doc=? WHERE view_name='GTDB'",
               [json.dumps({"tax_name": "Example species", "summaries": [item]})])
    assert db.execute(QUERY).fetchall()[0][-1] == "undetermined_sign"


@pytest.mark.parametrize("change", [
    {"is_discrete": False}, {"is_discrete": "true"}, {"is_discrete": None},
    {"majority_label": "true: (25%)"}, {"majority_label": "true: (100%) extra"},
    {"percentages": {"true": 75}}, {"percentages": {"true": "100"}},
    {"majority_label": "true: (101%)", "percentages": {"true": 101}},
])
def test_unconfirmed_majority_keeps_the_literal_match_without_a_sign(db, change):
    item = {**summary("activity: compound"), **change}
    db.execute("UPDATE species_summaries SET doc=? WHERE view_name='GTDB'",
               [json.dumps({"tax_name": "Example species", "summaries": [item]})])
    row = db.execute(QUERY).fetchall()[0]
    assert row[-2] is None and row[-1] == "undetermined_sign"


@pytest.mark.parametrize("change", [
    "DELETE FROM species_summaries WHERE view_name='NCBI'",
    "INSERT INTO species_summaries SELECT * FROM species_summaries WHERE view_name='GTDB'",
    "UPDATE native_observations SET substrate=NULL",
    "UPDATE expected_native SET n=2",
    "ALTER TABLE expected_native ALTER COLUMN n TYPE DOUBLE",
    "UPDATE expected_native SET n=0",
    "INSERT INTO expected_native VALUES (1)",
])
def test_rejects_missing_or_duplicate_inputs(db, change):
    db.execute(change)
    with pytest.raises(duckdb.Error, match="Invalid native count"):
        db.execute(QUERY).fetchall()

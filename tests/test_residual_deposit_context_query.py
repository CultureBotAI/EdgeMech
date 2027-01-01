"""Exercise the private-input deposit context query with synthetic SQLite tables."""

import json
import sqlite3
from pathlib import Path

import pytest

QUERY = (
    Path(__file__).parents[1] / "scripts/adhoc/compare_residual_deposit_context.sql"
).read_text()


def compare(residual=None, deposit=None, input_ordinal="1"):
    db = sqlite3.connect(":memory:")
    with db:
        db.executescript("""
            CREATE TABLE residual(ordinal,occurrence_id,release_row_sha256,
                bacdive_record_id,raw_record_pointer,disposition);
            INSERT INTO residual VALUES
                ('1','a','h1','3','/5','residual'), ('2','b','h2','3','/6','residual'),
                ('8','c','h3','3','/5','resolved');
            ATTACH ':memory:' AS deposit;
            CREATE TABLE deposit.originals(ordinal INTEGER PRIMARY KEY,occurrence_id,row_sha256);
            INSERT INTO deposit.originals VALUES (1,'a','h1'), (2,'old','older'), (4,'d','h4');
            CREATE TABLE deposit.deposit_fields(ordinal,doi,qualified,witnesses);
        """)
        db.execute("UPDATE residual SET ordinal = ? WHERE ordinal = '1'", (input_ordinal,))

        def witness(field, qualified):
            return {"bacdive_id": 3, "field": field, "qualified": qualified}

        rows = [
            (1, "10.0000/one", 1, [witness("/5/fields/0", True)] * 2),
            (4, "10.0000/one", 1, [witness("/5/fields/1", True)]),
            (4, "10.0000/two", 1, [witness("/5/fields/2", True)]),
            (4, "10.0000/unused", 0, [witness("/6/fields/0", True)]),
            (4, "10.0000/unused", 1, [witness("/6/fields/0", False)]),
            (4, None, 1, [witness("/6/fields/0", True)]),
            (4, " ", 1, [witness("/6/fields/0", True)]),
            (99, "10.0000/orphan", 1, [witness("/6/fields/0", True)]),
        ]
        db.executemany(
            "INSERT INTO deposit.deposit_fields VALUES (?,?,?,?)",
            [(n, key, flag, json.dumps(w)) for n, key, flag, w in rows],
        )
        params = {"residual_ordinal": residual, "deposit_ordinal": deposit}
        statement = ""
        for line in QUERY.splitlines(keepends=True):
            statement += line
            if sqlite3.complete_statement(statement):
                cursor = db.execute(statement, params)
                statement = ""
        result = cursor.fetchone()
    db.close()
    return result


def test_single_contextual_control():
    assert compare(1, 4) == (1, 1, 0, 0, 1, 2, 1, 1, 2)


def test_full_distinct_pairs_and_physical_triples():
    assert compare() == (2, 3, 2, 1, 2, 2, 1, 1, 2)


def test_incomplete_control_is_rejected():
    with pytest.raises(sqlite3.IntegrityError):
        compare(1, None)


@pytest.mark.parametrize("ordinal", ["1x", "", "0", "0001", "9223372036854775808"])
def test_lossy_residual_ordinals_are_rejected(ordinal):
    with pytest.raises(sqlite3.IntegrityError):
        compare(input_ordinal=ordinal)

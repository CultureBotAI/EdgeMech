"""Exercise a full source-row replay and rejection of inconsistent raw record identity."""

import importlib.util
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

path = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "adhoc"
    / "verify_doi_witness_field_comparison_20261212.py"
)
spec = importlib.util.spec_from_file_location("witness_replay", path)
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)


@pytest.mark.parametrize("blank", ["", "   "])
def test_refuses_empty_pilot_before_opening_sources(blank):
    with pytest.raises(ValueError, match="Empty pilot DOI"):
        reader.run(SimpleNamespace(doi=blank))


def test_requires_selected_and_alternative_witnesses_to_share_the_source_record():
    with sqlite3.connect(":memory:") as db:
        db.executescript("""
            CREATE TABLE originals(ordinal PRIMARY KEY, record_index, occurrence_id, row_sha256);
            INSERT INTO originals VALUES(10,0,'one','h1'),(11,0,'two','h2'),(12,1,'three','h3');
            CREATE TABLE works(ordinal,doi,support,witnesses);
            INSERT INTO works VALUES(11,'doi-a','matched_unique_position','{}'),
                (12,'doi-a','matched_unique_position','{}');
            CREATE TABLE lookup(ordinal,doi,family,qualification,sole_or_all,occurrence_id,row_sha256);
            INSERT INTO lookup VALUES(11,'doi-a','nonliteral DOI','matched_unique_position',1,'two','h2'),
                (12,'doi-a','nonliteral DOI','matched_unique_position',1,'three','h3');
        """)
        row = dict(
            doi="doi-a",
            physical_ordinal="10",
            raw_record_index="0",
            route="in_census",
            bacdive_id="9",
            occurrence_id="one",
            row_sha256="h1",
        )
        report = dict(
            doi="doi-a",
            selected_ordinal="10",
            raw_record_index="0",
            route="in_census",
            bacdive_id="9",
            occurrence_id="one",
            row_sha256="h1",
            exact_source="",
            exact_qualification="",
            exact_sole_or_all="",
            alternative_ordinal="11",
            alternative_occurrence_id="two",
            alternative_row_sha256="h2",
            alternative_qualification="matched_unique_position",
            alternative_sole_or_all="1",
        )
        assert reader.checked_row(row, report, db, {}, db) == (
            "no indexed pair",
            "sole or all",
            1,
            True,
        )
        with pytest.raises(ValueError, match="Reported selection differs"):
            reader.checked_row(row, dict(report, alternative_ordinal="12"), db, {}, db)
        with pytest.raises(ValueError, match="Selected record conflicts"):
            reader.checked_row(dict(row, raw_record_index="1"), report, db, {}, db)
